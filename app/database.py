import os
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

ROOT = Path(__file__).resolve().parents[1]
engine = create_engine(os.environ.get("SHOP_DATABASE_URL", f"sqlite:///{(ROOT / 'shop.db').as_posix()}"))
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _record):
    connection.create_function("unicode_fold", 1, str.casefold, deterministic=True)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")


class Base(DeclarativeBase):
    pass


def session_for(request):
    with SessionLocal() as db:
        if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
            db.execute(text("BEGIN IMMEDIATE"))
        yield db
