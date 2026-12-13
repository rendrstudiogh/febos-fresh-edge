"""SQLAlchemy table mappings. Column names match the domain dataclass fields."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (JSON, Boolean, Date, DateTime, Enum, ForeignKey, Index, Integer, Numeric,
                        String, text)
from sqlalchemy.orm import Mapped, mapped_column

from domain.appointment import ACTIVE_STATUSES
from domain.entities import PaymentMethod, Role
from infrastructure.database import Base

Money = Numeric(10, 2)


class CustomerRow(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[Optional[str]] = mapped_column(String(20), unique=True, nullable=True)
    loyalty_points: Mapped[int] = mapped_column(Integer, default=0)
    referral_code: Mapped[Optional[str]] = mapped_column(String(12), unique=True, nullable=True)
    referred_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True)
    referral_discount_used: Mapped[bool] = mapped_column(Boolean, default=False)
    referral_credits: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class BarberRow(Base):
    __tablename__ = "barbers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20))
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(4, 2))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ServiceRow(Base):
    __tablename__ = "services"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    price: Mapped[Decimal] = mapped_column(Money)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProductRow(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    price: Mapped[Decimal] = mapped_column(Money)
    stock: Mapped[int] = mapped_column(Integer)
    reorder_level: Mapped[int] = mapped_column(Integer, default=5)


class ProductSaleRow(Base):
    __tablename__ = "product_sales"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Money)
    sold_at: Mapped[datetime] = mapped_column(DateTime)


_ACTIVE = text("status IN (%s)" % ", ".join(f"'{s}'" for s in ACTIVE_STATUSES))


class AppointmentRow(Base):
    __tablename__ = "appointments"
    # FR-04 at database level: BookingService checks for overlaps first, but two requests
    # for the same slot at the same instant could both pass that check. This partial unique
    # index makes the database refuse the second one (active appointments only, so a
    # cancelled slot can be booked again).
    __table_args__ = (Index("uq_active_barber_start", "barber_id", "start_time", unique=True,
                            sqlite_where=_ACTIVE, postgresql_where=_ACTIVE),)
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    barber_id: Mapped[int] = mapped_column(ForeignKey("barbers.id"), index=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    start_time: Mapped[datetime] = mapped_column(DateTime, index=True)
    end_time: Mapped[datetime] = mapped_column(DateTime)
    price: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(12), index=True)
    discount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0"))
    is_walk_in: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class PaymentRow(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("appointments.id"), unique=True, nullable=True)
    product_sale_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("product_sales.id"), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    method: Mapped[PaymentMethod] = mapped_column(Enum(PaymentMethod, native_enum=False))
    reference: Mapped[Optional[str]] = mapped_column(String(30), unique=True, nullable=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class DailyClosureRow(Base):
    __tablename__ = "daily_closures"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)  # a day can only be closed once
    expected_cash: Mapped[Decimal] = mapped_column(Money)
    counted_cash: Mapped[Decimal] = mapped_column(Money)
    expected_momo: Mapped[Decimal] = mapped_column(Money)
    counted_momo: Mapped[Decimal] = mapped_column(Money)
    note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AuditLogRow(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(10))
    actor_account_id: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime)
    before: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    after: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    day_was_closed: Mapped[bool] = mapped_column(Boolean, default=False)


class UserAccountRow(Base):
    __tablename__ = "user_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False))
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True)
    barber_id: Mapped[Optional[int]] = mapped_column(ForeignKey("barbers.id"), nullable=True)
