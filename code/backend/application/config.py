"""Business settings the owner may want to change (all estimates, marked E)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class BusinessRules:
    opening_hour: int = 9            # 09:00 (E)
    closing_hour: int = 19           # 19:00 (E)
    open_weekdays: tuple = (0, 1, 2, 3, 4, 5)   # Monday to Saturday (E)
    slot_minutes: int = 30           # booking grid
    cancellation_notice_minutes: int = 60       # FR-05
    no_show_grace_minutes: int = 15             # UC-06 alternative flow
    referral_discount_rate: Decimal = Decimal("0.10")   # FR-22, configurable (E)
