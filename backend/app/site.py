from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .auth import CurrentAdmin, DbSession
from .departments import DepartmentOut
from .models import Department, SiteSettings, SocialAccount
from .schemas import (
    DepartmentCreate,
    DepartmentPatch,
    Hours,
    SettingsOut,
    SiteSettingsInput,
    SocialInput,
    SocialOut,
    SortOrder,
    StorePin,
)

public = APIRouter(prefix="/api/public", tags=["Public site"])
admin = APIRouter(prefix="/api/admin", tags=["Site management"])
BAGHDAD = ZoneInfo("Asia/Baghdad")
INITIAL_SETTINGS = SiteSettingsInput(
    gini_url="https://app.gini.iq/deeplink/crystal_store",
    address="شارع ٤٠، الحلة، بابل، العراق",
    map_pin=StorePin(latitude=32.4810375, longitude=44.423703125),
    weekly_hours=[],
    hours_exceptions=[],
    warranty_heading="شنو الضمان اللي نقدّمه؟",
    warranty_items=[],
)


def read_settings(db: Session) -> SiteSettingsInput:
    row = db.get(SiteSettings, 1)
    return SiteSettingsInput.model_validate(row.content) if row else INITIAL_SETTINGS


def is_store_open(content: SiteSettingsInput, now: datetime) -> bool | None:
    now = now.astimezone(BAGHDAD)
    weekly = {row.weekday: row for row in content.weekly_hours}
    exceptions = {row.date: row for row in content.hours_exceptions}

    def hours_on(day: date) -> Hours | None:
        return exceptions.get(day) or weekly.get(day.weekday())

    today = now.date()
    hours = hours_on(today)
    current_time = now.time()

    if today not in exceptions:
        previous = hours_on(today - timedelta(days=1))
        if previous and previous.opens_at is not None:
            if previous.closes_at < previous.opens_at and current_time < previous.closes_at:
                return True

    if hours is None:
        return None
    if hours.opens_at is None:
        return False
    if hours.closes_at < hours.opens_at:
        return current_time >= hours.opens_at
    return hours.opens_at <= current_time < hours.closes_at


@public.get("/site")
def public_settings(db: DbSession) -> SettingsOut:
    content = read_settings(db)
    directions_url = None
    if content.map_pin:
        params = urlencode({
            "api": 1,
            "destination": f"{content.map_pin.latitude},{content.map_pin.longitude}",
        })
        directions_url = f"https://www.google.com/maps/dir/?{params}"
    return SettingsOut(
        **content.model_dump(),
        directions_url=directions_url,
        open_now=is_store_open(content, datetime.now(BAGHDAD)),
    )


@admin.get("/site")
def get_settings(db: DbSession, _admin: CurrentAdmin) -> SiteSettingsInput:
    return read_settings(db)


@admin.put("/site")
def save_settings(
    content: SiteSettingsInput, db: DbSession, _admin: CurrentAdmin
) -> SiteSettingsInput:
    body = content.model_dump(mode="json")
    db.execute(
        insert(SiteSettings).values(id=1, content=body)
        .on_conflict_do_update(index_elements=[SiteSettings.id], set_={"content": body})
    )
    db.commit()
    return content


def lock_order(db: Session, model) -> None:
    # Table names come only from the two internal SQLAlchemy models.
    db.execute(text(f"LOCK TABLE {model.__tablename__} IN SHARE ROW EXCLUSIVE MODE"))


def ordered(db: Session, model):
    return db.scalars(select(model).order_by(model.sort_order, model.id)).all()


def next_position(db: Session, model) -> int:
    previous = db.scalar(select(model.sort_order).order_by(model.sort_order.desc()).limit(1))
    if previous == 2_147_483_647:
        raise HTTPException(409, "Reorder the existing items before adding another")
    return 0 if previous is None else previous + 1


def reorder(db: Session, model, ids: list[int]) -> None:
    lock_order(db, model)
    existing = {row.id: row for row in ordered(db, model)}
    if len(ids) != len(existing) or set(ids) != set(existing):
        raise HTTPException(422, "Provide every current item ID exactly once")
    for position, row_id in enumerate(ids):
        existing[row_id].sort_order = position
    db.commit()


