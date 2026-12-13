# FEBOS: Fresh Edge Booking and Operations System

GHSCC.211 Software Design, Coursework I (Lancaster University Ghana, 2026-27).

Online booking, payment recording and close-of-day reconciliation for a three-barber salon near
campus. "Fresh Edge Barbers" is a pseudonym for the client; all data in the code is sample data.

**Project site and clickable prototype:** https://rendrstudiogh.github.io/febos-fresh-edge/

## What is here

| Folder | Contents |
|---|---|
| `code/backend` | Step 12: object-oriented FastAPI application with CRUD for Customer, Barber, Service, Product, Appointment and Payment, the business rules, and 135 pytest tests. Start with its README. |
| `code/frontend` | React 18 and Vite client for the three core flows (book, serve and pay, close day). |
| `docs` | The GitHub Pages site: project page and the offline clickable prototype (390 x 844 screens). |

## Run it

Python 3.12 or later.

```bash
cd code/backend
pip install -r requirements.txt
python seed.py --reset
uvicorn api.main:app --reload
```

Open http://127.0.0.1:8000/docs for the interactive API. Run the tests with `python -m pytest`.

Frontend (second terminal):

```bash
cd code/frontend
npm install
npm run dev
```

## Design patterns

| Pattern | Where |
|---|---|
| Repository | `domain/repositories.py`, `infrastructure/repositories.py` |
| Strategy (Cash and MoMo payments) | `domain/payments.py` |
| State (appointment lifecycle) | `domain/appointment.py` |
| Observer (domain events) | `application/observers.py`, `infrastructure/event_bus.py` |
| Factory Method (SMS notifier) | `domain/ports.py`, `infrastructure/notifiers.py` |
