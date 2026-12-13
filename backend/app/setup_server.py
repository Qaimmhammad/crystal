"""Prepare any database (local or production) for the website.

Reads the dashboard account from the environment instead of a fixed username:

    ADMIN_USERNAME  lowercase letters, digits, "_", "." or "-" (default: crystal_admin)
    ADMIN_PASSWORD  at least 12 characters; required to create or change the account

Run after migrations:  python -m app.setup_server
Safe to run on every start: seed data only goes into empty tables, and the admin
password is only rewritten (and that admin's sessions ended) when it changed.
"""

import os
import re
import sys

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import password_hasher
from .database import engine
from .models import AdminSession, AdminUser
from .seed_departments import seed_departments
from .setup_local import seed_social_accounts

USERNAME_PATTERN = re.compile(r"^[a-z0-9_.-]{1,64}$")
MIN_PASSWORD_LENGTH = 12


def ensure_admin(username: str, password: str) -> str:
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValueError("ADMIN_USERNAME may only use a-z, 0-9, '_', '.' and '-' (max 64).")
    if not MIN_PASSWORD_LENGTH <= len(password) <= 256:
        raise ValueError(f"ADMIN_PASSWORD must be {MIN_PASSWORD_LENGTH} to 256 characters.")

    with Session(engine) as db, db.begin():
        admin = db.scalar(select(AdminUser).where(AdminUser.username == username))
        if admin is None:
            db.add(AdminUser(username=username, password_hash=password_hasher.hash(password)))
            return "created"
        if password_hasher.verify(password, admin.password_hash) and admin.is_active:
            return "unchanged"
        admin.password_hash = password_hasher.hash(password)
        admin.is_active = True
        db.execute(delete(AdminSession).where(AdminSession.admin_id == admin.id))
        return "updated"


def main() -> int:
    print(f"Departments added: {seed_departments()}")
    print(f"Social accounts added: {seed_social_accounts()}")

    username = os.environ.get("ADMIN_USERNAME", "crystal_admin").strip()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not password:
        print("ADMIN_PASSWORD is not set; dashboard account left as it is.")
        return 0
    try:
        result = ensure_admin(username, password)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Dashboard admin '{username}': {result}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
