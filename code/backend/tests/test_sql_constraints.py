"""Database-level guard for FR-04: the second of two simultaneous bookings is refused
even when both passed BookingService's overlap check (the check-then-insert race)."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from domain.appointment import Appointment
from domain.entities import Barber, Customer, Service
from domain.errors import SlotConflict
from infrastructure import repositories as repos
from infrastructure.database import create_schema, make_engine, make_session_factory

TEN = datetime(2026, 12, 14, 10, 0)


@pytest.fixture
def session():
    engine = make_engine("sqlite://")
    create_schema(engine)
    s = make_session_factory(engine)()
    yield s
    s.close()
    engine.dispose()


def _appointment(session, status="Booked"):
    customer = repos.SqlCustomerRepository(session).save(Customer(name="Ama", phone="+233550000009"))
    barber = repos.SqlBarberRepository(session).save(Barber(name="Kojo", phone="+233240000009"))
    service = repos.SqlServiceRepository(session).save(
        Service(name="Haircut", price=Decimal("30"), duration_minutes=30))
    return dict(customer_id=customer.id, barber_id=barber.id, service_id=service.id,
                start_time=TEN, end_time=TEN + timedelta(minutes=30), price=Decimal("30"))


def test_second_active_booking_for_the_same_barber_and_start_is_refused(session):
    ids = _appointment(session)
    appointments = repos.SqlAppointmentRepository(session)
    appointments.save(Appointment(**ids))                 # both requests passed the check...
    with pytest.raises(SlotConflict):
        appointments.save(Appointment(**ids))             # ...but the database refuses the second


def test_a_cancelled_slot_can_be_booked_again(session):
    ids = _appointment(session)
    appointments = repos.SqlAppointmentRepository(session)
    appointments.save(Appointment(**ids, status="Cancelled"))
    assert appointments.save(Appointment(**ids)).id is not None
