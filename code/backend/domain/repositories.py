"""Repository interfaces (Repository pattern, Interface Segregation).

One small interface per aggregate. Application services depend only on
these; the SQLAlchemy versions live in infrastructure/ and in-memory fakes
live in tests/.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, Generic, List, Optional, TypeVar

from domain.appointment import Appointment
from domain.entities import (AuditLogEntry, Barber, Customer, DailyClosure, Payment,
                             PaymentMethod, Product, ProductSale, Service, UserAccount)

T = TypeVar("T")


class Repository(ABC, Generic[T]):
    @abstractmethod
    def get(self, entity_id: int) -> Optional[T]:
        ...

    @abstractmethod
    def list(self) -> List[T]:
        ...

    @abstractmethod
    def save(self, entity: T) -> T:
        """Insert when id is None, otherwise update. Returns the entity with its id."""

    @abstractmethod
    def delete(self, entity_id: int) -> None:
        ...


class CustomerRepository(Repository[Customer]):
    @abstractmethod
    def get_by_phone(self, phone: str) -> Optional[Customer]:
        ...

    @abstractmethod
    def get_by_referral_code(self, code: str) -> Optional[Customer]:
        ...


class BarberRepository(Repository[Barber]):
    pass


class ServiceRepository(Repository[Service]):
    pass


class ProductRepository(Repository[Product]):
    pass


class ProductSaleRepository(Repository[ProductSale]):
    pass


class AppointmentRepository(Repository[Appointment]):
    @abstractmethod
    def find_conflicts(self, barber_id: int, start: datetime, end: datetime,
                       exclude_id: Optional[int] = None) -> List[Appointment]:
        """Active (Booked or InService) appointments overlapping [start, end)."""

    @abstractmethod
    def list_for(self, barber_id: Optional[int] = None, customer_id: Optional[int] = None,
                 day: Optional[date] = None) -> List[Appointment]:
        ...

    @abstractmethod
    def count_completed_for_customer(self, customer_id: int) -> int:
        ...


class PaymentRepository(Repository[Payment]):
    @abstractmethod
    def sum_by_method(self, day: date) -> Dict[PaymentMethod, Decimal]:
        ...

    @abstractmethod
    def get_by_appointment(self, appointment_id: int) -> Optional[Payment]:
        ...

    @abstractmethod
    def get_by_reference(self, reference: str) -> Optional[Payment]:
        ...


class ClosureRepository(Repository[DailyClosure]):
    @abstractmethod
    def get_by_date(self, day: date) -> Optional[DailyClosure]:
        ...


class AuditLogRepository(Repository[AuditLogEntry]):
    pass


class UserAccountRepository(Repository[UserAccount]):
    @abstractmethod
    def get_by_phone(self, phone: str) -> Optional[UserAccount]:
        ...
