"""ReportService: commission (FR-16) and lapsed customers (FR-18)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List

from domain.appointment import CompletedState
from domain.entities import ZERO, Customer, money
from domain.policies import CommissionPolicy
from domain.ports import Clock, NotifierFactory
from domain.repositories import (AppointmentRepository, BarberRepository,
                                 CustomerRepository, PaymentRepository)


class ReportService:
    def __init__(self, appointments: AppointmentRepository, barbers: BarberRepository,
                 payments: PaymentRepository, customers: CustomerRepository,
                 commission: CommissionPolicy, clock: Clock):
        self.appointments = appointments
        self.barbers = barbers
        self.payments = payments
        self.customers = customers
        self.commission = commission
        self.clock = clock

    def commission_report(self, start: date, end: date) -> List[dict]:
        rows = []
        for barber in self.barbers.list():
            visits = [a for a in self.appointments.list_for(barber_id=barber.id)
                      if a.status == CompletedState.name and start <= a.start_time.date() <= end]
            revenue = money(sum((a.amount_due for a in visits), ZERO))
            rows.append({
                "barber_id": barber.id, "barber": barber.name,
                "customers_served": len(visits), "revenue": revenue,
                "commission_rate": barber.commission_rate,
                "commission": self.commission.commission(revenue, barber.commission_rate),
            })
        return rows

    def lapsed_customers(self, days: int = 21) -> List[Customer]:
        cutoff = self.clock.now() - timedelta(days=days)
        lapsed = []
        for customer in self.customers.list():
            if not customer.phone:
                continue
            visits = [a for a in self.appointments.list_for(customer_id=customer.id)
                      if a.status == CompletedState.name]
            if visits and max(a.start_time for a in visits) < cutoff:
                lapsed.append(customer)
        return lapsed


class RetentionService:
    """UC-12 Run retention campaign: includes Send message."""

    def __init__(self, reports: ReportService, notifier_factory: NotifierFactory):
        self.reports = reports
        self.factory = notifier_factory

    def send_win_back(self, days: int, message: str) -> int:
        sent = 0
        for customer in self.reports.lapsed_customers(days):
            self.factory.notify(customer.phone, message)
            sent += 1
        return sent
