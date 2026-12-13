"""AppointmentService: runs the appointment lifecycle (UC-06, SD-2)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Optional

from application.config import BusinessRules
from application.payment_service import PaymentService
from application.referral_service import ReferralService
from domain.appointment import Appointment, BookedState, CompletedState, InServiceState
from domain.entities import Payment, Role
from domain.errors import BookingRuleViolation, InvalidTransition, NotFound
from domain.events import EventBus, ServiceCompleted
from domain.ports import Clock
from domain.repositories import (AppointmentRepository, CustomerRepository,
                                 PaymentRepository)


@dataclass
class PaymentDetails:
    method: Optional[str]
    amount: Optional[Decimal] = None   # defaults to the amount due
    reference: Optional[str] = None


@dataclass
class Receipt:
    appointment: Appointment
    payment: Payment


class AppointmentService:
    def __init__(self, appointments: AppointmentRepository, customers: CustomerRepository,
                 payments: PaymentRepository, payment_service: PaymentService,
                 referrals: ReferralService, events: EventBus, clock: Clock,
                 rules: BusinessRules = BusinessRules()):
        self.appointments = appointments
        self.customers = customers
        self.payments = payments
        self.payment_service = payment_service
        self.referrals = referrals
        self.events = events
        self.clock = clock
        self.rules = rules

    def get(self, appointment_id: int) -> Appointment:
        appointment = self.appointments.get(appointment_id)
        if appointment is None:
            raise NotFound("Appointment not found.")
        return appointment

    def start(self, appointment_id: int) -> Appointment:
        appointment = self.get(appointment_id)
        if appointment.status == BookedState.name and \
                appointment.start_time.date() != self.clock.now().date():
            raise BookingRuleViolation(
                f"This appointment is on {appointment.start_time:%a %d %b}; "
                "it can only be started on that day.")
        appointment.start()  # Booked -> InService, otherwise InvalidTransition
        return self.appointments.save(appointment)

    def complete(self, appointment_id: int, payment: PaymentDetails) -> Receipt:
        """SD-2: transition to Completed, take payment, publish ServiceCompleted.

        Nothing is saved until the transition and the payment are both valid,
        and the request runs in one database transaction, so a failed payment
        leaves the appointment InService.
        """
        appointment = self.get(appointment_id)
        appointment.complete()                                    # step 4 (State)
        customer = self.customers.get(appointment.customer_id)
        appointment.discount = self.referrals.apply_discount(customer, appointment.price)
        amount = payment.amount if payment.amount is not None else appointment.amount_due
        recorded = self.payment_service.record(                   # steps 5 to 7
            appointment, payment.method, amount, payment.reference)
        self.customers.save(customer)
        appointment = self.appointments.save(appointment)
        self.events.publish(ServiceCompleted(                     # step 8
            occurred_at=self.clock.now(), appointment_id=appointment.id,
            customer_id=appointment.customer_id, barber_id=appointment.barber_id,
            amount_paid=recorded.amount,
        ))
        return Receipt(appointment, recorded)                     # step 10

    def cancel(self, appointment_id: int, actor_role: Role) -> Appointment:
        appointment = self.get(appointment_id)
        if actor_role == Role.CUSTOMER:  # FR-05: one hour notice for customers
            limit = appointment.start_time - timedelta(
                minutes=self.rules.cancellation_notice_minutes)
            if self.clock.now() > limit:
                raise BookingRuleViolation(
                    "Appointments can only be cancelled at least one hour before they start.")
        appointment.cancel()
        return self.appointments.save(appointment)

    def mark_no_show(self, appointment_id: int) -> Appointment:
        appointment = self.get(appointment_id)
        grace = appointment.start_time + timedelta(minutes=self.rules.no_show_grace_minutes)
        if appointment.status == BookedState.name and self.clock.now() < grace:
            raise BookingRuleViolation(
                f"A customer can be marked as no-show {self.rules.no_show_grace_minutes} "
                "minutes after the start time.")
        appointment.mark_no_show()
        return self.appointments.save(appointment)

    def delete(self, appointment_id: int) -> None:
        appointment = self.get(appointment_id)
        if appointment.status in (CompletedState.name, InServiceState.name):
            raise InvalidTransition(
                "Completed or in-service visits cannot be deleted; they hold payment records.")
        self.appointments.delete(appointment_id)
