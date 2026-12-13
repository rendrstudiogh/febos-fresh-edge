"""Interfaces for things outside the domain: time and messaging."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime


class Clock(ABC):
    @abstractmethod
    def now(self) -> datetime:
        ...


class NotificationError(Exception):
    """Raised by a notifier when a message cannot be delivered."""


class Notifier(ABC):
    """Product of the Factory Method: anything that can send a message."""

    @abstractmethod
    def send(self, to_phone: str, message: str) -> None:
        ...


class NotifierFactory(ABC):
    """Factory Method creator.

    Subclasses decide which Notifier to create. `notify` is the operation
    the rest of the system calls; it never names a concrete notifier, so a
    new channel (for example WhatsApp) is a new subclass and one line of
    configuration.
    """

    @abstractmethod
    def create_notifier(self) -> Notifier:
        ...

    def notify(self, to_phone: str, message: str) -> None:
        self.create_notifier().send(to_phone, message)
