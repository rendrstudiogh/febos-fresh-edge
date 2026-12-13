"""FastAPI application: routers plus mapping of domain errors to HTTP codes."""
from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from api.dependencies import AppState, get_state, init_state
from api.routers import appointments, auth, catalog, closures, customers, payments
from domain import errors

STATUS = {
    errors.NotFound: 404,
    errors.SlotConflict: 409,
    errors.DayAlreadyClosed: 409,
    errors.DuplicateRecord: 409,
    errors.InvalidTransition: 422,
    errors.PaymentValidationError: 422,
    errors.InsufficientStock: 422,
    errors.NoteRequired: 422,
    errors.BookingRuleViolation: 422,
    errors.InvalidReferralCode: 422,
    errors.AuthenticationFailed: 401,
}


def create_app(state: Optional[AppState] = None) -> FastAPI:
    if state is not None:
        init_state(state)
    app = FastAPI(
        title="Fresh Edge Booking and Operations System (FEBOS)",
        version="1.0.0",
        description="GHSCC.211 Coursework I prototype. Log in with the Authorize button "
                    "(username = phone number). Seeded accounts are listed in the README.",
    )

    @app.exception_handler(errors.DomainError)
    async def domain_error(_: Request, exc: errors.DomainError):
        return JSONResponse(status_code=STATUS.get(type(exc), 400),
                            content={"error": exc.code, "detail": exc.message})

    @app.exception_handler(IntegrityError)
    async def integrity_error(_: Request, exc: IntegrityError):
        return JSONResponse(status_code=409, content={
            "error": "in_use", "detail": "This record is referenced by other records or "
                                         "duplicates an existing one. Deactivate it instead."})

    @app.get("/health", tags=["system"])
    def health():
        return {"status": "ok"}

    @app.get("/salon", tags=["services (UC-01, UC-09)"])
    def salon_info():
        """FR-02: opening hours, shown to anyone without logging in."""
        rules = get_state().rules
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        return {"name": "Fresh Edge Barbers",
                "opening_hours": f"{rules.opening_hour:02d}:00 to {rules.closing_hour:02d}:00",
                "open_days": [days[d] for d in rules.open_weekdays]}

    for module in (auth, customers, appointments, payments, closures):
        app.include_router(module.router)
    app.include_router(catalog.barbers)
    app.include_router(catalog.services)
    app.include_router(catalog.products)
    return app


app = create_app()
