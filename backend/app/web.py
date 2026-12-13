from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from .auth import DbSession
from .inbox import public_faq
from .site import BAGHDAD, list_departments, public_settings, public_social_accounts

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
templates = Jinja2Templates(directory=FRONTEND / "templates")
router = APIRouter(include_in_schema=False)

DEPARTMENT_ICONS = {
    "الرئيسي": "phone",
    "الإكسسوارات": "headset",
    "جملة الهواتف": "cube",
    "جملة الإكسسوارات": "bag",
    "الصيانة": "tool",
    "الأقساط": "card",
}
DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
BRANDS = (("apple", "Apple"), ("samsung", "Samsung"), ("anker", "Anker"),
          ("huawei", "Huawei"), ("xiaomi", "Xiaomi"))
PLATFORMS = {
    "instagram": "إنستغرام",
    "facebook": "فيسبوك",
    "tiktok": "تيك توك",
    "telegram": "تيليغرام",
}


def international_digits(phone: str) -> str:
    digits = "".join(character for character in phone if character.isascii() and character.isdigit())
    if digits.startswith("00"):
        return digits[2:]
    if digits.startswith("0"):
        return "964" + digits[1:]
    return digits


@router.get("/")
def homepage(request: Request, db: DbSession):
    settings = public_settings(db)
    today = datetime.now(BAGHDAD).date()
    hours = next((item for item in settings.hours_exceptions if item.date == today), None)
    if hours is None:
        hours = next((item for item in settings.weekly_hours if item.weekday == today.weekday()), None)

    map_src = None
    if settings.map_pin:
        coordinates = f"{settings.map_pin.latitude},{settings.map_pin.longitude}"
        map_src = "https://www.google.com/maps?" + urlencode({
            "q": coordinates, "z": 17, "output": "embed", "hl": "ar",
        })
    directions = settings.directions_url or (
        "https://www.google.com/maps/search/?" + urlencode({
            "api": 1, "query": f"متجر كرستال، {settings.address}",
        })
    )

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "site": settings,
            "departments": list_departments(db),
            "faq": public_faq(db),
            "social": public_social_accounts(db),
            "map_src": map_src,
            "directions": directions,
            "today_hours": hours,
            "days": DAYS,
            "brands": BRANDS,
            "platform_names": PLATFORMS,
            "department_icons": DEPARTMENT_ICONS,
            "international_digits": international_digits,
        },
    )


@router.get("/admin")
def admin_page(request: Request):
    return templates.TemplateResponse(
        request,
        "admin.html",
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"},
    )
