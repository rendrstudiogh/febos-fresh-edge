"""Payment handling (Strategy pattern, FR-12).

Each payment method validates a payment in its own way. Adding a method
(for example a direct MoMo API check in version 2, W13) means adding a new
strategy class and registering it, without editing the existing ones.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional

from domain.entities import PaymentMethod, money
from domain.errors import PaymentValidationError

MOMO_REFERENCE = re.compile(r"^[A-Za-z0-9]{6,30}$")


class PaymentStrategy(ABC):
    method: PaymentMethod

    def validate(self, amount: Decimal, reference: Optional[str]) -> Optional[str]:
        """Check the payment and return the normalised reference."""
        if amount is None or money(amount) <= 0:
            raise PaymentValidationError("Amount must be greater than zero.")
        return self._validate_reference(reference)

    @abstractmethod
    def _validate_reference(self, reference: Optional[str]) -> Optional[str]:
        ...


class CashStrategy(PaymentStrategy):
    method = PaymentMethod.CASH

    def _validate_reference(self, reference):
        return None  # cash carries no transaction reference


class MomoStrategy(PaymentStrategy):
    method = PaymentMethod.MOMO

    def _validate_reference(self, reference):
        ref = (reference or "").strip()
        if not ref:
            raise PaymentValidationError("A MoMo payment requires a transaction reference.")
        if not MOMO_REFERENCE.match(ref):
            raise PaymentValidationError(
                "MoMo reference must be 6 to 30 letters or digits."
            )
        return ref.upper()


_STRATEGIES = {s.method: s for s in (CashStrategy(), MomoStrategy())}


def strategy_for(method) -> PaymentStrategy:
    """Look up the strategy for a method; an unknown or missing method fails."""
    if method is None:
        raise PaymentValidationError("A payment method is required (cash or momo).")
    try:
        return _STRATEGIES[PaymentMethod(method)]
    except ValueError:
        raise PaymentValidationError(f"Unsupported payment method: {method}.") from None