def require_row(db: Session, model, row_id: int, *, lock: bool = False):
    row = db.get(model, row_id, with_for_update=lock)
    if row is None:
        raise HTTPException(404, "Item not found")
    return row


@public.get("/departments")
def list_departments(db: DbSession) -> list[DepartmentOut]:
    return [DepartmentOut.model_validate(row) for row in ordered(db, Department)]


@admin.get("/departments")
def admin_departments(db: DbSession, _admin: CurrentAdmin) -> list[DepartmentOut]:
    return list_departments(db)


@admin.post("/departments", status_code=201)
def add_department(
    form: DepartmentCreate, db: DbSession, _admin: CurrentAdmin
) -> DepartmentOut:
    lock_order(db, Department)
    values = form.model_dump()
    if form.sort_order is None:
        values["sort_order"] = next_position(db, Department)
    department = Department(**values)
    db.add(department)
    db.commit()
    return DepartmentOut.model_validate(department)


@admin.put("/departments/sort-order")
def order_departments(
    form: SortOrder, db: DbSession, _admin: CurrentAdmin
) -> list[DepartmentOut]:
    reorder(db, Department, form.ids)
    return list_departments(db)


@admin.patch("/departments/{department_id}")
def edit_department(
    department_id: int, form: DepartmentPatch, db: DbSession, _admin: CurrentAdmin
) -> DepartmentOut:
    lock_order(db, Department)
    department = require_row(db, Department, department_id, lock=True)
    for key, value in form.model_dump(exclude_unset=True).items():
        setattr(department, key, value)
    db.commit()
    return DepartmentOut.model_validate(department)


@public.get("/social-accounts")
def public_social_accounts(db: DbSession) -> list[SocialOut]:
    rows = db.scalars(
        select(SocialAccount).where(SocialAccount.visible.is_(True))
        .order_by(SocialAccount.sort_order, SocialAccount.id)
    )
    return [SocialOut.model_validate(row) for row in rows]


@admin.get("/social-accounts")
def admin_social_accounts(db: DbSession, _admin: CurrentAdmin) -> list[SocialOut]:
    return [SocialOut.model_validate(row) for row in ordered(db, SocialAccount)]


@admin.post("/social-accounts", status_code=201)
def add_social_account(form: SocialInput, db: DbSession, _admin: CurrentAdmin) -> SocialOut:
    lock_order(db, SocialAccount)
    values = form.model_dump(mode="json")
    if form.sort_order is None:
        values["sort_order"] = next_position(db, SocialAccount)
    account = SocialAccount(**values)
    db.add(account)
    db.commit()
    return SocialOut.model_validate(account)


@admin.put("/social-accounts/sort-order")
def order_social_accounts(
    form: SortOrder, db: DbSession, _admin: CurrentAdmin
) -> list[SocialOut]:
    reorder(db, SocialAccount, form.ids)
    return admin_social_accounts(db, _admin)


@admin.put("/social-accounts/{account_id}")
def update_social_account(
    account_id: int, form: SocialInput, db: DbSession, _admin: CurrentAdmin
) -> SocialOut:
    lock_order(db, SocialAccount)
    account = require_row(db, SocialAccount, account_id, lock=True)
    values = form.model_dump(mode="json")
    if form.sort_order is None:
        del values["sort_order"]
    for key, value in values.items():
        setattr(account, key, value)
    db.commit()
    return SocialOut.model_validate(account)


@admin.patch("/social-accounts/{account_id}/visibility")
def set_social_visibility(
    account_id: int, visible: bool, db: DbSession, _admin: CurrentAdmin
) -> SocialOut:
    lock_order(db, SocialAccount)
    account = require_row(db, SocialAccount, account_id, lock=True)
    account.visible = visible
    db.commit()
    return SocialOut.model_validate(account)


@admin.delete("/social-accounts/{account_id}", status_code=204)
def delete_social_account(account_id: int, db: DbSession, _admin: CurrentAdmin):
    lock_order(db, SocialAccount)
    db.delete(require_row(db, SocialAccount, account_id, lock=True))
    db.commit()
    return Response(status_code=204)
