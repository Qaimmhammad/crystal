from pathlib import Path
from secrets import token_urlsafe

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import password_hasher
from .database import engine
from .models import AdminUser, SocialAccount
from .seed_departments import seed_departments
from .site import lock_order

INITIAL_SOCIAL = (
    ("instagram", "إنستغرام", "https://www.instagram.com/crystalstoreiq/"),
    ("facebook", "فيسبوك", "https://www.facebook.com/CrystalStoreiq/"),
    ("tiktok", "تيك توك", "https://www.tiktok.com/@crystal_store_iq"),
    ("telegram", "تيليغرام", "https://t.me/crystalstoreiq"),
)


def seed_social_accounts() -> int:
    with Session(engine) as db, db.begin():
        lock_order(db, SocialAccount)
        if db.scalar(select(SocialAccount.id).limit(1)) is not None:
            return 0
        db.add_all(
            SocialAccount(platform=platform, label=label, url=url, sort_order=position)
            for position, (platform, label, url) in enumerate(INITIAL_SOCIAL)
        )
    return len(INITIAL_SOCIAL)


def create_local_admin(credential_file: Path) -> bool:
    with Session(engine) as db:
        if db.scalar(select(AdminUser.id).limit(1)) is not None:
            return False

        password = token_urlsafe(24)
        db.add(AdminUser(username="crystal_admin", password_hash=password_hasher.hash(password)))
        db.flush()
        with credential_file.open("x", encoding="utf-8") as stream:
            stream.write(f"Username: crystal_admin\nPassword: {password}\n")
        db.commit()
    return True


if __name__ == "__main__":
    if engine.url.host not in {"127.0.0.1", "localhost", "::1"} or engine.url.database != "crystal_app":
        raise SystemExit("Local setup requires the local crystal_app database.")
    destination = Path(__file__).resolve().parents[1] / "LOCAL-ADMIN.txt"
    print(f"Departments added: {seed_departments()}")
    print(f"Social accounts added: {seed_social_accounts()}")
    if create_local_admin(destination):
        print("Created local dashboard admin. Credentials saved in LOCAL-ADMIN.txt.")
    else:
        print("A dashboard admin already exists.")
