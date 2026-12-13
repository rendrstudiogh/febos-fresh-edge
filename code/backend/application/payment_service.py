"""PaymentService: records, corrects and deletes payments (UC-07, FR-12, FR-21)."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from enum import Enum
from decimal import Decimal
from typing import Optional

from domain.appointment import Appointment, CompletedState
from domain.entities import AuditLogEntry, Payment, PaymentMethod, money
from domain.errors import DuplicateRecord, NotFound, PaymentValidationError
from domain.payments import strategy_for
from domain.ports import Clock
from domain.repositories import (AppointmentRepository, AuditLogRepository,
                                 ClosureRepository, PaymentRepository)


def _snapshot(payment: Payment) -> dict:
    """JSON-safe copy of a payment for the audit log."""
    def plain(value):
        if value is None or isinstance(value, (int, bool)):
            return value
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value)
    return {key: plain(value) for key, value in asdict(payment).items()}


class PaymentService:
    def __init__(self, payments: PaymentRepository, audit: AuditLogRepository,
                 closures: ClosureRepository, clock: Clock,
                 appointments: Optional[AppointmentRepository] = None):
        self.payments = payments
        self.audit = audit
        self.closures = closures
        self.clock = clock
        self.appointments = appointments

    def record(self, appointment: Optional[Appointment], method, amount,
               reference: Optional[str], product_sale_id: Optional[int] = None) -> Payment:
        """SD-2 steps 5 to 7: validate with the method's strategy, then save."""
        strategy = strategy_for(method)
        ref = strategy.validate(money(amount), reference)
        if ref and self.payments.get_by_reference(ref):
            raise PaymentValidationError(f"MoMo reference {ref} has already been used.")
        if appointment is not None:
            if self.payments.get_by_appointment(appointment.id):
                raise DuplicateRecord("This appointment already has a payment.")
            if money(amount) != appointment.amount_due:
                raise PaymentValidationError(
                    f"Amount must equal the amount due, GHS {appointment.amount_due}.")
        payment = Payment(
            amount=money(amount), method=strategy.method, reference=ref,
            paid_at=self.clock.now(),
            appointment_id=appointment.id if appointment else None,
            product_sale_id=product_sale_id,
        )
        return self.payments.save(payment)

    def record_for_completed(self, appointment_id: int, method, amount, reference) -> Payment:
        """POST /payments: re-record a payment for a completed visit after a correction."""
        appointment = self.appointments.get(appointment_id) if self.appointments else None
        if appointment is None:
            raise NotFound("Appointment not found.")
        if appointment.status != CompletedState.name:
            raise PaymentValidationError(
                "Payments are taken when the service is completed "
                "(POST /appointments/{id}/complete).")
        return self.record(appointment, method, amount or appointment.amount_due, reference)

    # ----- FR-21: every edit or deletion is audited --------------------------
    def update(self, payment_id: int, actor_account_id: int, method=None,
               amount: Optional[Decimal] = None, reference: Optional[str] = None) -> Payment:
        payment = self._get(payment_id)
        before = _snapshot(payment)
        new_method = PaymentMethod(method) if method else payment.method
        new_amount = money(amount) if amount is not None else payment.amount
        new_ref = reference if reference is not None else payment.reference
        new_ref = strategy_for(new_method).validate(new_amount, new_ref)
        other = self.payments.get_by_reference(new_ref) if new_ref else None
        if other and other.id != payment.id:
            raise PaymentValidationError(f"MoMo reference {new_ref} has already been used.")
        payment.method, payment.amount, payment.reference = new_method, new_amount, new_ref
        payment = self.payments.save(payment)
        self._audit(payment, "update", actor_account_id, before, _snapshot(payment))
        return payment

    def delete(self, payment_id: int, actor_account_id: int) -> None:
        payment = self._get(payment_id)
        self._audit(payment, "delete", actor_account_id, _snapshot(payment), None)
        self.payments.delete(payment_id)

    def _audit(self, payment: Payment, action: str, actor: int, before, after) -> None:
        closed = self.closures.get_by_date(payment.paid_at.date()) is not None
        self.audit.save(AuditLogEntry(
            entity="payment", entity_id=payment.id, action=action,
            actor_account_id=actor, at=self.clock.now(), before=before, after=after,
            day_was_closed=closed,
        ))

    def _get(self, payment_id: int) -> Payment:
        payment = self.payments.get(payment_id)
        if payment is None:
            raise NotFound("Payment not found.")
        return payment
