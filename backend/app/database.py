from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
    )

    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "crystal_app"
    db_user: str = "crystal_store_admin"
    db_password: SecretStr = Field(min_length=1)
    secure_cookies: bool = False


settings = DatabaseSettings()
database_url = URL.create(
    "postgresql+psycopg",
    username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
)
engine = create_engine(
    database_url,
    connect_args={"connect_timeout": 3},
    pool_pre_ping=True,
)


def get_db_session():
    with Session(engine) as session:
        yield session
