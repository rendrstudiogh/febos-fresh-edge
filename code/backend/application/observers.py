"""Observers that react to domain events (Observer pattern).

BookingService and AppointmentService publish events without knowing who
listens. Adding a reaction (for example a review request) means adding an
observer here and subscribing it in the wiring, with no change to the
publishers.
"""
from __future__ import annotations

import logging

from domain.events import AppointmentBooked, ServiceCompleted
from domain.policies import LoyaltyPolicy
from domain.ports import NotificationError, NotifierFactory
from domain.repositories import (BarberRepository, CustomerRepository,
                                 ServiceRepository)

log = logging.getLogger("febos.observers")


class NotificationObserver:
    """SD-1 steps 9 and 10: sends the booking confirmation (FR-07)."""

    def __init__(self, notifier_factory: NotifierFactory, customers: CustomerRepository,
                 barbers: BarberRepository, services: ServiceRepository):
        self.factory = notifier_factory
        self.customers = customers
        self.barbers = barbers
        self.services = services
        self.failed = []  # UC-03 alternative B: kept for retry

    def handle(self, event: AppointmentBooked) -> None:
        customer = self.customers.get(event.customer_id)
        if customer is None or not customer.phone:
            return
        barber = self.barbers.get(event.barber_id)
        service = self.services.get(event.service_id)
        message = (f"Fresh Edge Barbers: {service.name} with {barber.name} on "
                   f"{event.start_time:%a %d %b at %H:%M} is booked. Ref #{event.appointment_id}.")
        try:
            self.factory.notify(customer.phone, message)
        except NotificationError as exc:  # the booking still stands
            log.warning("SMS failed for appointment %s: %s", event.appointment_id, exc)
            self.failed.append((customer.phone, message))


class LoyaltyObserver:
    """SD-2 step 9: adds loyalty points when a service is completed (FR-08)."""

    def __init__(self, customers: CustomerRepository, policy: LoyaltyPolicy):
        self.customers = customers
        self.policy = policy

    def add_points(self, event: ServiceCompleted) -> None:
        customer = self.customers.get(event.customer_id)
        if customer is None:
            return
        customer.add_points(self.policy.points_for_visit(event.amount_paid))
        self.customers.save(customer)
