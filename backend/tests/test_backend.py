from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import COOKIE_NAME
from app.models import AdminSession, AnalyticsEvent
from app.schemas import SiteSettingsInput
from app.seed_departments import seed_departments
from app.setup_local import create_local_admin, seed_social_accounts
from app.setup_server import ensure_admin
from app.site import BAGHDAD, INITIAL_SETTINGS, is_store_open


def test_migration_matches_models(db_engine):
    with db_engine.begin() as connection:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        command.check(config)


def test_health_and_seed(client):
    assert client.get("/health").json() == {"status": "ok", "database": "connected"}
    assert client.get("/api/public/departments").json() == []
    assert seed_departments() == 6
    assert seed_departments() == 0
    rows = client.get("/api/public/departments").json()
    assert len(rows) == 6
    assert rows[4]["name"] == "الصيانة"
    assert seed_social_accounts() == 4
    assert seed_social_accounts() == 0
    assert len(client.get("/api/public/social-accounts").json()) == 4


def test_login_session_and_logout(client, db_engine, tmp_path):
    credentials = tmp_path / "credentials"
    assert create_local_admin(credentials)
    assert not create_local_admin(credentials)
    password = credentials.read_text().splitlines()[1].removeprefix("Password: ")

    assert client.get("/api/admin/session").status_code == 401
    assert client.post("/api/admin/login", json={
        "username": "crystal_admin", "password": "wrong",
    }).status_code == 401
    invalid = client.post("/api/admin/login", json={
        "username": "crystal_admin", "password": "secret" * 60,
    })
    assert invalid.status_code == 422 and "secret" not in invalid.text
    valid = {"username": "crystal_admin", "password": password}
    assert client.post("/api/admin/login", json=valid, headers={
        "Origin": "https://another.example"
    }).status_code == 403
    login = client.post("/api/admin/login", json=valid)
    assert login.status_code == 200
    assert "httponly" in login.headers["set-cookie"].lower()
    assert login.headers["cache-control"] == "no-store"
    token = client.cookies.get(COOKIE_NAME)
    with Session(db_engine) as db:
        assert db.scalar(select(AdminSession.token_hash)) != token

    assert client.get("/api/admin/session").json() == login.json()
    assert client.post("/api/admin/logout").status_code == 403
    assert client.post("/api/admin/logout", headers={
        "X-CSRF-Token": login.json()["csrf_token"],
    }).status_code == 204
    client.cookies.set(COOKIE_NAME, token)
    assert client.get("/api/admin/session").status_code == 401


def test_server_admin_from_environment(client, db_engine):
    with pytest.raises(ValueError):
        ensure_admin("Bad Name", "long-enough-password")
    with pytest.raises(ValueError):
        ensure_admin("owner", "short")

    assert ensure_admin("owner", "first-password-123") == "created"
    assert ensure_admin("owner", "first-password-123") == "unchanged"
    first = {"username": "owner", "password": "first-password-123"}
    assert client.post("/api/admin/login", json=first).status_code == 200
    assert client.get("/api/admin/session").status_code == 200

    assert ensure_admin("owner", "second-password-456") == "updated"
    assert client.get("/api/admin/session").status_code == 401
    assert client.post("/api/admin/login", json=first).status_code == 401
    second = {"username": "owner", "password": "second-password-456"}
    assert client.post("/api/admin/login", json=second).status_code == 200


