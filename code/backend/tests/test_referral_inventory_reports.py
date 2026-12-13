"""FR-22 referrals, FR-13/FR-17 stock, FR-16 commission, FR-18 retention, UC-02 auth."""
from decimal import Decimal

import pytest

from application.appointment_service import PaymentDetails
from application.booking_service import BookingRequest
from application.catalog_service import CrudService, CustomerService
from domain.entities import Customer, Product, Role
from domain.errors import (AuthenticationFailed, DuplicateRecord, InsufficientStock,
                           InvalidReferralCode, NotFound, PaymentValidationError)
from domain.policies import PointsPerVisitPolicy
from tests.conftest import at


def visit(world, customer, hour, method="cash", day=14):
    a = world.booking.create_booking(
        BookingRequest(customer.id, world.haircut.id, at(hour, day=day), world.kojo.id))
    world.appointment_service.start(a.id)
    return world.appointment_service.complete(a.id, PaymentDetails(method))


# ----- referrals -------------------------------------------------------------
def test_referral_discount_for_both_parties(world):
    kofi = world.auth.register_customer("Kofi", "+233550000009", "secret123",
                                        referral_code="feama001")
    assert kofi.referred_by_id == world.ama.id and kofi.referral_code.startswith("FE")

    first = visit(world, kofi, 10)                       # new customer's first completed visit
    assert first.appointment.discount == Decimal("3.00")
    assert first.payment.amount == Decimal("27.00")
    assert world.customers.get(world.ama.id).referral_credits == 1

    second = visit(world, world.customers.get(kofi.id), 11)
    assert second.payment.amount == Decimal("30.00")     # only the first visit is discounted

    ama_visit = visit(world, world.customers.get(world.ama.id), 12)
    assert ama_visit.payment.amount == Decimal("27.00")  # referrer's credit used
    assert world.customers.get(world.ama.id).referral_credits == 0


def test_invalid_referral_codes(world):
    with pytest.raises(InvalidReferralCode):
        world.auth.register_customer("X", "+233550000010", "secret123", referral_code="NOPE")
    with pytest.raises(InvalidReferralCode):
        world.referrals.link_referrer(world.ama, "FEAMA001")   # own code


def test_no_referral_means_no_discount(world):
    assert world.referrals.apply_discount(Customer("Solo", None), Decimal("30")) == 0


# ----- auth -------------------------------------------------------------------
def test_register_and_authenticate(world):
    world.auth.register_customer("Kofi", "+233550000009", "secret123")
    account = world.auth.authenticate("+233550000009", "secret123")
    assert account.role == Role.CUSTOMER
    with pytest.raises(AuthenticationFailed):
        world.auth.authenticate("+233550000009", "wrong")
    with pytest.raises(DuplicateRecord):
        world.auth.register_customer("Kofi", "+233550000009", "secret123")
    staff = world.auth.create_staff_account("+233240000001", "barber123", Role.BARBER, 1)
    assert staff.barber_id == 1
    with pytest.raises(DuplicateRecord):
        world.auth.create_staff_account("+233240000001", "barber123", Role.BARBER, 1)


# ----- stock --------------------------------------------------------------------
def test_product_sale_decrements_stock_and_records_payment(world):
    sale, payment, product = world.inventory.sell(1, 2, "cash")
    assert product.stock == 3 and world.products.get(1).stock == 3
    assert payment.amount == Decimal("70.00") and payment.product_sale_id == sale.id


def test_sale_that_would_make_stock_negative_is_rejected(world):
    with pytest.raises(InsufficientStock):
        world.inventory.sell(1, 6, "cash")
    with pytest.raises(InsufficientStock):
        world.inventory.sell(1, 0, "cash")
    assert world.products.get(1).stock == 5 and world.payments.list() == []


def test_sale_with_invalid_payment_does_not_change_stock(world):
    with pytest.raises(PaymentValidationError):
        world.inventory.sell(1, 1, "momo")
    assert world.products.get(1).stock == 5


def test_unknown_product(world):
    with pytest.raises(NotFound):
        world.inventory.sell(99, 1, "cash")


def test_low_stock_list(world):
    world.inventory.sell(1, 3, "cash")
    assert [p.name for p in world.inventory.low_stock()] == ["Pomade"]


# ----- reports and retention ----------------------------------------------------
def test_commission_report(world):
    visit(world, world.ama, 10)
    visit(world, world.ama, 11)
    rows = {r["barber"]: r for r in world.reports.commission_report(at(0).date(), at(0).date())}
    assert rows["Kojo"]["customers_served"] == 2 and rows["Kojo"]["revenue"] == Decimal("60.00")
    assert rows["Kojo"]["commission"] == Decimal("18.00")       # 30 percent
    assert rows["Yaw"]["customers_served"] == 0


def test_lapsed_customers_and_win_back_campaign(world):
    visit(world, world.ama, 10, day=14)
    world.clock.current = at(10, day=14).replace(month=12, day=31)
    assert [c.name for c in world.reports.lapsed_customers(days=14)] == ["Ama Mensah"]
    assert world.reports.lapsed_customers(days=30) == []
    sent = world.retention.send_win_back(14, "We miss you: 10% off this week")
    assert sent == 1 and world.sms.notifier.sent[-1][1].startswith("We miss you")


# ----- generic CRUD service --------------------------------------------------------
def test_crud_service_create_read_update_delete(world):
    crud = CrudService(world.products, "Product")
    product = crud.create(Product("Gel", Decimal("20"), 4))
    assert crud.get(product.id).name == "Gel"
    assert crud.update(product.id, {"price": Decimal("22"), "id": 999}).price == Decimal("22")
    assert len(crud.list()) == 2
    crud.delete(product.id)
    with pytest.raises(NotFound):
        crud.get(product.id)


def test_customer_delete_anonymises_when_history_exists(world):
    service = CustomerService(world.customers, world.appointments)
    visit(world, world.ama, 10)
    service.delete(world.ama.id)
    assert world.customers.get(world.ama.id).phone is None
    loner = world.customers.save(Customer("No visits", "+233550000077"))
    service.delete(loner.id)
    assert world.customers.get(loner.id) is None


def test_points_policy_and_negative_points():
    assert PointsPerVisitPolicy(5).points_for_visit(Decimal("30")) == 5
    with pytest.raises(ValueError):
        Customer("A", None).add_points(-1)
