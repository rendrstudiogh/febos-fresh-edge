"""Interchangeable business policies (Strategy pattern).

Loyalty and commission rules are expected to change as the business grows,
so services depend on these small interfaces rather than on fixed numbers.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from domain.entities import money


class LoyaltyPolicy(ABC):
    @abstractmethod
    def points_for_visit(self, amount_paid: Decimal) -> int:
        ...


class PointsPerVisitPolicy(LoyaltyPolicy):
    """W8: a fixed number of points per completed visit (10 by default)."""

    def __init__(self, points_per_visit: int = 10):
        self.points_per_visit = points_per_visit

    def points_for_visit(self, amount_paid):
        return self.points_per_visit


class CommissionPolicy(ABC):
    @abstractmethod
    def commission(self, revenue: Decimal, rate: Decimal) -> Decimal:
        ...


class PercentageCommissionPolicy(CommissionPolicy):
    """FR-16: commission = revenue x the barber's configurable rate."""

    def commission(self, revenue, rate):
        return money(revenue * rate)
