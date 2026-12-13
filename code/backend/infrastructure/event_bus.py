"""In-process, synchronous event bus (Observer pattern subject)."""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Type

from domain.events import DomainEvent, EventBus, Handler


class InProcessEventBus(EventBus):
    def __init__(self):
        self._handlers: Dict[Type[DomainEvent], List[Handler]] = defaultdict(list)
        self.published: List[DomainEvent] = []

    def subscribe(self, event_type, handler):
        self._handlers[event_type].append(handler)

    def publish(self, event):
        self.published.append(event)
        for handler in self._handlers[type(event)]:
            handler(event)
