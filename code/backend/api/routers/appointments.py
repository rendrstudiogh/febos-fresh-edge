"""Appointments: booking, lifecycle actions and CRUD (UC-03 to UC-06)."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from api.dependencies import ANY_USER, OWNER, STAFF, Container, get_container
from api.schemas import (AppointmentIn, AppointmentOut, AppointmentPatch, AppointmentPut,
                         CompleteIn, PaymentOut, ReceiptOut, WalkInIn, WalkInOut)
from application.appointment_service import PaymentDetails
from application.booking_service import BookingRequest
from domain.entities import Role, UserAccount

router = APIRouter(prefix="/appointments", tags=["appointments (UC-03 to UC-07)"])


def _check_access(appointment, account: UserAccount) -> None:
    """FR-20: customers see their own bookings, barbers their own schedule (FR-10)."""
    if account.role == Role.CUSTOMER and appointment.customer_id != account.customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not your appointment")
    if account.role == Role.BARBER and appointment.barber_id != account.barber_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not on your schedule")


def _load(appointment_id: int, account: UserAccount, c: Container):
    appointment = c.appointments.get(appointment_id)
    _check_access(appointment, account)
    return appointment


@router.post("", response_model=AppointmentOut, status_code=status.HTTP_201_CREATED)
def book(body: AppointmentIn, account: UserAccount = Depends(ANY_USER),
         c: Container = Depends(get_container)):
    """UC-03 / SD-1: book a slot. 409 if the barber is already booked (FR-04)."""
    if account.role == Role.CUSTOMER:
        customer_id = account.customer_id
    elif body.customer_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "customer_id is required for staff bookings")
    else:
        customer_id = body.customer_id
    return c.booking.create_booking(
        BookingRequest(customer_id, body.service_id, body.start_time, body.barber_id))


@router.post("/walk-in", response_model=WalkInOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(STAFF)])
def walk_in(body: WalkInIn, c: Container = Depends(get_container)):
    """UC-05 / FR-06: queue a walk-in at the earliest free time with an estimated wait."""
    appointment, wait = c.booking.register_walk_in(body.name, body.phone, body.service_id,
                                                   body.barber_id)
    return WalkInOut(appointment=AppointmentOut.model_validate(appointment),
                     estimated_wait_minutes=wait)


@router.get("", response_model=List[AppointmentOut])
def list_appointments(day: Optional[date] = None, barber_id: Optional[int] = None,
                      account: UserAccount = Depends(ANY_USER),
                      c: Container = Depends(get_container)):
    """Owner: all; barber: own schedule (FR-10); customer: own bookings."""
    customer_id = None
    if account.role == Role.CUSTOMER:
        customer_id, barber_id = account.customer_id, None
    elif account.role == Role.BARBER:
        barber_id = account.barber_id
    return c.appointments.appointments.list_for(barber_id=barber_id, customer_id=customer_id,
                                                day=day)


@router.get("/{appointment_id}", response_model=AppointmentOut)
def get_appointment(appointment_id: int, account: UserAccount = Depends(ANY_USER),
                    c: Container = Depends(get_container)):
    return _load(appointment_id, account, c)


@router.put("/{appointment_id}", response_model=AppointmentOut)
def reschedule(appointment_id: int, body: AppointmentPut,
               account: UserAccount = Depends(ANY_USER), c: Container = Depends(get_container)):
    """UC-04 / FR-05: move a Booked appointment (customers need one hour notice)."""
    _load(appointment_id, account, c)
    return c.booking.reschedule(appointment_id, body.start_time, account.role, body.barber_id)


@router.patch("/{appointment_id}", response_model=AppointmentOut)
def partial_reschedule(appointment_id: int, body: AppointmentPatch,
                       account: UserAccount = Depends(ANY_USER),
                       c: Container = Depends(get_container)):
    current = _load(appointment_id, account, c)
    return c.booking.reschedule(appointment_id, body.start_time or current.start_time,
                                account.role, body.barber_id)


@router.delete("/{appointment_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(OWNER)])
def delete_appointment(appointment_id: int, c: Container = Depends(get_container)):
    c.appointments.delete(appointment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{appointment_id}/start", response_model=AppointmentOut)
def start(appointment_id: int, account: UserAccount = Depends(STAFF),
          c: Container = Depends(get_container)):
    """UC-06: Booked -> InService. Any other state returns 422."""
    _load(appointment_id, account, c)
    return c.appointments.start(appointment_id)


@router.post("/{appointment_id}/complete", response_model=ReceiptOut)
def complete(appointment_id: int, body: CompleteIn, account: UserAccount = Depends(STAFF),
             c: Container = Depends(get_container)):
    """UC-06 + UC-07 / SD-2: InService -> Completed with payment (FR-12)."""
    _load(appointment_id, account, c)
    receipt = c.appointments.complete(
        appointment_id, PaymentDetails(body.method, body.amount, body.reference))
    customer = c.customers.get(receipt.appointment.customer_id)
    return ReceiptOut(appointment=AppointmentOut.model_validate(receipt.appointment),
                      payment=PaymentOut.model_validate(receipt.payment),
                      loyalty_points=customer.loyalty_points)


@router.post("/{appointment_id}/cancel", response_model=AppointmentOut)
def cancel(appointment_id: int, account: UserAccount = Depends(ANY_USER),
           c: Container = Depends(get_container)):
    """UC-04: Booked -> Cancelled (customers need one hour notice, FR-05)."""
    _load(appointment_id, account, c)
    return c.appointments.cancel(appointment_id, account.role)


@router.post("/{appointment_id}/no-show", response_model=AppointmentOut)
def no_show(appointment_id: int, account: UserAccount = Depends(STAFF),
            c: Container = Depends(get_container)):
    """UC-06 alternative flow: Booked -> NoShow, 15 minutes after the start time."""
    _load(appointment_id, account, c)
    return c.appointments.mark_no_show(appointment_id)
