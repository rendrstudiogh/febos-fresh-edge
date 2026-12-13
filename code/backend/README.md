# FEBOS backend: Fresh Edge Booking and Operations System

GHSCC.211 Software Design, Coursework I, Step 12. A FastAPI application that
implements the central models of the report (Customer, Barber, Service,
Product, Appointment, Payment) with full CRUD and the business rules from
Sections 5, 6 and 8, laid out in the layers of Section 10.

## 1. Setup

Python 3.12 or later.

```bash
cd code/backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## 2. Run

```bash
python seed.py --reset           # creates febos.db with demo data
uvicorn api.main:app --reload    # http://127.0.0.1:8000
```

Swagger UI (interactive API docs): **http://127.0.0.1:8000/docs**
Click **Authorize** and log in with a phone number as the username.

| Role | Phone (username) | Password |
|---|---|---|
| Owner | +233200000000 | owner1234 |
| Barber (Kojo) | +233240000001 | barber123 |
| Customer (Ama) | +233550000001 | customer123 |

These are demo accounts created by `seed.py`. All seeded names, numbers and
prices are sample data marked (E) in the report, not client records.

Configuration (environment variables, all optional in development):

| Variable | Default | Purpose |
|---|---|---|
| `FEBOS_DATABASE_URL` | `sqlite:///./febos.db` | Use `postgresql+psycopg://...` in production (NFR-11), after `pip install "psycopg[binary]"`. The tests run on SQLite only. |
| `FEBOS_JWT_SECRET` | development secret (warns) | Must be set in production |
| `FEBOS_TOKEN_TTL_HOURS` | `8` | Token lifetime (NFR-06) |
| `FEBOS_NOTIFIER` | `console_sms` | Which notifier factory to use |

Opening hours are 09:00 to 19:00, Monday to Saturday (`application/config.py`).
Bookings outside those hours, or in the past, are rejected with 422, so when
demonstrating on a Sunday or in the evening, book a slot on the next open day.

## 3. Test

```bash
python -m pytest                                  # 135 tests
python -m pytest --cov --cov-report=term-missing  # coverage of domain + application
```

Result at submission: **135 passed; 99% line coverage of `domain/` and
`application/`** (97% across the whole code base).

## 4. Folder structure (layers point inward)

```
backend/
  domain/            entities, appointment states, payment strategies, policies,
                     events, ports (Clock, Notifier, NotifierFactory), repository ABCs
                     -> imports no FastAPI, SQLAlchemy or Pydantic (tests/test_architecture.py)
  application/       BookingService, AppointmentService, PaymentService,
                     ReconciliationService, ReferralService, InventoryService,
                     ReportService, AuthService, CatalogService, observers
  infrastructure/    SQLAlchemy models and repositories, InProcessEventBus,
                     ConsoleSmsNotifier + factory, SystemClock, bcrypt + JWT, settings
  api/               FastAPI app, routers, Pydantic schemas, dependency injection,
                     JWT role guard (customer, barber, owner)
  tests/             pytest: in-memory fakes for unit tests, TestClient for API tests
  seed.py            demo data
```

## 5. Design patterns in the code

| Pattern | Implemented in | What it does here |
|---|---|---|
| Repository | `domain/repositories.py` (interfaces), `infrastructure/repositories.py` (SQLAlchemy), `tests/fakes.py` (in-memory) | Services never see SQL; tests swap in fakes |
| Strategy (payments) | `domain/payments.py`: `PaymentStrategy`, `CashStrategy`, `MomoStrategy` | FR-12: MoMo needs a reference, cash does not |
| Strategy (policies) | `domain/policies.py`: `LoyaltyPolicy`, `CommissionPolicy` | Points per visit and commission rate are replaceable rules |
| State | `domain/appointment.py`: `AppointmentState` and five state classes | Illegal transitions raise `InvalidTransition` (HTTP 422) |
| Observer | `domain/events.py`, `infrastructure/event_bus.py`, `application/observers.py` | `AppointmentBooked` -> `NotificationObserver`; `ServiceCompleted` -> `LoyaltyObserver` |
| Factory Method | `domain/ports.py` (`NotifierFactory.create_notifier`), `infrastructure/notifiers.py` | `ConsoleSmsNotifierFactory` creates the v1 SMS stub |
| Dependency injection | `api/dependencies.py` | The only place that names concrete classes |

