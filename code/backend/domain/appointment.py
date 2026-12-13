"""Appointment entity and its lifecycle (State pattern).

Allowed transitions (report Section 13.1, UC-06):

    Booked    --start-->     InService
    Booked    --cancel-->    Cancelled
    Booked    --no_show-->   NoShow
    Booked    --reschedule-> Booked
    InService --complete-->  Completed

Every other action raises InvalidTransition. Each state class only
overrides the actions it allows, so there is no if/else chain on status.
"""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

from domain.entities import ZERO, money
from domain.errors import InvalidTransition


class AppointmentState(ABC):
    """Base state: every action is illegal unless a subclass allows it."""

    name: str = ""

    def _deny(self, action: str):
        raise InvalidTransition(f"Cannot {action} an appointment that is {self.name}.")

    def start(self, appointment: "Appointment") -> None:
        self._deny("start")

    def complete(self, appointment: "Appointment") -> None:
        self._deny("complete")

    def cancel(self, appointment: "Appointment") -> None:
        self._deny("cancel")

    def mark_no_show(self, appointment: "Appointment") -> None:
        self._deny("mark as no-show")

    def reschedule(self, appointment: "Appointment", start: datetime, end: datetime) -> None:
        self._deny("reschedule")

    @property
    def is_active(self) -> bool:
        """Active appointments occupy the barber's chair (used by FR-04)."""
        return False


class BookedState(AppointmentState):
    name = "Booked"

    def start(self, appointment):
        appointment._set_state(InServiceState)

    def cancel(self, appointment):
        appointment._set_state(CancelledState)

    def mark_no_show(self, appointment):
        appointment._set_state(NoShowState)

    def reschedule(self, appointment, start, end):
        appointment.start_time, appointment.end_time = start, end

    @property
    def is_active(self):
        return True


class InServiceState(AppointmentState):
    name = "InService"

    def complete(self, appointment):
        appointment._set_state(CompletedState)

    @property
    def is_active(self):
        return True


class CompletedState(AppointmentState):
    name = "Completed"


class CancelledState(AppointmentState):
    name = "Cancelled"


class NoShowState(AppointmentState):
    name = "NoShow"


STATES = {cls.name: cls() for cls in
          (BookedState, InServiceState, CompletedState, CancelledState, NoShowState)}
ACTIVE_STATUSES = tuple(name for name, state in STATES.items() if state.is_active)


@dataclass
class Appointment:
    """Context object of the State pattern. `status` is what gets stored."""

    customer_id: int
    barber_id: int
    service_id: int
    start_time: datetime
    end_time: datetime
    price: Decimal
    status: str = BookedState.name
    discount: Decimal = ZERO
    is_walk_in: bool = False
    created_at: Optional[datetime] = None
    id: Optional[int] = None

    def __post_init__(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if self.status not in STATES:
            raise ValueError(f"unknown status {self.status}")

    @property
    def state(self) -> AppointmentState:
        return STATES[self.status]

    def _set_state(self, state_cls) -> None:
        self.status = state_cls.name

    # Each public action delegates to the current state object.
    def start(self) -> None:
        self.state.start(self)

    def complete(self) -> None:
        self.state.complete(self)

    def cancel(self) -> None:
        self.state.cancel(self)

    def mark_no_show(self) -> None:
        self.state.mark_no_show(self)

    def reschedule(self, start: datetime, end: datetime) -> None:
        self.state.reschedule(self, start, end)

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.start_time < end and start < self.end_time

    @property
    def amount_due(self) -> Decimal:
        return money(max(self.price - self.discount, ZERO))
