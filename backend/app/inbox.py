from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentAdmin, DbSession
from .models import FAQEntry, Feedback, IncomingQuestion
from .schemas import (
    FAQAdminOut,
    FAQInput,
    FAQOut,
    FeedbackDetails,
    FeedbackInput,
    FeedbackKind,
    FeedbackSummary,
    InboxQuestion,
    QuestionInput,
    SubmissionReceipt,
)
from .site import require_row
from .throttle import throttle

public = APIRouter(prefix="/api/public", tags=["Public messages"])
admin = APIRouter(prefix="/api/admin", tags=["Inbox and FAQ"])
PageSize = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def receive(db: DbSession, model, fields: dict) -> SubmissionReceipt:
    created = db.scalar(
        insert(model).values(**fields)
        .on_conflict_do_nothing(index_elements=[model.submission_id])
        .returning(model.id)
    )
    if created is None:
        original = db.scalar(select(model).where(model.submission_id == fields["submission_id"]))
        if original is None or any(getattr(original, key) != value for key, value in fields.items()):
            raise HTTPException(409, "This submission ID was already used")
    db.commit()
    return SubmissionReceipt()


@public.post("/questions", status_code=202)
def submit_question(form: QuestionInput, request: Request, db: DbSession) -> SubmissionReceipt:
    throttle.check(request, "question", limit=5)
    return receive(db, IncomingQuestion, form.model_dump())


@public.post("/feedback", status_code=202)
def submit_feedback(form: FeedbackInput, request: Request, db: DbSession) -> SubmissionReceipt:
    throttle.check(request, "feedback", limit=5)
    return receive(db, Feedback, form.model_dump())


@public.get("/faq")
def public_faq(db: DbSession) -> list[FAQOut]:
    rows = db.scalars(
        select(FAQEntry).where(FAQEntry.published.is_(True)).order_by(FAQEntry.question_id)
    )
    return [FAQOut.model_validate(row) for row in rows]


@admin.get("/questions")
def incoming_questions(
    db: DbSession, _admin: CurrentAdmin, limit: PageSize = 50, offset: Offset = 0
) -> list[InboxQuestion]:
    statement = (
        select(IncomingQuestion)
        .outerjoin(FAQEntry, FAQEntry.question_id == IncomingQuestion.id)
        .where(FAQEntry.published.is_not(True))
        .order_by(IncomingQuestion.created_at.desc(), IncomingQuestion.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [InboxQuestion.model_validate(row) for row in db.scalars(statement)]


@admin.get("/questions/{question_id}")
def question_details(question_id: int, db: DbSession, _admin: CurrentAdmin):
    original = require_row(db, IncomingQuestion, question_id)
    entry = db.get(FAQEntry, question_id)
    return {
        "original": InboxQuestion.model_validate(original),
        "faq": FAQAdminOut.model_validate(entry) if entry else None,
    }


@admin.get("/faq")
def published_faq(
    db: DbSession, _admin: CurrentAdmin, limit: PageSize = 50, offset: Offset = 0
) -> list[FAQAdminOut]:
    rows = db.scalars(
        select(FAQEntry).where(FAQEntry.published.is_(True))
        .order_by(FAQEntry.updated_at.desc(), FAQEntry.question_id.desc())
        .limit(limit).offset(offset)
    )
    return [FAQAdminOut.model_validate(row) for row in rows]


@admin.put("/questions/{question_id}/faq")
def publish_faq(
    question_id: int, form: FAQInput, db: DbSession, _admin: CurrentAdmin
) -> FAQAdminOut:
    require_row(db, IncomingQuestion, question_id)
    content = {
        **form.model_dump(),
        "published": True,
        "updated_at": datetime.now(UTC),
    }
    entry = db.scalar(
        insert(FAQEntry).values(question_id=question_id, **content)
        .on_conflict_do_update(index_elements=[FAQEntry.question_id], set_=content)
        .returning(FAQEntry)
    )
    saved = FAQAdminOut.model_validate(entry)
    db.commit()
    return saved


@admin.delete("/questions/{question_id}/faq", status_code=204)
def withdraw_faq(question_id: int, db: DbSession, _admin: CurrentAdmin):
    entry = require_row(db, FAQEntry, question_id, lock=True)
    if entry.published:
        entry.published = False
        entry.updated_at = datetime.now(UTC)
        db.commit()
    return Response(status_code=204)


@admin.get("/feedback")
def feedback_inbox(
    db: DbSession,
    _admin: CurrentAdmin,
    limit: PageSize = 50,
    offset: Offset = 0,
    kind: FeedbackKind | None = None,
    status: Literal["new", "read"] | None = None,
) -> list[FeedbackSummary]:
    statement = select(Feedback)
    if kind is not None:
        statement = statement.where(Feedback.kind == kind)
    if status is not None:
        condition = Feedback.read_at.is_(None) if status == "new" else Feedback.read_at.is_not(None)
        statement = statement.where(condition)
    rows = db.scalars(statement.order_by(Feedback.created_at.desc(), Feedback.id.desc()).limit(limit).offset(offset))
    return [
        FeedbackSummary(
            id=row.id, kind=row.kind, excerpt=row.message[:160],
            created_at=row.created_at, read_at=row.read_at,
        )
        for row in rows
    ]


@admin.patch("/feedback/{feedback_id}/read")
def read_feedback(feedback_id: int, db: DbSession, _admin: CurrentAdmin) -> FeedbackDetails:
    entry = require_row(db, Feedback, feedback_id, lock=True)
    if entry.read_at is None:
        entry.read_at = datetime.now(UTC)
        db.commit()
    return FeedbackDetails.model_validate(entry)
