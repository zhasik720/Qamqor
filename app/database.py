import os
from pathlib import Path

from sqlalchemy import bindparam, create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .delivery import estimate_delivery_date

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


def initialize_database():
    from .models import Order

    with engine.begin() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        Base.metadata.create_all(connection)

        columns = inspect(connection).get_columns("orders")
        if any(column["name"] == "delivery_date" for column in columns):
            return

        connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN delivery_date DATE")
        orders = Order.__table__
        existing = connection.execute(select(orders.c.id, orders.c.created_at)).all()
        if existing:
            backfill = orders.update().where(orders.c.id == bindparam("order_id")).values(
                delivery_date=bindparam("expected_date")
            )
            connection.execute(backfill, [
                {"order_id": row.id, "expected_date": estimate_delivery_date(row.created_at)}
                for row in existing
            ])


def session_for(request):
    with SessionLocal() as db:
        if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
            db.execute(text("BEGIN IMMEDIATE"))
        yield db
