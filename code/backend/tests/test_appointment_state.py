"""State pattern: every legal and illegal appointment transition."""
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from domain.appointment import STATES, Appointment
from domain.errors import InvalidTransition

START = datetime(2026, 12, 14, 10, 0)

# (current state, action) -> resulting state; anything missing must be rejected.
LEGAL = {
    ("Booked", "start"): "InService",
    ("Booked", "cancel"): "Cancelled",
    ("Booked", "mark_no_show"): "NoShow",
    ("Booked", "reschedule"): "Booked",
    ("InService", "complete"): "Completed",
}
ACTIONS = ["start", "complete", "cancel", "mark_no_show", "reschedule"]
ALL_CASES = [(s, a) for s in STATES for a in ACTIONS]


def make(status: str) -> Appointment:
    return Appointment(customer_id=1, barber_id=1, service_id=1, start_time=START,
                       end_time=START + timedelta(minutes=30), price=Decimal("30"),
                       status=status)


def run(appointment: Appointment, action: str) -> None:
    if action == "reschedule":
        appointment.reschedule(START + timedelta(hours=2), START + timedelta(hours=2, minutes=30))
    else:
        getattr(appointment, action)()


def test_all_25_combinations_are_covered():
    assert len(ALL_CASES) == 25 and len(LEGAL) == 5


@pytest.mark.parametrize("status,action", [c for c in ALL_CASES if c in LEGAL])
def test_legal_transitions(status, action):
    appointment = make(status)
    run(appointment, action)
    assert appointment.status == LEGAL[(status, action)]


@pytest.mark.parametrize("status,action", [c for c in ALL_CASES if c not in LEGAL])
def test_illegal_transitions_raise_and_leave_state_unchanged(status, action):
    appointment = make(status)
    with pytest.raises(InvalidTransition):
        run(appointment, action)
    assert appointment.status == status
    assert appointment.start_time == START


def test_full_happy_path():
    appointment = make("Booked")
    appointment.start()
    appointment.complete()
    assert appointment.status == "Completed"


def test_reschedule_moves_the_times():
    appointment = make("Booked")
    run(appointment, "reschedule")
    assert appointment.start_time == START + timedelta(hours=2)


def test_overlap_rule_matches_fr04_acceptance_criterion():
    existing = make("Booked")  # 10:00 to 10:30
    assert existing.overlaps(START + timedelta(minutes=15), START + timedelta(minutes=45))
    assert not existing.overlaps(START + timedelta(minutes=30), START + timedelta(minutes=60))


def test_amount_due_subtracts_discount_and_never_goes_negative():
    appointment = make("Booked")
    appointment.discount = Decimal("3")
    assert appointment.amount_due == Decimal("27.00")
    appointment.discount = Decimal("50")
    assert appointment.amount_due == Decimal("0.00")


def test_invalid_construction_is_rejected():
    with pytest.raises(ValueError):
        Appointment(1, 1, 1, START, START, Decimal("30"))
    with pytest.raises(ValueError):
        Appointment(1, 1, 1, START, START + timedelta(minutes=30), Decimal("30"), status="Paid")
