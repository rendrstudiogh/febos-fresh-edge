# Fresh Edge Barbers: React frontend (prototype)

A minimal React 18 + Vite client for the three core flows of report Section 9.
It talks to the FastAPI backend in `../backend` through the Vite dev server,
which forwards `/api/*` to `http://127.0.0.1:8000`, so the backend needs no CORS
settings.

| Flow | Screens | Use cases |
|---|---|---|
| A. Book (customer) | Home, Choose a service, Barber and time, Booked | UC-01, UC-03 (FR-02 to FR-04, FR-07) |
| B. Serve and pay (barber) | Today's queue, Appointment, Record payment, Receipt | UC-05, UC-06, UC-07 (FR-10 to FR-12) |
| C. Close day (owner) | Owner dashboard, Close the day, Variance report | UC-10 (FR-14, FR-15) |

Each role sees its own flow after logging in. The buttons shown depend on the
appointment's state, and the server checks the same rules again, so a stale
screen still cannot break them (the State pattern lives in `backend/domain`).

## Run

Start the backend first (see `../backend/README.md`), then:

```bash
npm install
npm run dev          # http://localhost:5173
```

Log in with a demo account (the chips on the login screen fill them in):
customer `+233550000001` / `customer123`, barber `+233240000001` / `barber123`,
owner `+233200000000` / `owner1234`.

To point at a backend on another address: `FEBOS_API=http://host:port npm run dev`.

## Check

`e2e/demo_flows.cjs` drives all three flows in Chromium with Playwright,
including a double booking from two browser tabs (409), a MoMo payment without a
reference (422) and a close-day variance without a note (422), and saves a
screenshot of every screen. Run it on a freshly seeded database
(`python seed.py --reset`, the same day), with the backend and `npm run dev`
running:

```bash
node e2e/demo_flows.cjs e2e-screens
```

## Scope

Only the three demo flows have screens. Registration, cancelling and
rescheduling, walk-ins, product sales, reports and data management work through
the API (`http://127.0.0.1:8000/docs`) but have no screens yet. Styling is
plain CSS using the design tokens of report Section 9 (`src/styles.css`), not
Tailwind CSS.
