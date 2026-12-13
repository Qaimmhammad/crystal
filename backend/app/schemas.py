import re
from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)


def parse_phone(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected a phone number as text")
    value = value.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    value = re.sub(r"[\s()-]", "", value)
    if value.startswith("00"):
        value = "+" + value[2:]
    if not re.fullmatch(r"\+?[0-9]{7,15}", value):
        raise ValueError("Invalid phone number")
    return value


Phone = Annotated[str, BeforeValidator(parse_phone)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Position = Annotated[int, Field(ge=0, le=2_147_483_647)]
Platform = Literal["instagram", "tiktok", "facebook", "telegram", "other"]
FeedbackKind = Literal["complaint", "suggestion"]
EventKind = Literal["visit", "department_view", "call_click", "whatsapp_click", "gini_click"]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DepartmentCreate(InputModel):
    name: Label
    call_number: Phone
    whatsapp_number: Phone
    description: Message | None = None
    sort_order: Position | None = None


class DepartmentPatch(InputModel):
    name: Label | None = None
    call_number: Phone | None = None
    whatsapp_number: Phone | None = None
    description: Message | None = None
    sort_order: Position | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        changes = self.model_dump(exclude_unset=True, exclude={"description"})
        if not self.model_fields_set or any(value is None for value in changes.values()):
            raise ValueError("Provide at least one change and use null only for description")
        return self


class SortOrder(InputModel):
    ids: list[Annotated[int, Field(gt=0)]]


class SocialInput(InputModel):
    platform: Platform
    custom_platform: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)] | None = None
    label: Label
    url: HttpUrl
    visible: bool = True
    sort_order: Position | None = None

    @model_validator(mode="after")
    def validate_platform(self):
        if (self.platform == "other") != (self.custom_platform is not None):
            raise ValueError("custom_platform is required only for the other platform")
        if self.url.username is not None or self.url.password is not None:
            raise ValueError("URL credentials are not allowed")
        return self


class SocialOut(SocialInput):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sort_order: Position


class StorePin(InputModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Hours(InputModel):
    opens_at: time | None = None
    closes_at: time | None = None

    @model_validator(mode="after")
    def validate_hours(self):
        if (self.opens_at is None) != (self.closes_at is None):
            raise ValueError("Supply both times, or null for a closed day")
        if self.opens_at is not None:
            if self.opens_at.tzinfo or self.closes_at.tzinfo:
                raise ValueError("Use Baghdad wall-clock time without a UTC offset")
            if self.opens_at == self.closes_at:
                raise ValueError("Opening and closing must differ")
        return self


class WeeklyHours(Hours):
    weekday: int = Field(ge=0, le=6)  # Monday = 0


class HoursException(Hours):
    date: date


class WarrantyItem(InputModel):
    title: Label
    body: Message


class SiteSettingsInput(InputModel):
    gini_url: HttpUrl
    address: Label
    map_pin: StorePin | None = None
    weekly_hours: list[WeeklyHours] = Field(max_length=7)
    hours_exceptions: list[HoursException]
    warranty_heading: Label
    warranty_items: list[WarrantyItem]

    @model_validator(mode="after")
    def validate_settings(self):
        if len({day.weekday for day in self.weekly_hours}) != len(self.weekly_hours):
            raise ValueError("Each weekday can only appear once")
        if len({day.date for day in self.hours_exceptions}) != len(self.hours_exceptions):
            raise ValueError("Each exception date can only appear once")
        if self.gini_url.username is not None or self.gini_url.password is not None:
            raise ValueError("URL credentials are not allowed")
        return self


class SettingsOut(SiteSettingsInput):
    directions_url: str | None
    open_now: bool | None


class QuestionInput(InputModel):
    submission_id: UUID
    question: Question


class FeedbackInput(InputModel):
    submission_id: UUID
    kind: FeedbackKind
    message: Message
    name: Label | None = None
    contact_number: Phone | None = None


class SubmissionReceipt(BaseModel):
    received: Literal[True] = True


class FAQInput(InputModel):
    question: Question
    answer: Message


class FAQOut(FAQInput):
    model_config = ConfigDict(from_attributes=True)

    question_id: int


class FAQAdminOut(FAQOut):
    published: bool
    updated_at: datetime


class InboxQuestion(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    created_at: datetime


class FeedbackSummary(BaseModel):
    id: int
    kind: FeedbackKind
    excerpt: str
    created_at: datetime
    read_at: datetime | None


class FeedbackDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: FeedbackKind
    message: str
    name: str | None
    contact_number: str | None
    created_at: datetime
    read_at: datetime | None


class AnalyticsInput(InputModel):
    event_id: UUID
    session_id: UUID
    kind: EventKind
    department_id: Annotated[int, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def validate_department(self):
        needs_department = self.kind in {"department_view", "call_click", "whatsapp_click"}
        if needs_department != (self.department_id is not None):
            raise ValueError("department_id is required only for department events")
        return self
