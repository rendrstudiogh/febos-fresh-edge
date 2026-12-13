"""Domain entities: plain Python dataclasses with behaviour.

No FastAPI or SQLAlchemy imports are allowed in this package (dependency
rule, report Section 10).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from domain.errors import InsufficientStock, NoteRequired, PaymentValidationError

ZERO = Decimal("0.00")


def money(value) -> Decimal:
    """Normalise any number to a two-decimal Decimal (GHS)."""
    return Decimal(str(value)).quantize(Decimal("0.01"))


class Role(str, Enum):
    CUSTOMER = "customer"
    BARBER = "barber"
    OWNER = "owner"


class PaymentMethod(str, Enum):
    CASH = "cash"
    MOMO = "momo"


@dataclass
class Customer:
    name: str
    phone: Optional[str]
    id: Optional[int] = None
    loyalty_points: int = 0
    referral_code: Optional[str] = None
    referred_by_id: Optional[int] = None
    referral_discount_used: bool = False
    referral_credits: int = 0
    created_at: Optional[datetime] = None

    def add_points(self, points: int) -> None:
        if points < 0:
            raise ValueError("points must be positive")
        self.loyalty_points += points

    def anonymise(self) -> None:
        """Remove personal data but keep visit history (Act 843, NFR-07)."""
        self.name = "Deleted customer"
        self.phone = None


@dataclass
class Barber:
    name: str
    phone: str
    commission_rate: Decimal = Decimal("0.30")
    active: bool = True
    id: Optional[int] = None


@dataclass
class Service:
    name: str
    price: Decimal
    duration_minutes: int
    active: bool = True
    id: Optional[int] = None


@dataclass
class Product:
    name: str
    price: Decimal
    stock: int
    reorder_level: int = 5
    id: Optional[int] = None

    def remove_stock(self, quantity: int) -> None:
        """FR-13: reduce stock, never below zero."""
        if quantity <= 0:
            raise InsufficientStock("Quantity must be at least 1.")
        if quantity > self.stock:
            raise InsufficientStock(
                f"Only {self.stock} x {self.name} in stock; cannot sell {quantity}."
            )
        self.stock -= quantity

    @property
    def is_low_stock(self) -> bool:
        """FR-17: at or below the reorder level."""
        return self.stock <= self.reorder_level


@dataclass
class ProductSale:
    product_id: int
    quantity: int
    unit_price: Decimal
    sold_at: datetime
    id: Optional[int] = None

    @property
    def total(self) -> Decimal:
        return money(self.unit_price * self.quantity)


@dataclass
class Payment:
    amount: Decimal
    method: PaymentMethod
    paid_at: datetime
    appointment_id: Optional[int] = None
    product_sale_id: Optional[int] = None
    reference: Optional[str] = None
    id: Optional[int] = None

    def __post_init__(self):
        if (self.appointment_id is None) == (self.product_sale_id is None):
            raise PaymentValidationError(
                "A payment must belong to exactly one appointment or one product sale."
            )


@dataclass
class DailyClosure:
    """FR-15: end-of-day reconciliation record (report Section 8.3)."""

    date: date
    expected_cash: Decimal
    counted_cash: Decimal
    expected_momo: Decimal
    counted_momo: Decimal
    note: Optional[str] = None
    closed_at: Optional[datetime] = None
    id: Optional[int] = None

    @property
    def cash_variance(self) -> Decimal:
        """Counted minus expected: negative means money is short."""
        return money(self.counted_cash - self.expected_cash)

    @property
    def momo_variance(self) -> Decimal:
        return money(self.counted_momo - self.expected_momo)

    @property
    def balanced(self) -> bool:
        return self.cash_variance == ZERO and self.momo_variance == ZERO

    @classmethod
    def reconcile(cls, day: date, expected_cash, counted_cash, expected_momo,
                  counted_momo, note: Optional[str], closed_at: datetime) -> "DailyClosure":
        closure = cls(
            date=day,
            expected_cash=money(expected_cash),
            counted_cash=money(counted_cash),
            expected_momo=money(expected_momo),
            counted_momo=money(counted_momo),
            note=(note or "").strip() or None,
            closed_at=closed_at,
        )
        if not closure.balanced and not closure.note:
            raise NoteRequired(
                f"Variance found (cash {closure.cash_variance}, MoMo "
                f"{closure.momo_variance}). Enter a note explaining it."
            )
        return closure


@dataclass
class AuditLogEntry:
    """FR-21: who changed or deleted a payment, and what it was before."""

    entity: str
    entity_id: int
    action: str
    actor_account_id: int
    at: datetime
    before: Optional[dict] = None
    after: Optional[dict] = None
    day_was_closed: bool = False
    id: Optional[int] = None


@dataclass
class UserAccount:
    phone: str
    password_hash: str
    role: Role
    customer_id: Optional[int] = None
    barber_id: Optional[int] = None
    id: Optional[int] = None