def test_expired_session(client, admin_headers, db_engine):
    with db_engine.begin() as connection:
        connection.execute(update(AdminSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    assert client.get("/api/admin/feedback").status_code == 401


def test_admin_departments(client, admin_headers):
    payload = {"name": "الصيانة", "call_number": "٠٧٧١٢٣٤٥٦٧٨", "whatsapp_number": "07812345678"}
    assert client.post("/api/admin/departments", json=payload).status_code == 403
    created = client.post("/api/admin/departments", json=payload, headers=admin_headers)
    assert created.status_code == 201
    department = created.json()
    assert department["call_number"] == "07712345678"
    assert department["description"] is None
    url = f"/api/admin/departments/{department['id']}"
    assert client.patch(url, headers=admin_headers, json={"call_number": None}).status_code == 422
    updated = client.patch(url, headers=admin_headers, json={
        "whatsapp_number": "07800000001", "description": "الفحص\nالصيانة",
    }).json()
    assert updated["call_number"] == department["call_number"]
    assert updated["description"] == "الفحص\nالصيانة"
    second = client.post("/api/admin/departments", json={**payload, "name": "الهواتف"}, headers=admin_headers).json()
    assert client.put("/api/admin/departments/sort-order", headers=admin_headers, json={
        "ids": [second["id"], department["id"]],
    }).status_code == 200
    assert [row["id"] for row in client.get("/api/public/departments").json()] == [
        second["id"], department["id"],
    ]


def test_social_accounts(client, admin_headers):
    path = "/api/admin/social-accounts"
    first = {"platform": "instagram", "label": "الرئيسي", "url": "https://instagram.com/main"}
    a = client.post(path, json=first, headers=admin_headers).json()
    b = client.post(path, json={**first, "label": "الإكسسوارات", "url": "https://instagram.com/accessories"}, headers=admin_headers).json()
    assert a["id"] != b["id"]
    assert client.post(path, json={**first, "url": "javascript:alert(1)"}, headers=admin_headers).status_code == 422
    assert client.put(f"{path}/{a['id']}", json={**first, "label": "الهواتف"}, headers=admin_headers).status_code == 200
    assert client.put(f"{path}/sort-order", json={"ids": [b["id"], a["id"]]}, headers=admin_headers).status_code == 200
    public = "/api/public/social-accounts"
    assert [row["label"] for row in client.get(public).json()] == ["الإكسسوارات", "الهواتف"]
    visibility = f"{path}/{b['id']}/visibility"
    assert client.patch(visibility, params={"visible": False}, headers=admin_headers).status_code == 200
    assert [row["id"] for row in client.get(public).json()] == [a["id"]]
    assert client.patch(visibility, params={"visible": True}, headers=admin_headers).status_code == 200
    assert client.delete(f"{path}/{a['id']}", headers=admin_headers).status_code == 204
    assert [row["id"] for row in client.get(public).json()] == [b["id"]]


def test_site_settings_and_map(client, admin_headers):
    settings = client.get("/api/admin/site").json()
    assert settings["weekly_hours"] == []
    settings.update(
        gini_url="https://app.gini.iq/deeplink/updated",
        map_pin={"latitude": 32.47, "longitude": 44.42},
        warranty_items=[{"title": "الهواتف", "body": "وصف تجريبي للضمان"}],
    )
    assert client.put("/api/admin/site", json=settings, headers=admin_headers).status_code == 200
    public = client.get("/api/public/site").json()
    assert public["gini_url"].endswith("/updated")
    assert "destination=32.47%2C44.42" in public["directions_url"]
    assert public["warranty_items"] == settings["warranty_items"]


def test_baghdad_hours_midnight_and_dated_exceptions():
    values = INITIAL_SETTINGS.model_dump()
    values["weekly_hours"] = [
        {"weekday": 0, "opens_at": "09:00", "closes_at": "00:00"},
        {"weekday": 1, "opens_at": "09:00", "closes_at": "02:00"},
    ]
    values["hours_exceptions"] = [{"date": "2026-12-09"}]
    settings = SiteSettingsInput.model_validate(values)
    assert is_store_open(settings, datetime(2026, 12, 7, 23, 59, tzinfo=BAGHDAD)) is True
    assert is_store_open(settings, datetime(2026, 12, 8, 0, 0, tzinfo=BAGHDAD)) is False
    assert is_store_open(settings, datetime(2026, 12, 8, 21, 30, tzinfo=UTC)) is False
    values["hours_exceptions"] = []
    settings = SiteSettingsInput.model_validate(values)
    assert is_store_open(settings, datetime(2026, 12, 9, 1, 0, tzinfo=BAGHDAD)) is True


def test_question_privacy_publication_and_withdrawal(client, admin_headers):
    payload = {"submission_id": str(uuid4()), "question": "سؤال خاص ورقم صاحب السؤال"}
    for _ in range(2):
        assert client.post("/api/public/questions", json=payload).status_code == 202
    assert client.post("/api/public/questions", json={**payload, "question": "غيرت السؤال"}).status_code == 409
    assert client.get("/api/public/faq").json() == []
    items = client.get("/api/admin/questions").json()
    assert len(items) == 1
    url = f"/api/admin/questions/{items[0]['id']}"
    draft = {"question": "وين المحل؟", "answer": "شارع ٤٠، الحلة"}
    assert client.put(url + "/faq", json=draft, headers=admin_headers).status_code == 200
    assert client.put(url + "/faq", json={**draft, "answer": "العنوان المحدّث"}, headers=admin_headers).status_code == 200
    public = client.get("/api/public/faq")
    assert len(public.json()) == 1 and "سؤال خاص" not in public.text
    assert public.json()[0]["answer"] == "العنوان المحدّث"
    assert client.get("/api/admin/questions").json() == []
    assert client.delete(url + "/faq", headers=admin_headers).status_code == 204
    assert client.get("/api/public/faq").json() == []
    assert client.get(url).json()["faq"]["published"] is False


def test_feedback_inbox_and_rate_limit(client, admin_headers):
    anonymous = {"submission_id": str(uuid4()), "kind": "complaint", "message": "رسالة خاصة"}
    assert client.post("/api/public/feedback", json=anonymous).status_code == 202
    assert client.post("/api/public/feedback", json=anonymous).status_code == 202
    assert client.post("/api/public/feedback", json={
        "submission_id": str(uuid4()), "kind": "suggestion", "message": "اقتراح",
        "contact_number": "٠٧٧٠٠٠٠٠٠٠٠",
    }).status_code == 202
    rows = client.get("/api/admin/feedback", params={"status": "new"}).json()
    assert len(rows) == 2
    assert all("contact_number" not in row for row in rows)
    for row in rows:
        result = client.patch(f"/api/admin/feedback/{row['id']}/read", headers=admin_headers).json()
        assert result["read_at"]
        assert result["contact_number"] == ("07700000000" if row["kind"] == "suggestion" else None)
    assert client.get("/api/admin/feedback", params={"status": "new"}).json() == []
    for _ in range(2):
        assert client.post("/api/public/feedback", json=anonymous).status_code == 202
    assert client.post("/api/public/feedback", json=anonymous).status_code == 429
    client.cookies.clear()
    assert client.get("/api/admin/feedback").status_code == 401


def test_analytics_deduplication_and_periods(client, admin_headers, db_engine):
    assert seed_departments() == 6
    department_id = client.get("/api/public/departments").json()[4]["id"]
    session_id = str(uuid4())

    def event(kind, department=None, event_id=None):
        received = client.post("/api/public/analytics/events", json={
            "event_id": event_id or str(uuid4()), "session_id": session_id,
            "kind": kind, "department_id": department,
        })
        assert received.status_code == 204

    event("visit")
    event("visit")
    event("department_view", department_id)
    event("department_view", department_id)
    event("call_click", department_id)
    first_click = str(uuid4())
    event("whatsapp_click", department_id, first_click)
    event("whatsapp_click", department_id, first_click)
    event("whatsapp_click", department_id)
    event("gini_click")
    report = client.get("/api/admin/analytics", params={"period": "7d"}).json()
    assert report["site_visits"] == report["gini_clicks"] == 1
    assert len(report["departments"]) == 6
    repairs = report["departments"][4]
    assert (repairs["views"], repairs["call_clicks"], repairs["whatsapp_clicks"], repairs["contact_clicks"]) == (1, 1, 2, 3)
    assert report["departments"][0]["views"] == 0
    with db_engine.begin() as conn:
        conn.execute(update(AnalyticsEvent).values(created_at=datetime(2026, 12, 7, 21, 0, tzinfo=UTC)))
    custom = {"period": "custom", "start": date(2026, 12, 8).isoformat(), "end": date(2026, 12, 8).isoformat()}
    assert client.get("/api/admin/analytics", params=custom).json()["site_visits"] == 1
    custom.update(start="2026-12-07", end="2026-12-07")
    assert client.get("/api/admin/analytics", params=custom).json()["site_visits"] == 0
