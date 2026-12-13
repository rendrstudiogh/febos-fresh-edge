"""In-memory fakes of the repository interfaces and ports.

They let the application services be tested with no database or web
server (report Section 13.1, Repository pattern justification).
"""
from __future__ import annotations

import copy
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from domain import repositories as ports
from domain.appointment import ACTIVE_STATUSES, CompletedState
from domain.entities import money
from domain.ports import Clock, NotificationError, Notifier, NotifierFactory


class InMemoryRepository:
    def __init__(self):
        self.items = {}
        self._next = 1

    def get(self, entity_id):
        item = self.items.get(entity_id)
        return copy.deepcopy(item)

    def list(self):
        return [copy.deepcopy(v) for _, v in sorted(self.items.items())]

    def save(self, entity):
        if entity.id is None:
            entity.id = self._next
            self._next += 1
        self.items[entity.id] = copy.deepcopy(entity)
        return entity

    def delete(self, entity_id):
        self.items.pop(entity_id, None)

    def _find(self, predicate):
        return next((copy.deepcopy(v) for v in self.items.values() if predicate(v)), None)


class FakeCustomers(InMemoryRepository, ports.CustomerRepository):
    def get_by_phone(self, phone):
        return self._find(lambda c: c.phone == phone)

    def get_by_referral_code(self, code):
        return self._find(lambda c: c.referral_code == code)


class FakeBarbers(InMemoryRepository, ports.BarberRepository):
    pass


class FakeServices(InMemoryRepository, ports.ServiceRepository):
    pass


class FakeProducts(InMemoryRepository, ports.ProductRepository):
    pass


class FakeSales(InMemoryRepository, ports.ProductSaleRepository):
    pass


class FakeAudit(InMemoryRepository, ports.AuditLogRepository):
    pass


class FakeAccounts(InMemoryRepository, ports.UserAccountRepository):
    def get_by_phone(self, phone):
        return self._find(lambda a: a.phone == phone)


class FakeAppointments(InMemoryRepository, ports.AppointmentRepository):
    def find_conflicts(self, barber_id, start, end, exclude_id=None):
        return [copy.deepcopy(a) for a in self.items.values()
                if a.barber_id == barber_id and a.status in ACTIVE_STATUSES
                and a.id != exclude_id and a.overlaps(start, end)]

    def list_for(self, barber_id=None, customer_id=None, day=None):
        return [copy.deepcopy(a) for a in sorted(self.items.values(), key=lambda a: a.start_time)
                if (barber_id is None or a.barber_id == barber_id)
                and (customer_id is None or a.customer_id == customer_id)
                and (day is None or a.start_time.date() == day)]

    def count_completed_for_customer(self, customer_id):
        return sum(1 for a in self.items.values()
                   if a.customer_id == customer_id and a.status == CompletedState.name)


class FakePayments(InMemoryRepository, ports.PaymentRepository):
    def sum_by_method(self, day):
        totals = defaultdict(lambda: Decimal("0"))
        for p in self.items.values():
            if p.paid_at.date() == day:
                totals[p.method] += p.amount
        return {k: money(v) for k, v in totals.items()}

    def get_by_appointment(self, appointment_id):
        return self._find(lambda p: p.appointment_id == appointment_id)

    def get_by_reference(self, reference):
        return self._find(lambda p: p.reference == reference)


class FakeClosures(InMemoryRepository, ports.ClosureRepository):
    def get_by_date(self, day):
        return self._find(lambda c: c.date == day)


class FixedClock(Clock):
    def __init__(self, now: datetime):
        self.current = now

    def now(self):
        return self.current


class RecordingNotifier(Notifier):
    def __init__(self, fail=False):
        self.sent = []
        self.fail = fail

    def send(self, to_phone, message):
        if self.fail:
            raise NotificationError("gateway unreachable")
        self.sent.append((to_phone, message))


class RecordingNotifierFactory(NotifierFactory):
    def __init__(self, fail=False):
        self.notifier = RecordingNotifier(fail)

    def create_notifier(self):
        return self.notifier
