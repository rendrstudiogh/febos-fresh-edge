"""AppointmentService (SD-2): completion with payment, loyalty, cancellation rules."""
from decimal import Decimal

import pytest

from application.appointment_service import PaymentDetails
from application.booking_service import BookingRequest
from domain.entities import Role
from domain.errors import BookingRuleViolation, InvalidTransition, PaymentValidationError
from domain.events import ServiceCompleted
from tests.conftest import at


@pytest.fixture
def booked(world):
    return world.booking.create_booking(
        BookingRequest(world.ama.id, world.haircut.id, at(10), world.kojo.id))


def test_complete_with_cash_records_payment_and_adds_loyalty_points(world, booked):
    world.appointment_service.start(booked.id)
    receipt = world.appointment_service.complete(booked.id, PaymentDetails("cash"))
    assert receipt.appointment.status == "Completed"
    assert receipt.payment.amount == Decimal("30.00") and receipt.payment.method == "cash"
    assert world.payments.get_by_appointment(booked.id) is not None
    assert isinstance(world.bus.published[-1], ServiceCompleted)
    assert world.customers.get(world.ama.id).loyalty_points == 10   # LoyaltyObserver


def test_complete_with_momo(world, booked):
    world.appointment_service.start(booked.id)
    receipt = world.appointment_service.complete(
        booked.id, PaymentDetails("momo", Decimal("30"), "MP2612140009"))
    assert receipt.payment.reference == "MP2612140009"


def test_momo_without_reference_leaves_appointment_in_service(world, booked):
    world.appointment_service.start(booked.id)
    with pytest.raises(PaymentValidationError):
        world.appointment_service.complete(booked.id, PaymentDetails("momo"))
    assert world.appointments.get(booked.id).status == "InService"
    assert world.payments.list() == []
    assert world.customers.get(world.ama.id).loyalty_points == 0


def test_payment_method_is_required(world, booked):
    world.appointment_service.start(booked.id)
    with pytest.raises(PaymentValidationError, match="method is required"):
        world.appointment_service.complete(booked.id, PaymentDetails(None))


def test_cannot_complete_before_starting(world, booked):
    with pytest.raises(InvalidTransition):
        world.appointment_service.complete(booked.id, PaymentDetails("cash"))
    assert world.payments.list() == []


def test_loyalty_accumulates_over_visits(world):
    for hour in (10, 11, 12):
        a = world.booking.create_booking(
            BookingRequest(world.ama.id, world.haircut.id, at(hour), world.kojo.id))
        world.appointment_service.start(a.id)
        world.appointment_service.complete(a.id, PaymentDetails("cash"))
    assert world.customers.get(world.ama.id).loyalty_points == 30


def test_customer_cancellation_needs_one_hour_notice(world, booked):
    world.clock.current = at(9, 15)
    with pytest.raises(BookingRuleViolation):
        world.appointment_service.cancel(booked.id, Role.CUSTOMER)
    assert world.appointment_service.cancel(booked.id, Role.OWNER).status == "Cancelled"


def test_customer_can_cancel_in_time(world, booked):
    assert world.appointment_service.cancel(booked.id, Role.CUSTOMER).status == "Cancelled"


def test_no_show_only_after_grace_period(world, booked):
    world.clock.current = at(10, 10)
    with pytest.raises(BookingRuleViolation):
        world.appointment_service.mark_no_show(booked.id)
    world.clock.current = at(10, 15)
    assert world.appointment_service.mark_no_show(booked.id).status == "NoShow"


def test_delete_rules(world, booked):
    world.appointment_service.start(booked.id)
    with pytest.raises(InvalidTransition):
        world.appointment_service.delete(booked.id)
    other = world.booking.create_booking(
        BookingRequest(world.ama.id, world.haircut.id, at(11), world.kojo.id))
    world.appointment_service.delete(other.id)
    assert world.appointments.get(other.id) is None


def test_cannot_start_an_appointment_on_a_different_day(world):
    tuesday = world.booking.create_booking(
        BookingRequest(world.ama.id, world.haircut.id, at(10, day=15), world.kojo.id))
    with pytest.raises(BookingRuleViolation, match="only be started on that day"):
        world.appointment_service.start(tuesday.id)     # the clock says Monday
    assert world.appointments.get(tuesday.id).status == "Booked"
