"""FR-15 close day, using the GHS 500 vs 480 example from report Section 8.3."""
from datetime import timedelta
from decimal import Decimal

import pytest

from domain.appointment import Appointment
from domain.entities import DailyClosure, Payment, PaymentMethod
from domain.errors import DayAlreadyClosed, NotFound, NoteRequired
from tests.conftest import at

TODAY = at(0).date()


def add_payment(world, amount, method, ref=None, when=None):
    appointment = world.appointments.save(Appointment(
        world.ama.id, world.kojo.id, world.haircut.id, at(9), at(9, 30), Decimal(amount),
        status="Completed"))
    world.payments.save(Payment(amount=Decimal(amount), method=method, reference=ref,
                                paid_at=when or at(9, 30), appointment_id=appointment.id))


@pytest.fixture
def day_with_500_cash_and_120_momo(world):
    for _ in range(10):
        add_payment(world, "50", PaymentMethod.CASH)
    add_payment(world, "60", PaymentMethod.MOMO, "MP0000001")
    add_payment(world, "60", PaymentMethod.MOMO, "MP0000002")
    add_payment(world, "999", PaymentMethod.CASH, when=at(9, day=15))   # other day: ignored
    return world


def test_expected_totals_by_method(day_with_500_cash_and_120_momo):
    totals = day_with_500_cash_and_120_momo.reconciliation.expected_totals(TODAY)
    assert totals == {"cash": Decimal("500.00"), "momo": Decimal("120.00")}


def test_500_recorded_vs_480_counted_is_20_short_and_needs_a_note(day_with_500_cash_and_120_momo):
    world = day_with_500_cash_and_120_momo
    with pytest.raises(NoteRequired):
        world.reconciliation.close_day(TODAY, Decimal("480"), Decimal("120"))
    assert world.closures.list() == []
    closure = world.reconciliation.close_day(TODAY, Decimal("480"), Decimal("120"),
                                             note="GHS 20 change given from till")
    assert closure.cash_variance == Decimal("-20.00")      # GHS 20 short
    assert closure.momo_variance == Decimal("0.00")
    assert not closure.balanced and closure.note.startswith("GHS 20")


def test_balanced_day_needs_no_note(day_with_500_cash_and_120_momo):
    closure = day_with_500_cash_and_120_momo.reconciliation.close_day(
        TODAY, Decimal("500"), Decimal("120"))
    assert closure.balanced and closure.note is None


def test_blank_note_does_not_count(day_with_500_cash_and_120_momo):
    with pytest.raises(NoteRequired):
        day_with_500_cash_and_120_momo.reconciliation.close_day(
            TODAY, Decimal("500"), Decimal("100"), note="   ")


def test_day_can_only_be_closed_once(day_with_500_cash_and_120_momo):
    world = day_with_500_cash_and_120_momo
    world.reconciliation.close_day(TODAY, Decimal("500"), Decimal("120"))
    with pytest.raises(DayAlreadyClosed):
        world.reconciliation.close_day(TODAY, Decimal("500"), Decimal("120"))
    assert world.reconciliation.get(TODAY).date == TODAY


def test_get_unclosed_day_is_not_found(world):
    with pytest.raises(NotFound):
        world.reconciliation.get(TODAY)


def test_surplus_is_a_positive_variance():
    closure = DailyClosure.reconcile(TODAY, 100, 110, 0, 0, "extra tip", closed_at=at(19))
    assert closure.cash_variance == Decimal("10.00")
