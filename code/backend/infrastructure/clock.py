from __future__ import annotations

from datetime import datetime

from domain.ports import Clock


class SystemClock(Clock):
    """Local salon time. Ghana uses GMT all year (no daylight saving)."""

    def now(self) -> datetime:
        return datetime.now().replace(microsecond=0)
