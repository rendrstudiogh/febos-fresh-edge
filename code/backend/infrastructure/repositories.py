"""SQLAlchemy implementations of the domain repository interfaces.

Each repository converts between a table row and a domain dataclass, so
the domain never sees SQLAlchemy objects.
"""
from __future__ import annotations

from dataclasses import fields
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Type

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from domain import repositories as ports
from domain.errors import SlotConflict
from domain.appointment import ACTIVE_STATUSES, Appointment, CompletedState
from domain.entities import (AuditLogEntry, Barber, Customer, DailyClosure, Payment,
                             PaymentMethod, Product, ProductSale, Service, UserAccount, money)
from infrastructure import orm_models as rows


class SqlRepository:
    entity: Type
    row: Type

    def __init__(self, session: Session):
        self.session = session

    def _to_entity(self, row):
        if row is None:
            return None
        return self.entity(**{f.name: getattr(row, f.name) for f in fields(self.entity)
                              if hasattr(row, f.name)})

    def _values(self, entity) -> dict:
        return {f.name: getattr(entity, f.name) for f in fields(entity)
                if f.name != "id" and hasattr(self.row, f.name)}

    def get(self, entity_id: int):
        return self._to_entity(self.session.get(self.row, entity_id))

    def list(self) -> List:
        return [self._to_entity(r) for r in
                self.session.scalars(select(self.row).order_by(self.row.id))]

    def save(self, entity):
        if entity.id is None:
            row = self.row(**self._values(entity))
            self.session.add(row)
        else:
            row = self.session.get(self.row, entity.id)
            for key, value in self._values(entity).items():
                setattr(row, key, value)
        self.session.flush()
        entity.id = row.id
        return entity

    def delete(self, entity_id: int) -> None:
        row = self.session.get(self.row, entity_id)
        if row is not None:
            self.session.delete(row)
            self.session.flush()

    def _first(self, stmt):
        return self._to_entity(self.session.scalars(stmt).first())


class SqlCustomerRepository(SqlRepository, ports.CustomerRepository):
    entity, row = Customer, rows.CustomerRow

    def get_by_phone(self, phone):
        return self._first(select(self.row).where(self.row.phone == phone))

    def get_by_referral_code(self, code):
        return self._first(select(self.row).where(self.row.referral_code == code))


class SqlBarberRepository(SqlRepository, ports.BarberRepository):
    entity, row = Barber, rows.BarberRow


class SqlServiceRepository(SqlRepository, ports.ServiceRepository):
    entity, row = Service, rows.ServiceRow


class SqlProductRepository(SqlRepository, ports.ProductRepository):
    entity, row = Product, rows.ProductRow


class SqlProductSaleRepository(SqlRepository, ports.ProductSaleRepository):
    entity, row = ProductSale, rows.ProductSaleRow


class SqlAppointmentRepository(SqlRepository, ports.AppointmentRepository):
    entity, row = Appointment, rows.AppointmentRow

    def save(self, entity):
        try:
            return super().save(entity)
        except IntegrityError as exc:
            message = str(exc.orig)
            if "uq_active_barber_start" in message or \
                    "appointments.barber_id, appointments.start_time" in message:
                # Lost a race for the same slot: report it as the FR-04 conflict (409).
                # The request's transaction is rolled back by the API layer.
                raise SlotConflict("That time has just been booked by someone else. "
                                   "Choose another slot.") from exc
            raise

    def find_conflicts(self, barber_id, start, end, exclude_id=None):
        r = self.row
        stmt = select(r).where(r.barber_id == barber_id, r.status.in_(ACTIVE_STATUSES),
                               r.start_time < end, r.end_time > start)
        if exclude_id is not None:
            stmt = stmt.where(r.id != exclude_id)
        return [self._to_entity(x) for x in self.session.scalars(stmt)]

    def list_for(self, barber_id=None, customer_id=None, day=None):
        r = self.row
        stmt = select(r).order_by(r.start_time)
        if barber_id is not None:
            stmt = stmt.where(r.barber_id == barber_id)
        if customer_id is not None:
            stmt = stmt.where(r.customer_id == customer_id)
        if day is not None:
            begin = datetime.combine(day, time.min)
            stmt = stmt.where(r.start_time >= begin, r.start_time < begin + timedelta(days=1))
        return [self._to_entity(x) for x in self.session.scalars(stmt)]

    def count_completed_for_customer(self, customer_id):
        r = self.row
        return self.session.scalar(select(func.count()).select_from(r).where(
            r.customer_id == customer_id, r.status == CompletedState.name)) or 0


class SqlPaymentRepository(SqlRepository, ports.PaymentRepository):
    entity, row = Payment, rows.PaymentRow

    def sum_by_method(self, day: date) -> Dict[PaymentMethod, Decimal]:
        r = self.row
        begin = datetime.combine(day, time.min)
        stmt = (select(r.method, func.coalesce(func.sum(r.amount), 0))
                .where(r.paid_at >= begin, r.paid_at < begin + timedelta(days=1))
                .group_by(r.method))
        return {PaymentMethod(m): money(total) for m, total in self.session.execute(stmt)}

    def get_by_appointment(self, appointment_id):
        return self._first(select(self.row).where(self.row.appointment_id == appointment_id))

    def get_by_reference(self, reference):
        return self._first(select(self.row).where(self.row.reference == reference))


class SqlClosureRepository(SqlRepository, ports.ClosureRepository):
    entity, row = DailyClosure, rows.DailyClosureRow

    def get_by_date(self, day):
        return self._first(select(self.row).where(self.row.date == day))


class SqlAuditLogRepository(SqlRepository, ports.AuditLogRepository):
    entity, row = AuditLogEntry, rows.AuditLogRow


class SqlUserAccountRepository(SqlRepository, ports.UserAccountRepository):
    entity, row = UserAccount, rows.UserAccountRow

    def get_by_phone(self, phone):
        return self._first(select(self.row).where(self.row.phone == phone))
