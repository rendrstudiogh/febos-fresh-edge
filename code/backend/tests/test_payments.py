"""Strategy pattern for payments (FR-12) and the audit log (FR-21)."""
from datetime import timedelta
from decimal import Decimal

import pytest

from domain.appointment import Appointment
from domain.entities import Payment, PaymentMethod
from domain.errors import (DuplicateRecord, NotFound, PaymentValidationError)
from domain.payments import CashStrategy, MomoStrategy, strategy_for
from tests.conftest import at


def test_cash_strategy_accepts_payment_without_reference():
    assert CashStrategy().validate(Decimal("30"), None) is None


def test_cash_strategy_ignores_any_reference():
    assert CashStrategy().validate(Decimal("30"), "ABC123") is None


@pytest.mark.parametrize("strategy", [CashStrategy(), MomoStrategy()])
@pytest.mark.parametrize("amount", [Decimal("0"), Decimal("-5"), None])
def test_both_strategies_reject_non_positive_amounts(strategy, amount):
    with pytest.raises(PaymentValidationError):
        strategy.validate(amount, "MP123456")


def test_momo_strategy_requires_a_reference():
    with pytest.raises(PaymentValidationError, match="reference"):
        MomoStrategy().validate(Decimal("30"), None)
    with pytest.raises(PaymentValidationError):
        MomoStrategy().validate(Decimal("30"), "   ")


def test_momo_strategy_rejects_malformed_reference():
    with pytest.raises(PaymentValidationError):
        MomoStrategy().validate(Decimal("30"), "12-34")


def test_momo_strategy_normalises_reference():
    assert MomoStrategy().validate(Decimal("30"), " mp2612140001 ") == "MP2612140001"


def test_strategy_lookup():
    assert isinstance(strategy_for("cash"), CashStrategy)
    assert isinstance(strategy_for(PaymentMethod.MOMO), MomoStrategy)
    with pytest.raises(PaymentValidationError, match="required"):
        strategy_for(None)
    with pytest.raises(PaymentValidationError, match="Unsupported"):
        strategy_for("card")


def test_payment_must_belong_to_exactly_one_thing():
    with pytest.raises(PaymentValidationError):
        Payment(amount=Decimal("1"), method=PaymentMethod.CASH, paid_at=at(9))
    with pytest.raises(PaymentValidationError):
        Payment(amount=Decimal("1"), method=PaymentMethod.CASH, paid_at=at(9),
                appointment_id=1, product_sale_id=1)


def _completed(world):
    a = world.appointments.save(Appointment(world.ama.id, world.kojo.id, world.haircut.id,
                                            at(9), at(9, 30), Decimal("30"), status="Completed"))
    return a


def test_payment_service_rejects_reused_momo_reference(world):
    first = _completed(world)
    world.payment_service.record(first, "momo", Decimal("30"), "MP0000001")
    second = world.appointments.save(Appointment(world.ama.id, world.yaw.id, world.haircut.id,
                                                 at(10), at(10, 30), Decimal("30"),
                                                 status="Completed"))
    with pytest.raises(PaymentValidationError, match="already been used"):
        world.payment_service.record(second, "momo", Decimal("30"), "mp0000001")


def test_payment_service_rejects_wrong_amount_and_double_payment(world):
    appointment = _completed(world)
    with pytest.raises(PaymentValidationError, match="amount due"):
        world.payment_service.record(appointment, "cash", Decimal("25"), None)
    world.payment_service.record(appointment, "cash", Decimal("30"), None)
    with pytest.raises(DuplicateRecord):
        world.payment_service.record(appointment, "cash", Decimal("30"), None)


def test_record_for_completed_only_accepts_completed_visits(world):
    booked = world.appointments.save(Appointment(world.ama.id, world.kojo.id, world.haircut.id,
                                                 at(11), at(11, 30), Decimal("30")))
    with pytest.raises(PaymentValidationError):
        world.payment_service.record_for_completed(booked.id, "cash", None, None)
    with pytest.raises(NotFound):
        world.payment_service.record_for_completed(999, "cash", None, None)
    done = _completed(world)
    payment = world.payment_service.record_for_completed(done.id, "cash", None, None)
    assert payment.amount == Decimal("30.00")


def test_editing_a_payment_writes_an_audit_entry(world):
    payment = world.payment_service.record(_completed(world), "cash", Decimal("30"), None)
    world.payment_service.update(payment.id, actor_account_id=7, method="momo",
                                 reference="MP7777777")
    [entry] = world.audit.list()
    assert entry.action == "update" and entry.actor_account_id == 7
    assert entry.before["method"] == "cash" and entry.after["method"] == "momo"
    assert entry.day_was_closed is False


def test_editing_cannot_bypass_strategy_rules(world):
    payment = world.payment_service.record(_completed(world), "cash", Decimal("30"), None)
    with pytest.raises(PaymentValidationError):
        world.payment_service.update(payment.id, 7, method="momo")  # no reference
    assert world.audit.list() == []


def test_deleting_a_payment_writes_an_audit_entry_and_flags_closed_day(world):
    payment = world.payment_service.record(_completed(world), "cash", Decimal("30"), None)
    world.reconciliation.close_day(world.clock.now().date(), Decimal("30"), Decimal("0"))
    world.payment_service.delete(payment.id, actor_account_id=1)
    [entry] = world.audit.list()
    assert entry.action == "delete" and entry.after is None
    assert entry.day_was_closed is True
    assert world.payments.get(payment.id) is None
    with pytest.raises(NotFound):
        world.payment_service.delete(payment.id, actor_account_id=1)
