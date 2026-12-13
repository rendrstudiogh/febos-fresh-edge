"""Concrete notifiers and their factories (Factory Method pattern).

Version 1 ships a console stub: ConsoleSmsNotifier logs the message
instead of calling a real SMS provider, so the system can be demonstrated
without an SMS account or cost. A real provider (for example Arkesel or
Hubtel) would be one new Notifier class and one new factory subclass.
"""
from __future__ import annotations

import logging
from typing import List, Tuple

from domain.ports import Notifier, NotifierFactory

log = logging.getLogger("febos.sms")


class ConsoleSmsNotifier(Notifier):
    """Stub SMS notifier: logs instead of sending. Keeps an outbox for tests."""

    outbox: List[Tuple[str, str]] = []

    def send(self, to_phone: str, message: str) -> None:
        ConsoleSmsNotifier.outbox.append((to_phone, message))
        log.info("[SMS stub] to %s: %s", to_phone, message)
        print(f"[SMS stub] to {to_phone}: {message}")


class ConsoleSmsNotifierFactory(NotifierFactory):
    def create_notifier(self) -> Notifier:
        return ConsoleSmsNotifier()


_FACTORIES = {"console_sms": ConsoleSmsNotifierFactory}


def notifier_factory_for(channel: str) -> NotifierFactory:
    """Choose the concrete creator from configuration (FEBOS_NOTIFIER)."""
    try:
        return _FACTORIES[channel]()
    except KeyError:
        raise ValueError(f"Unknown notification channel: {channel}") from None
