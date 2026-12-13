"""BookingService: FR-04 double booking, availability, walk-ins, Observer on booking."""
from datetime import timedelta

import pytest

from application.booking_service import BookingRequest
from domain.entities import Role
from domain.errors import BookingRuleViolation, InvalidTransition, NotFound, SlotConflict
from domain.events import AppointmentBooked
from tests.conftest import at, build_world


def book(world, start, barber=None, service=None, customer=None):
    return world.booking.create_booking(BookingRequest(
        customer_id=(customer or world.ama).id, service_id=(service or world.haircut).id,
        start_time=start, barber_id=barber.id if barber else None))


def test_booking_creates_booked_appointment_and_publishes_event(world):
    appointment = book(world, at(14), world.kojo)
    assert appointment.status == "Booked" and appointment.end_time == at(14, 30)
    assert isinstance(world.bus.published[-1], AppointmentBooked)


def test_booking_sends_sms_confirmation_through_observer(world):
    book(world, at(14), world.kojo)
    [(phone, message)] = world.sms.notifier.sent
    assert phone == "+233550000001" and "Haircut with Kojo" in message and "14:00" in message


def test_fr04_overlapping_booking_is_rejected(world):
    book(world, at(14), world.kojo)                    # 14:00 to 14:30
    with pytest.raises(SlotConflict):
        book(world, at(14, 15), world.kojo)            # acceptance criterion in 8.3
    assert len(world.appointments.list()) == 1


def test_back_to_back_and_other_barber_are_allowed(world):
    book(world, at(14), world.kojo)
    book(world, at(14, 30), world.kojo)
    book(world, at(14, 15), world.yaw)
    assert len(world.appointments.list()) == 3


def test_cancelled_booking_frees_the_slot(world):
    first = book(world, at(14), world.kojo)
    world.appointment_service.cancel(first.id, Role.OWNER)
    assert book(world, at(14), world.kojo).id != first.id


def test_any_barber_picks_a_free_barber_or_conflicts(world):
    book(world, at(15), world.kojo)
    assert book(world, at(15)).barber_id == world.yaw.id
    with pytest.raises(SlotConflict):
        book(world, at(15))


@pytest.mark.parametrize("start", [at(8, 30), at(18, 45), at(10, day=13), at(7, day=14)])
def test_bookings_outside_opening_hours_are_rejected(world, start):
    with pytest.raises(BookingRuleViolation):
        book(world, start, world.kojo)


def test_booking_in_the_past_is_rejected(world):
    world.clock.current = at(12)
    with pytest.raises(BookingRuleViolation, match="past"):
        book(world, at(11), world.kojo)


def test_unknown_or_inactive_references_are_rejected(world):
    with pytest.raises(NotFound):
        world.booking.create_booking(BookingRequest(999, world.haircut.id, at(10), world.kojo.id))
    with pytest.raises(NotFound):
        world.booking.create_booking(BookingRequest(world.ama.id, 999, at(10), world.kojo.id))
    with pytest.raises(NotFound):
        world.booking.create_booking(BookingRequest(world.ama.id, world.haircut.id, at(10), 999))


def test_available_slots_skip_booked_times(world):
    book(world, at(10), world.kojo)
    slots = world.booking.available_slots(world.kojo.id, world.haircut.id, at(0).date())
    assert at(10) not in slots and at(9, 30) in slots and at(10, 30) in slots
    assert slots[-1] == at(18, 30) and len(slots) == 19
    assert world.booking.available_slots(world.kojo.id, world.haircut.id,
                                         at(0, day=13).date()) == []   # Sunday


def test_walk_in_gets_earliest_free_time_and_wait_estimate(world):
    world.clock.current = at(10)
    book(world, at(10), world.kojo)
    book(world, at(10), world.yaw)
    appointment, wait = world.booking.register_walk_in("Kwame", "+233559999999",
                                                       world.haircut.id)
    assert appointment.start_time == at(10, 30) and wait == 30 and appointment.is_walk_in
    assert world.customers.get_by_phone("+233559999999").name == "Kwame"


def test_walk_in_after_closing_is_rejected(world):
    world.clock.current = at(18, 50)
    with pytest.raises(BookingRuleViolation):
        world.booking.register_walk_in("Late", None, world.haircut.id, world.kojo.id)


def test_reschedule_checks_conflicts_and_state(world):
    first = book(world, at(10), world.kojo)
    book(world, at(11), world.kojo)
    with pytest.raises(SlotConflict):
        world.booking.reschedule(first.id, at(11), Role.CUSTOMER)
    moved = world.booking.reschedule(first.id, at(12), Role.CUSTOMER)
    assert moved.start_time == at(12) and moved.end_time == at(12, 30)
    world.appointment_service.start(first.id)
    with pytest.raises(InvalidTransition):
        world.booking.reschedule(first.id, at(13), Role.OWNER)


def test_customer_cannot_reschedule_within_one_hour(world):
    first = book(world, at(10), world.kojo)
    world.clock.current = at(9, 30)
    with pytest.raises(BookingRuleViolation, match="one hour"):
        world.booking.reschedule(first.id, at(15), Role.CUSTOMER)
    assert world.booking.reschedule(first.id, at(15), Role.OWNER).start_time == at(15)


def test_sms_failure_does_not_cancel_the_booking():
    world = build_world(sms_fails=True)
    appointment = book(world, at(14), world.kojo)
    assert world.appointments.get(appointment.id).status == "Booked"
    assert len(world.notification_observer.failed) == 1   # kept for retry (UC-03 alt B)
