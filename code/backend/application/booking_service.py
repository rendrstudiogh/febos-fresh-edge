"""BookingService: creates and reschedules appointments (UC-03, UC-04, UC-05)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional

from application.config import BusinessRules
from domain.appointment import Appointment
from domain.entities import Customer, Role
from domain.errors import BookingRuleViolation, NotFound, SlotConflict
from domain.events import AppointmentBooked, EventBus
from domain.ports import Clock
from domain.repositories import (AppointmentRepository, BarberRepository,
                                 CustomerRepository, ServiceRepository)


@dataclass
class BookingRequest:
    customer_id: int
    service_id: int
    start_time: datetime
    barber_id: Optional[int] = None  # None means "any barber"


class BookingService:
    def __init__(self, appointments: AppointmentRepository, barbers: BarberRepository,
                 services: ServiceRepository, customers: CustomerRepository,
                 events: EventBus, clock: Clock, rules: BusinessRules = BusinessRules()):
        self.appointments = appointments
        self.barbers = barbers
        self.services = services
        self.customers = customers
        self.events = events
        self.clock = clock
        self.rules = rules

    # ----- UC-03 Book appointment (SD-1) -------------------------------------
    def create_booking(self, request: BookingRequest, walk_in: bool = False) -> Appointment:
        if self.customers.get(request.customer_id) is None:
            raise NotFound("Customer not found.")
        service = self._active_service(request.service_id)
        start = request.start_time.replace(second=0, microsecond=0)
        end = start + timedelta(minutes=service.duration_minutes)
        self._check_opening_hours(start, end)

        barber_id = self._choose_barber(request.barber_id, start, end)
        appointment = Appointment(
            customer_id=request.customer_id, barber_id=barber_id,
            service_id=service.id, start_time=start, end_time=end,
            price=service.price, is_walk_in=walk_in, created_at=self.clock.now(),
        )
        appointment = self.appointments.save(appointment)
        self.events.publish(AppointmentBooked(
            occurred_at=self.clock.now(), appointment_id=appointment.id,
            customer_id=appointment.customer_id, barber_id=appointment.barber_id,
            service_id=appointment.service_id, start_time=appointment.start_time,
        ))
        return appointment

    def _choose_barber(self, barber_id: Optional[int], start, end) -> int:
        if barber_id is not None:
            barber = self.barbers.get(barber_id)
            if barber is None or not barber.active:
                raise NotFound("Barber not found or inactive.")
            if self.appointments.find_conflicts(barber_id, start, end):  # FR-04
                raise SlotConflict(
                    f"{barber.name} is already booked between "
                    f"{start:%H:%M} and {end:%H:%M}. Choose another slot."
                )
            return barber_id
        for barber in self._active_barbers():  # "any barber"
            if not self.appointments.find_conflicts(barber.id, start, end):
                return barber.id
        raise SlotConflict(f"No barber is free at {start:%H:%M}. Choose another slot.")

    # ----- Check availability (included by UC-03 and UC-05) ------------------
    def available_slots(self, barber_id: int, service_id: int, day: date) -> List[datetime]:
        service = self._active_service(service_id)
        if day.weekday() not in self.rules.open_weekdays:
            return []
        slots = []
        t = datetime(day.year, day.month, day.day, self.rules.opening_hour)
        close = datetime(day.year, day.month, day.day, self.rules.closing_hour)
        now = self.clock.now()
        while t + timedelta(minutes=service.duration_minutes) <= close:
            end = t + timedelta(minutes=service.duration_minutes)
            if t >= now and not self.appointments.find_conflicts(barber_id, t, end):
                slots.append(t)
            t += timedelta(minutes=self.rules.slot_minutes)
        return slots

    # ----- UC-05 Register walk-in (FR-06) ------------------------------------
    def register_walk_in(self, name: str, phone: Optional[str], service_id: int,
                         barber_id: Optional[int] = None):
        """Add a walk-in to the queue at the earliest free time and estimate the wait."""
        customer = self.customers.get_by_phone(phone) if phone else None
        if customer is None:
            customer = self.customers.save(Customer(name=name, phone=phone,
                                                    created_at=self.clock.now()))
        service = self._active_service(service_id)
        now = self.clock.now().replace(second=0, microsecond=0)
        candidates = [barber_id] if barber_id else [b.id for b in self._active_barbers()]
        best = None
        for bid in candidates:
            start = self._earliest_free(bid, now, service.duration_minutes)
            if start and (best is None or start < best[1]):
                best = (bid, start)
        if best is None:
            raise BookingRuleViolation("No barber can fit this walk-in before closing time.")
        appointment = self.create_booking(
            BookingRequest(customer.id, service_id, best[1], best[0]), walk_in=True)
        wait = int((appointment.start_time - now).total_seconds() // 60)
        return appointment, max(wait, 0)

    def _earliest_free(self, barber_id: int, start: datetime, minutes: int) -> Optional[datetime]:
        close = start.replace(hour=self.rules.closing_hour, minute=0)
        t = start
        while t + timedelta(minutes=minutes) <= close:
            end = t + timedelta(minutes=minutes)
            clashes = self.appointments.find_conflicts(barber_id, t, end)
            if not clashes:
                return t
            t = max(a.end_time for a in clashes)
        return None

    # ----- UC-04 Reschedule (FR-05) ------------------------------------------
    def reschedule(self, appointment_id: int, new_start: datetime,
                   actor_role: Role, barber_id: Optional[int] = None) -> Appointment:
        appointment = self._get(appointment_id)
        if actor_role == Role.CUSTOMER:
            self._check_notice(appointment)
        service = self._active_service(appointment.service_id)
        start = new_start.replace(second=0, microsecond=0)
        end = start + timedelta(minutes=service.duration_minutes)
        self._check_opening_hours(start, end)
        target_barber = barber_id or appointment.barber_id
        if self.appointments.find_conflicts(target_barber, start, end, exclude_id=appointment.id):
            raise SlotConflict(f"That barber is already booked at {start:%H:%M}.")
        appointment.reschedule(start, end)  # State pattern: only Booked may move
        appointment.barber_id = target_barber
        return self.appointments.save(appointment)

    # ----- helpers -----------------------------------------------------------
    def _check_notice(self, appointment: Appointment) -> None:
        limit = appointment.start_time - timedelta(minutes=self.rules.cancellation_notice_minutes)
        if self.clock.now() > limit:
            raise BookingRuleViolation(
                "Appointments can only be changed at least one hour before they start.")

    def _check_opening_hours(self, start: datetime, end: datetime) -> None:
        if start < self.clock.now():
            raise BookingRuleViolation("Cannot book a time in the past.")
        opens = start.replace(hour=self.rules.opening_hour, minute=0)
        closes = start.replace(hour=self.rules.closing_hour, minute=0)
        if start.weekday() not in self.rules.open_weekdays or start < opens or end > closes:
            raise BookingRuleViolation(
                f"The salon is open {self.rules.opening_hour:02d}:00 to "
                f"{self.rules.closing_hour:02d}:00, Monday to Saturday.")

    def _active_service(self, service_id: int):
        service = self.services.get(service_id)
        if service is None or not service.active:
            raise NotFound("Service not found or inactive.")
        return service

    def _active_barbers(self):
        return [b for b in self.barbers.list() if b.active]

    def _get(self, appointment_id: int) -> Appointment:
        appointment = self.appointments.get(appointment_id)
        if appointment is None:
            raise NotFound("Appointment not found.")
        return appointment
