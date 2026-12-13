from pydantic import BaseModel, ConfigDict


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    call_number: str
    whatsapp_number: str
    description: str | None
    sort_order: int
