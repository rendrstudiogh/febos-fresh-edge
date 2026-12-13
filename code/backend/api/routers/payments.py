"""Payments CRUD (UC-07, FR-12) with an audit trail for edits and deletions (FR-21)."""
from datetime import date, datetime, time, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Response, status

from api.dependencies import OWNER, STAFF, Container, get_container
from api.schemas import AuditOut, PaymentIn, PaymentOut, PaymentPatch, PaymentPut
from domain.entities import UserAccount

router = APIRouter(prefix="/payments", tags=["payments (UC-07)"])


@router.post("", response_model=PaymentOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(STAFF)])
def record_payment(body: PaymentIn, c: Container = Depends(get_container)):
    """Re-record a payment for a completed visit (for example after a correction).
    Normal payments are taken by POST /appointments/{id}/complete."""
    return c.payments.record_for_completed(body.appointment_id, body.method, body.amount,
                                           body.reference)


@router.get("", response_model=List[PaymentOut], dependencies=[Depends(STAFF)])
def list_payments(day: Optional[date] = None, c: Container = Depends(get_container)):
    payments = c.payments.payments.list()
    if day:
        payments = [p for p in payments if p.paid_at.date() == day]
    return payments


@router.get("/audit-log", response_model=List[AuditOut], dependencies=[Depends(OWNER)])
def audit_log(c: Container = Depends(get_container)):
    """FR-21: every edit or deletion of a payment."""
    return c.audit_repo.list()


@router.get("/{payment_id}", response_model=PaymentOut, dependencies=[Depends(STAFF)])
def get_payment(payment_id: int, c: Container = Depends(get_container)):
    return c.payments._get(payment_id)


@router.put("/{payment_id}", response_model=PaymentOut)
def replace_payment(payment_id: int, body: PaymentPut, account: UserAccount = Depends(OWNER),
                    c: Container = Depends(get_container)):
    return c.payments.update(payment_id, account.id, body.method, body.amount, body.reference)


@router.patch("/{payment_id}", response_model=PaymentOut)
def update_payment(payment_id: int, body: PaymentPatch, account: UserAccount = Depends(OWNER),
                   c: Container = Depends(get_container)):
    return c.payments.update(payment_id, account.id, body.method, body.amount, body.reference)


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_payment(payment_id: int, account: UserAccount = Depends(OWNER),
                   c: Container = Depends(get_container)):
    c.payments.delete(payment_id, account.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
