"""Pydantic request and response models (the API's contract)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

Money = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
Phone = Annotated[str, Field(pattern=r"^\+233\d{9}$", examples=["+233241234567"])]  # NFR-12
Method = Literal["cash", "momo"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ----- auth --------------------------------------------------------------
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: Phone
    password: str = Field(min_length=8)
    referral_code: Optional[str] = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


# ----- customers ---------------------------------------------------------
class CustomerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: Optional[Phone] = None


class CustomerPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    phone: Optional[Phone] = None


class CustomerOut(ORM):
    id: int
    name: str
    phone: Optional[str]
    loyalty_points: int
    referral_code: Optional[str]
    referral_credits: int


# ----- barbers -----------------------------------------------------------
class BarberIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: Phone
    commission_rate: Decimal = Field(default=Decimal("0.30"), ge=0, le=1)
    active: bool = True


class BarberPatch(BaseModel):
    name: Optional[str] = None
    phone: Optional[Phone] = None
    commission_rate: Optional[Decimal] = Field(default=None, ge=0, le=1)
    active: Optional[bool] = None


class BarberOut(ORM):
    id: int
    name: str
    active: bool
    commission_rate: Money


class BarberPublicOut(ORM):
    id: int
    name: str
    active: bool


# ----- services ----------------------------------------------------------
class ServiceIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    price: Decimal = Field(gt=0)
    duration_minutes: int = Field(gt=0, le=240)
    active: bool = True


class ServicePatch(BaseModel):
    name: Optional[str] = None
    price: Optional[Decimal] = Field(default=None, gt=0)
    duration_minutes: Optional[int] = Field(default=None, gt=0, le=240)
    active: Optional[bool] = None


class ServiceOut(ORM):
    id: int
    name: str
    price: Money
    duration_minutes: int
    active: bool


# ----- products ----------------------------------------------------------
class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    price: Decimal = Field(gt=0)
    stock: int = Field(ge=0)
    reorder_level: int = Field(default=5, ge=0)


class ProductPatch(BaseModel):
    name: Optional[str] = None
    price: Optional[Decimal] = Field(default=None, gt=0)
    stock: Optional[int] = Field(default=None, ge=0)
    reorder_level: Optional[int] = Field(default=None, ge=0)


class ProductOut(ORM):
    id: int
    name: str
    price: Money
    stock: int
    reorder_level: int
    is_low_stock: bool


class SaleIn(BaseModel):
    quantity: int = Field(gt=0)
    method: Optional[Method] = None
    reference: Optional[str] = None


# ----- appointments ------------------------------------------------------
class AppointmentIn(BaseModel):
    service_id: int
    start_time: datetime = Field(examples=["2026-12-14T10:00:00"])
    barber_id: Optional[int] = Field(default=None, description="Leave empty for any barber")
    customer_id: Optional[int] = Field(default=None, description="Staff only; customers book for themselves")


class AppointmentPut(BaseModel):
    start_time: datetime
    barber_id: int


class AppointmentPatch(BaseModel):
    start_time: Optional[datetime] = None
    barber_id: Optional[int] = None


class WalkInIn(BaseModel):
    name: str = Field(min_length=2)
    phone: Optional[Phone] = None
    service_id: int
    barber_id: Optional[int] = None


class AppointmentOut(ORM):
    id: int
    customer_id: int
    barber_id: int
    service_id: int
    start_time: datetime
    end_time: datetime
    status: str
    price: Money
    discount: Money
    amount_due: Money
    is_walk_in: bool


class WalkInOut(BaseModel):
    appointment: AppointmentOut
    estimated_wait_minutes: int


class CompleteIn(BaseModel):
    method: Optional[Method] = None
    amount: Optional[Decimal] = Field(default=None, description="Defaults to the amount due")
    reference: Optional[str] = Field(default=None, description="Required for MoMo")


# ----- payments ----------------------------------------------------------
class PaymentIn(BaseModel):
    appointment_id: int
    method: Optional[Method] = None
    amount: Optional[Decimal] = None
    reference: Optional[str] = None


class PaymentPut(BaseModel):
    method: Method
    amount: Decimal = Field(gt=0)
    reference: Optional[str] = None


class PaymentPatch(BaseModel):
    method: Optional[Method] = None
    amount: Optional[Decimal] = Field(default=None, gt=0)
    reference: Optional[str] = None


class PaymentOut(ORM):
    id: int
    appointment_id: Optional[int]
    product_sale_id: Optional[int]
    amount: Money
    method: str
    reference: Optional[str]
    paid_at: datetime


class ReceiptOut(BaseModel):
    appointment: AppointmentOut
    payment: PaymentOut
    loyalty_points: int


class SaleOut(BaseModel):
    sale_id: int
    product: ProductOut
    quantity: int
    total: Money
    payment: PaymentOut


class AuditOut(ORM):
    id: int
    entity: str
    entity_id: int
    action: str
    actor_account_id: int
    at: datetime
    before: Optional[dict]
    after: Optional[dict]
    day_was_closed: bool


# ----- closures ----------------------------------------------------------
class ClosureIn(BaseModel):
    date: date
    counted_cash: Decimal = Field(ge=0)
    counted_momo: Decimal = Field(ge=0)
    note: Optional[str] = Field(default=None, max_length=500)


class ClosureOut(ORM):
    id: int
    date: date
    expected_cash: Money
    counted_cash: Money
    cash_variance: Money
    expected_momo: Money
    counted_momo: Money
    momo_variance: Money
    balanced: bool
    note: Optional[str]
    closed_at: Optional[datetime]


class ExpectedTotalsOut(BaseModel):
    date: date
    cash: Money
    momo: Money


# ----- reports -----------------------------------------------------------
class CommissionRow(BaseModel):
    barber_id: int
    barber: str
    customers_served: int
    revenue: Money
    commission_rate: Money
    commission: Money


class CampaignIn(BaseModel):
    days: int = Field(default=21, ge=1)
    message: str = Field(min_length=5, max_length=320)


class CampaignOut(BaseModel):
    sent: int
