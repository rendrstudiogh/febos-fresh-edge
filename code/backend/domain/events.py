"""Domain events and the event bus interface (Observer pattern)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Type


@dataclass(frozen=True)
class DomainEvent:
    occurred_at: datetime


@dataclass(frozen=True)
class AppointmentBooked(DomainEvent):
    appointment_id: int
    customer_id: int
    barber_id: int
    service_id: int
    start_time: datetime


@dataclass(frozen=True)
class ServiceCompleted(DomainEvent):
    appointment_id: int
    customer_id: int
    barber_id: int
    amount_paid: object


Handler = Callable[[DomainEvent], None]


class EventBus(ABC):
    """Publishers depend on this interface, never on the observers."""

    @abstractmethod
    def subscribe(self, event_type: Type[DomainEvent], handler: Handler) -> None:
        ...

    @abstractmethod
    def publish(self, event: DomainEvent) -> None:
        ...
