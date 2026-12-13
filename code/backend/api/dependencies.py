"""Dependency injection wiring (composition root).

This is the only place that names concrete infrastructure classes. Each
request gets one database session (one transaction), the repositories
built on it, an event bus with its observers subscribed, and the services.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWTError

from application.appointment_service import AppointmentService
from application.auth_service import AuthService
from application.booking_service import BookingService
from application.catalog_service import CrudService, CustomerService
from application.config import BusinessRules
from application.inventory_service import InventoryService
from application.observers import LoyaltyObserver, NotificationObserver
from application.payment_service import PaymentService
from application.reconciliation_service import ReconciliationService
from application.referral_service import ReferralService
from application.report_service import ReportService, RetentionService
from domain.entities import Role, UserAccount
from domain.events import AppointmentBooked, ServiceCompleted
from domain.policies import PercentageCommissionPolicy, PointsPerVisitPolicy
from domain.ports import Clock
from infrastructure import repositories as repos
from infrastructure.clock import SystemClock
from infrastructure.config import Settings, get_settings
from infrastructure.database import create_schema, make_engine, make_session_factory
from infrastructure.event_bus import InProcessEventBus
from infrastructure.notifiers import notifier_factory_for
from infrastructure.security import decode_token, hash_password, verify_password


class AppState:
    """Process-wide objects, replaceable in tests."""

    def __init__(self, settings: Settings, clock: Clock = None, rules: BusinessRules = None):
        self.settings = settings
        self.engine = make_engine(settings.database_url)
        create_schema(self.engine)
        self.session_factory = make_session_factory(self.engine)
        self.clock = clock or SystemClock()
        self.rules = rules or BusinessRules()
        self.notifier_factory = notifier_factory_for(settings.notifier_channel)


_state: Optional[AppState] = None


def init_state(state: AppState) -> None:
    global _state
    _state = state


def get_state() -> AppState:
    global _state
    if _state is None:
        _state = AppState(get_settings())
    return _state


def get_session(state: AppState = Depends(get_state)):
    session = state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@dataclass
class Container:
    booking: BookingService
    appointments: AppointmentService
    payments: PaymentService
    reconciliation: ReconciliationService
    referrals: ReferralService
    inventory: InventoryService
    reports: ReportService
    retention: RetentionService
    auth: AuthService
    customers: CustomerService
    barbers: CrudService
    services: CrudService
    products: CrudService
    audit_repo: repos.SqlAuditLogRepository
    account_repo: repos.SqlUserAccountRepository
    event_bus: InProcessEventBus


def get_container(session=Depends(get_session), state: AppState = Depends(get_state)) -> Container:
    clock, rules = state.clock, state.rules
    customers = repos.SqlCustomerRepository(session)
    barbers = repos.SqlBarberRepository(session)
    services = repos.SqlServiceRepository(session)
    products = repos.SqlProductRepository(session)
    sales = repos.SqlProductSaleRepository(session)
    appointments = repos.SqlAppointmentRepository(session)
    payments = repos.SqlPaymentRepository(session)
    closures = repos.SqlClosureRepository(session)
    audit = repos.SqlAuditLogRepository(session)
    accounts = repos.SqlUserAccountRepository(session)

    bus = InProcessEventBus()
    bus.subscribe(AppointmentBooked, NotificationObserver(
        state.notifier_factory, customers, barbers, services).handle)
    bus.subscribe(ServiceCompleted, LoyaltyObserver(customers, PointsPerVisitPolicy()).add_points)

    referrals = ReferralService(customers, rules)
    payment_service = PaymentService(payments, audit, closures, clock, appointments)
    reports = ReportService(appointments, barbers, payments, customers,
                            PercentageCommissionPolicy(), clock)
    return Container(
        booking=BookingService(appointments, barbers, services, customers, bus, clock, rules),
        appointments=AppointmentService(appointments, customers, payments, payment_service,
                                        referrals, bus, clock, rules),
        payments=payment_service,
        reconciliation=ReconciliationService(payments, closures, clock),
        referrals=referrals,
        inventory=InventoryService(products, sales, payment_service, clock),
        reports=reports,
        retention=RetentionService(reports, state.notifier_factory),
        auth=AuthService(accounts, customers, referrals, hash_password, verify_password, clock),
        customers=CustomerService(customers, appointments),
        barbers=CrudService(barbers, "Barber"),
        services=CrudService(services, "Service"),
        products=CrudService(products, "Product"),
        audit_repo=audit,
        account_repo=accounts,
        event_bus=bus,
    )


# ----- authentication and the role guard (FR-20) -------------------------
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")


def current_account(token: str = Depends(oauth2), c: Container = Depends(get_container),
                    state: AppState = Depends(get_state)) -> UserAccount:
    unauthorised = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token",
                                 headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_token(token, state.settings.jwt_secret)
    except PyJWTError:
        raise unauthorised
    account = c.account_repo.get(int(payload["sub"]))
    if account is None:
        raise unauthorised
    return account


def require_roles(*roles: Role) -> Callable:
    """Dependency factory: 403 unless the caller has one of `roles`."""

    def guard(account: UserAccount = Depends(current_account)) -> UserAccount:
        if account.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"This action needs role: {', '.join(r.value for r in roles)}")
        return account

    return guard


OWNER = require_roles(Role.OWNER)
STAFF = require_roles(Role.BARBER, Role.OWNER)
ANY_USER = require_roles(Role.CUSTOMER, Role.BARBER, Role.OWNER)
