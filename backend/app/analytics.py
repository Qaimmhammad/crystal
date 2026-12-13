from collections import defaultdict
from datetime import date, datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from .auth import CurrentAdmin, DbSession
from .models import AnalyticsEvent, Department
from .schemas import AnalyticsInput
from .site import BAGHDAD, ordered, require_row
from .throttle import throttle

public = APIRouter(prefix="/api/public", tags=["Public analytics"])
admin = APIRouter(prefix="/api/admin", tags=["Analytics reports"])
Range = Literal["today", "7d", "30d", "custom"]


class DepartmentActivity(BaseModel):
    department_id: int
    name: str
    views: int
    call_clicks: int
    whatsapp_clicks: int
    contact_clicks: int


class ActivityReport(BaseModel):
    start: date
    end: date
    timezone: Literal["Asia/Baghdad"] = "Asia/Baghdad"
    site_visits: int
    gini_clicks: int
    departments: list[DepartmentActivity]


@public.post("/analytics/events", status_code=204)
def collect_event(event: AnalyticsInput, request: Request, db: DbSession):
    throttle.check(request, "analytics", limit=240)
    if event.department_id is not None:
        require_row(db, Department, event.department_id)

    db.execute(insert(AnalyticsEvent).values(**event.model_dump()).on_conflict_do_nothing())
    db.commit()
    return Response(status_code=204)


def report_dates(
    period: Range, start: date | None, end: date | None, today: date
) -> tuple[date, date]:
    if period == "custom":
        if start is None or end is None or start > end or end == date.max:
            raise HTTPException(422, "Supply a valid start and end date")
        return start, end
    if start is not None or end is not None:
        raise HTTPException(422, "Dates are only used with a custom period")
    return today - timedelta(days={"today": 0, "7d": 6, "30d": 29}[period]), today


@admin.get("/analytics")
def read_report(
    db: DbSession,
    _admin: CurrentAdmin,
    period: Range = "today",
    start: date | None = None,
    end: date | None = None,
) -> ActivityReport:
    first, last = report_dates(period, start, end, datetime.now(BAGHDAD).date())
    start_time = datetime.combine(first, time.min, BAGHDAD)
    end_time = datetime.combine(last + timedelta(days=1), time.min, BAGHDAD)

    rows = db.execute(
        select(AnalyticsEvent.department_id, AnalyticsEvent.kind, func.count())
        .where(AnalyticsEvent.created_at >= start_time, AnalyticsEvent.created_at < end_time)
        .group_by(AnalyticsEvent.department_id, AnalyticsEvent.kind)
    )
    counts = defaultdict(dict)
    for department_id, kind, total in rows:
        counts[department_id][kind] = total

    activity = []
    for department in ordered(db, Department):
        stats = counts[department.id]
        calls = stats.get("call_click", 0)
        whatsapp = stats.get("whatsapp_click", 0)
        activity.append(DepartmentActivity(
            department_id=department.id,
            name=department.name,
            views=stats.get("department_view", 0),
            call_clicks=calls,
            whatsapp_clicks=whatsapp,
            contact_clicks=calls + whatsapp,
        ))
    return ActivityReport(
        start=first,
        end=last,
        site_visits=counts[None].get("visit", 0),
        gini_clicks=counts[None].get("gini_click", 0),
        departments=activity,
    )
