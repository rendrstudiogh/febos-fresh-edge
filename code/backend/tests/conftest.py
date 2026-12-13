"""Shared fixtures. `world` wires the application layer to in-memory fakes."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import pytest

os.environ.setdefault("FEBOS_BCRYPT_ROUNDS", "4")  # fast hashing in tests only
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application.appointment_service import AppointmentService  # noqa: E402
from application.auth_service import AuthService  # noqa: E402
from application.booking_service import BookingService  # noqa: E402
from application.inventory_service import InventoryService  # noqa: E402
from application.observers import LoyaltyObserver, NotificationObserver  # noqa: E402
from application.payment_service import PaymentService  # noqa: E402
from application.reconciliation_service import ReconciliationService  # noqa: E402
from application.referral_service import ReferralService  # noqa: E402
from application.report_service import ReportService, RetentionService  # noqa: E402
from domain.entities import Barber, Customer, Product, Service  # noqa: E402
from domain.events import AppointmentBooked, ServiceCompleted  # noqa: E402
from domain.policies import PercentageCommissionPolicy, PointsPerVisitPolicy  # noqa: E402
from infrastructure.event_bus import InProcessEventBus  # noqa: E402
from tests import fakes  # noqa: E402

# Monday 14 December 2026, 08:00: before opening, so 09:00 to 19:00 slots are in the future.
MONDAY_8AM = datetime(2026, 12, 14, 8, 0)


@dataclass
class World:
    clock: fakes.FixedClock
    customers: fakes.FakeCustomers
    barbers: fakes.FakeBarbers
    services: fakes.FakeServices
    products: fakes.FakeProducts
    appointments: fakes.FakeAppointments
    payments: fakes.FakePayments
    closures: fakes.FakeClosures
    audit: fakes.FakeAudit
    bus: InProcessEventBus
    sms: fakes.RecordingNotifierFactory
    notification_observer: NotificationObserver
    booking: BookingService
    appointment_service: AppointmentService
    payment_service: PaymentService
    reconciliation: ReconciliationService
    referrals: ReferralService
    inventory: InventoryService
    reports: ReportService
    retention: RetentionService
    auth: AuthService
    haircut: Service
    beard: Service
    kojo: Barber
    yaw: Barber
    ama: Customer


def build_world(sms_fails: bool = False) -> World:
    clock = fakes.FixedClock(MONDAY_8AM)
    customers, barbers, services = fakes.FakeCustomers(), fakes.FakeBarbers(), fakes.FakeServices()
    products, sales = fakes.FakeProducts(), fakes.FakeSales()
    appointments, payments = fakes.FakeAppointments(), fakes.FakePayments()
    closures, audit, accounts = fakes.FakeClosures(), fakes.FakeAudit(), fakes.FakeAccounts()
    bus = InProcessEventBus()
    sms = fakes.RecordingNotifierFactory(fail=sms_fails)
    notification_observer = NotificationObserver(sms, customers, barbers, services)
    bus.subscribe(AppointmentBooked, notification_observer.handle)
    bus.subscribe(ServiceCompleted, LoyaltyObserver(customers, PointsPerVisitPolicy()).add_points)

    referrals = ReferralService(customers)
    payment_service = PaymentService(payments, audit, closures, clock, appointments)
    reports = ReportService(appointments, barbers, payments, customers,
                            PercentageCommissionPolicy(), clock)
    world = World(
        clock=clock, customers=customers, barbers=barbers, services=services, products=products,
        appointments=appointments, payments=payments, closures=closures, audit=audit, bus=bus,
        sms=sms, notification_observer=notification_observer,
        booking=BookingService(appointments, barbers, services, customers, bus, clock),
        appointment_service=AppointmentService(appointments, customers, payments,
                                               payment_service, referrals, bus, clock),
        payment_service=payment_service,
        reconciliation=ReconciliationService(payments, closures, clock),
        referrals=referrals,
        inventory=InventoryService(products, sales, payment_service, clock),
        reports=reports,
        retention=RetentionService(reports, sms),
        auth=AuthService(accounts, customers, referrals, lambda p: "hashed:" + p,
                         lambda p, h: h == "hashed:" + p, clock),
        haircut=services.save(Service("Haircut", Decimal("30.00"), 30)),
        beard=services.save(Service("Beard trim", Decimal("15.00"), 15)),
        kojo=barbers.save(Barber("Kojo", "+233240000001")),
        yaw=barbers.save(Barber("Yaw", "+233240000002")),
        ama=customers.save(Customer("Ama Mensah", "+233550000001", referral_code="FEAMA001")),
    )
    products.save(Product("Pomade", Decimal("35.00"), stock=5, reorder_level=2))
    return world


@pytest.fixture
def world() -> World:
    return build_world()


def at(hour: int, minute: int = 0, day: int = 14) -> datetime:
    return datetime(2026, 12, day, hour, minute)
