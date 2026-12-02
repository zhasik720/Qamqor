from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

SHOP_TIME_ZONE = ZoneInfo("Asia/Qyzylorda")
DELIVERY_LEAD_DAYS = 3


def shop_date(moment: datetime) -> date:
    # SQLite returns stored UTC timestamps without a timezone.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(SHOP_TIME_ZONE).date()


def estimate_delivery_date(placed_at: datetime | None = None) -> date:
    placed_at = placed_at if placed_at is not None else datetime.now(timezone.utc)
    return shop_date(placed_at) + timedelta(days=DELIVERY_LEAD_DAYS)
