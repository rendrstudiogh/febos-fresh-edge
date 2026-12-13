"""Close day (UC-10, SD-3, FR-15) and commission report (FR-16)."""
from datetime import date
from typing import List

from fastapi import APIRouter, Depends, status

from api.dependencies import OWNER, Container, get_container
from api.schemas import ClosureIn, ClosureOut, CommissionRow, ExpectedTotalsOut

router = APIRouter(tags=["close day and reports (UC-10, UC-11)"], dependencies=[Depends(OWNER)])


@router.get("/closures/expected", response_model=ExpectedTotalsOut)
def expected(day: date, c: Container = Depends(get_container)):
    """Calculate expected totals: what the system recorded for the day."""
    totals = c.reconciliation.expected_totals(day)
    return ExpectedTotalsOut(date=day, **totals)


@router.post("/closures", response_model=ClosureOut, status_code=status.HTTP_201_CREATED)
def close_day(body: ClosureIn, c: Container = Depends(get_container)):
    """SD-3: compares counted with expected. Non-zero variance needs a note (422);
    a second closure for the same day returns 409."""
    return c.reconciliation.close_day(body.date, body.counted_cash, body.counted_momo, body.note)


@router.get("/closures/{day}", response_model=ClosureOut)
def get_closure(day: date, c: Container = Depends(get_container)):
    return c.reconciliation.get(day)


@router.get("/reports/commission", response_model=List[CommissionRow])
def commission(start: date, end: date, c: Container = Depends(get_container)):
    """FR-16: customers served, revenue and commission per barber."""
    return c.reports.commission_report(start, end)
