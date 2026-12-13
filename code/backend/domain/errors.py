"""Domain errors. The API layer maps each one to an HTTP status code.

The domain never imports FastAPI, so it raises these plain exceptions and
lets the outer layer decide how to present them.
"""


class DomainError(Exception):
    """Base class for every business-rule violation."""

    code = "domain_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    code = "not_found"


class SlotConflict(DomainError):
    """FR-04: the barber already has a booking that overlaps this time."""

    code = "slot_conflict"


class InvalidTransition(DomainError):
    """State pattern: the action is not allowed from the current state."""

    code = "invalid_transition"


class PaymentValidationError(DomainError):
    """FR-12: missing or invalid payment method, amount or reference."""

    code = "payment_invalid"


class InsufficientStock(DomainError):
    """FR-13: the sale would make stock negative."""

    code = "insufficient_stock"


class NoteRequired(DomainError):
    """FR-15: a non-zero variance needs an explanatory note."""

    code = "note_required"


class DayAlreadyClosed(DomainError):
    """FR-15: a day can only be closed once."""

    code = "day_already_closed"


class BookingRuleViolation(DomainError):
    """Opening hours, past start times and the one-hour cancellation rule."""

    code = "booking_rule"


class DuplicateRecord(DomainError):
    code = "duplicate"


class InvalidReferralCode(DomainError):
    code = "invalid_referral_code"


class AuthenticationFailed(DomainError):
    code = "authentication_failed"
