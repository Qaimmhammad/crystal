from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .database import engine
from .models import Department


# Content and order from the approved Version 1 preview.
INITIAL_DEPARTMENTS = (
    ("الرئيسي", "07735077773", "هواتف، توفر الأجهزة واستفسارات الزبائن."),
    ("الإكسسوارات", "07863373962", "شواحن، ملحقات وإكسسوارات الهواتف."),
    ("جملة الهواتف", "07735277773", "استفسارات التجّار عن أجهزة الجملة."),
    ("جملة الإكسسوارات", "07735177773", "طلبات التجّار وإكسسوارات الجملة."),
    ("الصيانة", "07835277773", "الفحص، التصليح وطريقة المراجعة."),
    ("الأقساط", "07761699996", "شروط الأقساط والمستمسكات المطلوبة."),
)


def seed_departments() -> int:
    with Session(engine) as session, session.begin():
        # Serialize the empty-table check with other department writes.
        session.execute(text("LOCK TABLE departments IN SHARE ROW EXCLUSIVE MODE"))
        if session.scalar(select(Department.id).limit(1)) is not None:
            return 0

        session.add_all(
            Department(
                name=name,
                call_number=number,
                whatsapp_number=number,
                description=description,
                sort_order=position,
            )
            for position, (name, number, description) in enumerate(INITIAL_DEPARTMENTS)
        )

    return len(INITIAL_DEPARTMENTS)


if __name__ == "__main__":
    inserted = seed_departments()
    if inserted:
        print(f"Added {inserted} departments.")
    else:
        print("Departments already exist. No rows added.")
