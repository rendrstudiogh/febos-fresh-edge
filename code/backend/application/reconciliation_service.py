"""ReconciliationService: closes the day (UC-10, SD-3, FR-15)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from domain.entities import ZERO, DailyClosure, PaymentMethod
from domain.errors import DayAlreadyClosed, NotFound
from domain.ports import Clock
from domain.repositories import ClosureRepository, PaymentRepository


class ReconciliationService:
    def __init__(self, payments: PaymentRepository, closures: ClosureRepository, clock: Clock):
        self.payments = payments
        self.closures = closures
        self.clock = clock

    def expected_totals(self, day: date) -> dict:
        """Calculate expected totals (included use case of UC-10)."""
        sums = self.payments.sum_by_method(day)
        return {
            "cash": sums.get(PaymentMethod.CASH, ZERO),
            "momo": sums.get(PaymentMethod.MOMO, ZERO),
        }

    def close_day(self, day: date, counted_cash: Decimal, counted_momo: Decimal,
                  note: Optional[str] = None) -> DailyClosure:
        if self.closures.get_by_date(day) is not None:
            raise DayAlreadyClosed(f"{day.isoformat()} has already been closed.")
        expected = self.expected_totals(day)                     # steps 4 and 5
        closure = DailyClosure.reconcile(                        # step 6
            day, expected["cash"], counted_cash, expected["momo"], counted_momo,
            note, closed_at=self.clock.now())
        return self.closures.save(closure)                       # step 7

    def get(self, day: date) -> DailyClosure:
        closure = self.closures.get_by_date(day)
        if closure is None:
            raise NotFound(f"{day.isoformat()} has not been closed.")
        return closure