## 6. Business rules and where they are enforced

| Rule | Code | HTTP |
|---|---|---|
| FR-04 no overlapping bookings per barber | `BookingService._choose_barber`; partial unique index `uq_active_barber_start` (`infrastructure/orm_models.py`) for simultaneous requests | 409 `slot_conflict` |
| State transitions (Booked, InService, Completed, Cancelled, NoShow) | `domain/appointment.py` | 422 `invalid_transition` |
| FR-12 payment method required, MoMo reference required and unique | `domain/payments.py`, `PaymentService.record` | 422 `payment_invalid` |
| FR-05 customers change or cancel at least 1 hour before | `BookingService.reschedule`, `AppointmentService.cancel` | 422 `booking_rule` |
| Design rule (E): an appointment can only be started on its own day | `AppointmentService.start` | 422 `booking_rule` |
| FR-13 stock never negative | `Product.remove_stock` | 422 `insufficient_stock` |
| FR-15 variance needs a note; one closure per day | `DailyClosure.reconcile`, `ReconciliationService.close_day` | 422 `note_required`, 409 `day_already_closed` |
| FR-21 payment edits and deletions audited | `PaymentService.update/delete` | `GET /payments/audit-log` |
| FR-22 referral discount for both parties | `ReferralService.apply_discount` | applied on completion |
| FR-20 role-based access | `api/dependencies.require_roles`, router ownership checks | 403 |

The SMS notifier is a **stub**: it prints and logs the message instead of
sending a real SMS. A real provider is one new `Notifier` class and one new
`NotifierFactory` subclass registered in `infrastructure/notifiers.py`.

## 7. Demo flows (Swagger)

Run `python seed.py --reset` just before the demo: the seed creates today's
sample visits, so "today" must be the demo day. A full rehearsal transcript is in
`presentation/fallback/demo_rehearsal_output.txt`.

1. **Book (UC-03):** log in as the customer, `GET /services`,
   `GET /barbers/1/slots?service_id=1&day=<next open day>`, then `POST /appointments`
   with `{"service_id": 1, "barber_id": 1, "start_time": "<day>T10:00:00"}` (201,
   and the `[SMS stub]` line appears in the server console).
   Send it again to show `409 slot_conflict`. Call `GET /closures/expected` to
   show `403` for a customer.
2. **Serve and pay (UC-06, UC-07):** log in as barber Kojo. Seeded appointment
   `4` is Ama's haircut at 17:00 today. `POST /appointments/4/complete` first
   (422 `invalid_transition`), then `POST /appointments/4/start`, then `/complete`
   with `{"method": "momo"}` (422, no reference) and finally
   `{"method": "momo", "reference": "MP2612140001"}` (200 with receipt and points).
3. **Close day (UC-10):** log in as owner, `GET /closures/expected?day=<today>`
   (cash 45, MoMo 60 after flow 2), `POST /closures` with
   `{"date": "<today>", "counted_cash": 25, "counted_momo": 60}` (422 note
   required), resubmit with a `note` (201, cash variance -20), submit again (409).

## 8. Known limitations (honest scope)

- The React client in `../frontend` covers only the three demo flows; everything else is used through the API and `/docs`.
- SMS is a console stub; reminders two hours before (FR-07 second half) are not scheduled.
- Loyalty points are awarded but reward redemption (FR-08 second half) is not built.
- Visit history (FR-09) is available through the API (`GET /appointments` as a customer, `GET /customers/me` for points); there is no screen for it outside Figma.
- Not built: owner dashboard analytics (FR-19) and off-peak pricing (FR-23).
- Schema is created with `create_all`; Alembic migrations are planned for production.
- Times are local salon time; Ghana uses GMT all year, so no time-zone conversion is needed.
