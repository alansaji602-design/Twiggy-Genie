"""Delivery time and order status. Both are calculated, so no background worker is needed."""

import math
from datetime import UTC, datetime, timedelta

from app.config import settings


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def eta_minutes(prep_minutes: int, km: float) -> int:
    travel = km * settings.road_factor / settings.speed_kmph * 60
    return math.ceil(prep_minutes + travel)


def timeline(placed_at: datetime, cancelled_at: datetime | None = None,
             now: datetime | None = None) -> list[dict]:
    """The stages reached so far, oldest first. The last entry is the current status."""
    now = now or datetime.now(UTC)
    until = min(now, cancelled_at) if cancelled_at else now
    stages = [("PLACED", placed_at)]
    stages += [(name, placed_at + timedelta(seconds=s)) for name, s in settings.stage_seconds]
    reached = [{"status": name, "at": at.isoformat()} for name, at in stages if at <= until]
    if cancelled_at:
        reached.append({"status": "CANCELLED", "at": cancelled_at.isoformat()})
    return reached


CANCELLABLE = ("PLACED", "ACCEPTED")
