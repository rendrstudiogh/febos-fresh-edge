"""API integration tests: real SQLAlchemy repositories on in-memory SQLite.

Covers CRUD for Customer, Barber, Service, Product, Appointment and Payment,
role denial (FR-20), and the HTTP mapping of the business rules.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.dependencies import AppState
from api.main import create_app
from application.auth_service import AuthService
from application.referral_service import ReferralService
from domain.entities import Barber, Role, Service
from infrastructure import repositories as repos
from infrastructure.config import Settings
from infrastructure.notifiers import ConsoleSmsNotifier
from infrastructure.security import hash_password, verify_password
from tests.fakes import FixedClock
from tests.conftest import MONDAY_8AM

OWNER = ("+233200000000", "owner1234")
BARBER = ("+233240000001", "barber123")


@pytest.fixture
def client():
    settings = Settings(database_url="sqlite://", jwt_secret="test-secret-0123456789-abcdefghij",
                        token_ttl_hours=8, notifier_channel="console_sms")
    clock = FixedClock(MONDAY_8AM)
    state = AppState(settings, clock=clock)
    session = state.session_factory()
    customers, accounts = repos.SqlCustomerRepository(session), repos.SqlUserAccountRepository(session)
    auth = AuthService(accounts, customers, ReferralService(customers), hash_password,
                       verify_password, clock)
    services, barbers = repos.SqlServiceRepository(session), repos.SqlBarberRepository(session)
    services.save(Service("Haircut", 30, 30))
    kojo = barbers.save(Barber("Kojo", BARBER[0]))
    barbers.save(Barber("Yaw", "+233240000002"))
    auth.create_staff_account(*OWNER, Role.OWNER)
    auth.create_staff_account(*BARBER, Role.BARBER, barber_id=kojo.id)
    session.commit()
    session.close()
    ConsoleSmsNotifier.outbox.clear()
    with TestClient(create_app(state)) as test_client:
        test_client.clock = clock
        yield test_client
    state.engine.dispose()


def login(client, phone, password):
    response = client.post("/auth/login", data={"username": phone, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def owner(client):
    return login(client, *OWNER)


@pytest.fixture
def barber(client):
    return login(client, *BARBER)


@pytest.fixture
def customer(client):
    r = client.post("/auth/register", json={"name": "Ama Mensah", "phone": "+233550000001",
                                            "password": "customer123"})
    assert r.status_code == 201, r.text
    return login(client, "+233550000001", "customer123")


def book(client, headers, start="2026-12-14T10:00:00", barber_id=1, **extra):
    return client.post("/appointments", headers=headers,
                       json={"service_id": 1, "start_time": start, "barber_id": barber_id, **extra})


# ----- public access and auth ----------------------------------------------------
def test_public_can_browse_services_and_barbers(client):
    assert client.get("/health").json() == {"status": "ok"}
    info = client.get("/salon").json()
    assert info["opening_hours"] == "09:00 to 19:00" and "Sunday" not in info["open_days"]
    assert client.get("/services").json()[0]["price"] == 30.0
    assert [b["name"] for b in client.get("/barbers").json()] == ["Kojo", "Yaw"]
    slots = client.get("/barbers/1/slots", params={"service_id": 1, "day": "2026-12-14"}).json()
    assert slots[0] == "2026-12-14T09:00:00"


def test_login_failure_and_missing_token(client):
    r = client.post("/auth/login", data={"username": OWNER[0], "password": "wrong"})
    assert r.status_code == 401
    assert client.get("/appointments").status_code == 401
    assert client.get("/appointments", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_register_validates_phone_format(client):
    r = client.post("/auth/register", json={"name": "A B", "phone": "0241234567",
                                            "password": "customer123"})
    assert r.status_code == 422


def test_me_endpoints(client, customer):
    assert client.get("/auth/me", headers=customer).json()["role"] == "customer"
    me = client.get("/customers/me", headers=customer).json()
    assert me["name"] == "Ama Mensah" and me["referral_code"].startswith("FE")


# ----- FR-20 role denial ------------------------------------------------------------
@pytest.mark.parametrize("method,path,body", [
    ("post", "/services", {"name": "Dreadlocks", "price": 80, "duration_minutes": 90}),
    ("delete", "/barbers/1", None),
    ("post", "/closures", {"date": "2026-12-14", "counted_cash": 0, "counted_momo": 0}),
    ("get", "/reports/commission?start=2026-12-01&end=2026-12-31", None),
    ("get", "/customers", None),
    ("get", "/products", None),
    ("get", "/payments/audit-log", None),
])
def test_customer_cannot_open_owner_or_staff_functions(client, customer, method, path, body):
    kwargs = {"json": body} if body is not None else {}
    assert getattr(client, method)(path, headers=customer, **kwargs).status_code == 403


def test_barber_cannot_edit_payments_or_close_day(client, barber):
    assert client.delete("/payments/1", headers=barber).status_code == 403
    assert client.post("/closures", headers=barber, json={
        "date": "2026-12-14", "counted_cash": 0, "counted_momo": 0}).status_code == 403


def test_customer_cannot_see_another_customers_booking(client, customer, owner):
    other = client.post("/customers", headers=owner, json={"name": "Kofi", "phone": "+233550000002"}).json()
    appointment = book(client, owner, customer_id=other["id"]).json()
    assert client.get(f"/appointments/{appointment['id']}", headers=customer).status_code == 403
    assert client.get(f"/customers/{other['id']}", headers=customer).status_code == 403
    assert client.get("/appointments", headers=customer).json() == []


# ----- CRUD: barbers, services, products, customers ----------------------------------
def test_barber_crud(client, owner):
    created = client.post("/barbers", headers=owner, json={"name": "Kwesi", "phone": "+233240000003"})
    assert created.status_code == 201
    bid = created.json()["id"]
    assert client.get(f"/barbers/{bid}").json()["name"] == "Kwesi"
    assert client.put(f"/barbers/{bid}", headers=owner, json={
        "name": "Kwesi A.", "phone": "+233240000003", "commission_rate": 0.4}).json()["commission_rate"] == 0.4
    assert client.patch(f"/barbers/{bid}", headers=owner, json={"active": False}).json()["active"] is False
    assert client.delete(f"/barbers/{bid}", headers=owner).status_code == 204
    assert client.get(f"/barbers/{bid}").status_code == 404


def test_service_crud_and_in_use_protection(client, owner, customer):
    sid = client.post("/services", headers=owner, json={
        "name": "Shave", "price": 20, "duration_minutes": 20}).json()["id"]
    assert client.get(f"/services/{sid}").json()["price"] == 20.0
    assert client.put(f"/services/{sid}", headers=owner, json={
        "name": "Hot towel shave", "price": 25, "duration_minutes": 25}).json()["name"] == "Hot towel shave"
    assert client.patch(f"/services/{sid}", headers=owner, json={"price": 22}).json()["price"] == 22.0
    assert client.delete(f"/services/{sid}", headers=owner).status_code == 204
    book(client, customer)
    assert client.delete("/services/1", headers=owner).status_code == 409   # has appointments


def test_product_crud(client, owner, barber):
    r = client.post("/products", headers=owner, json={"name": "Pomade", "price": 35, "stock": 5,
                                                      "reorder_level": 2})
    pid = r.json()["id"]
    assert client.get(f"/products/{pid}", headers=barber).json()["is_low_stock"] is False
    assert client.put(f"/products/{pid}", headers=owner, json={
        "name": "Pomade XL", "price": 40, "stock": 4, "reorder_level": 2}).json()["price"] == 40.0
    assert client.patch(f"/products/{pid}", headers=owner, json={"stock": 2}).json()["is_low_stock"] is True
    assert [p["id"] for p in client.get("/products/low-stock", headers=barber).json()] == [pid]
    assert len(client.get("/products", headers=barber).json()) == 1
    assert client.delete(f"/products/{pid}", headers=owner).status_code == 204


def test_customer_crud(client, owner, customer):
    cid = client.post("/customers", headers=owner, json={"name": "Esi", "phone": "+233550000003"}).json()["id"]
    assert client.get(f"/customers/{cid}", headers=owner).json()["name"] == "Esi"
    assert client.put(f"/customers/{cid}", headers=owner, json={"name": "Esi Owusu", "phone": "+233550000003"}).json()["name"] == "Esi Owusu"
    assert client.patch(f"/customers/{cid}", headers=owner, json={"name": "Esi O."}).json()["name"] == "Esi O."
    assert len(client.get("/customers", headers=owner).json()) == 2
    assert client.delete(f"/customers/{cid}", headers=owner).status_code == 204
    assert client.get(f"/customers/{cid}", headers=owner).status_code == 404
    me = client.get("/customers/me", headers=customer).json()
    assert client.patch(f"/customers/{me['id']}", headers=customer, json={"name": "Ama M."}).status_code == 200


# ----- Appointments: SD-1, FR-04, State pattern, CRUD ------------------------------------
def test_booking_returns_201_and_sends_sms(client, customer):
    r = book(client, customer)
    assert r.status_code == 201 and r.json()["status"] == "Booked"
    assert ConsoleSmsNotifier.outbox[-1][0] == "+233550000001"


def test_double_booking_returns_409(client, customer):
    assert book(client, customer, "2026-12-14T14:00:00").status_code == 201
    r = book(client, customer, "2026-12-14T14:15:00")
    assert r.status_code == 409 and r.json()["error"] == "slot_conflict"


def test_booking_rule_violations_return_422(client, customer, owner):
    assert book(client, customer, "2026-12-13T10:00:00").status_code == 422   # Sunday
    assert book(client, owner).status_code == 422                            # staff need customer_id


def test_appointment_crud_and_lifecycle(client, customer, barber, owner):
    aid = book(client, customer).json()["id"]
    assert client.get(f"/appointments/{aid}", headers=customer).json()["status"] == "Booked"
    put = client.put(f"/appointments/{aid}", headers=customer,
                     json={"start_time": "2026-12-14T11:00:00", "barber_id": 2})
    assert put.status_code == 200 and put.json()["barber_id"] == 2
    patch = client.patch(f"/appointments/{aid}", headers=customer,
                         json={"start_time": "2026-12-14T12:00:00"})
    assert patch.json()["start_time"] == "2026-12-14T12:00:00"
    assert client.post(f"/appointments/{aid}/cancel", headers=customer).json()["status"] == "Cancelled"
    assert client.post(f"/appointments/{aid}/cancel", headers=customer).status_code == 422
    assert client.delete(f"/appointments/{aid}", headers=owner).status_code == 204
    assert client.get(f"/appointments/{aid}", headers=owner).status_code == 404


def test_barber_only_sees_and_runs_own_schedule(client, customer, barber):
    mine = book(client, customer, barber_id=1).json()["id"]
    theirs = book(client, customer, "2026-12-14T11:00:00", barber_id=2).json()["id"]
    assert [a["id"] for a in client.get("/appointments", headers=barber).json()] == [mine]
    assert client.post(f"/appointments/{theirs}/start", headers=barber).status_code == 403


def test_invalid_transition_returns_422(client, customer, barber):
    aid = book(client, customer).json()["id"]
    r = client.post(f"/appointments/{aid}/complete", headers=barber, json={"method": "cash"})
    assert r.status_code == 422 and r.json()["error"] == "invalid_transition"


def test_sd2_complete_with_momo_payment(client, customer, barber):
    aid = book(client, customer).json()["id"]
    assert client.post(f"/appointments/{aid}/start", headers=barber).json()["status"] == "InService"
    r = client.post(f"/appointments/{aid}/complete", headers=barber,
                    json={"method": "momo", "reference": "MP2612140001"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["appointment"]["status"] == "Completed"
    assert body["payment"]["method"] == "momo" and body["payment"]["amount"] == 30.0
    assert body["loyalty_points"] == 10


def test_failed_payment_rolls_back_the_whole_request(client, customer, barber):
    aid = book(client, customer).json()["id"]
    client.post(f"/appointments/{aid}/start", headers=barber)
    r = client.post(f"/appointments/{aid}/complete", headers=barber, json={"method": "momo"})
    assert r.status_code == 422 and r.json()["error"] == "payment_invalid"
    assert client.get(f"/appointments/{aid}", headers=barber).json()["status"] == "InService"


def test_walk_in_and_no_show(client, barber, owner):
    client.clock.current = client.clock.current.replace(hour=10)
    r = client.post("/appointments/walk-in", headers=barber,
                    json={"name": "Kwame", "service_id": 1, "barber_id": 1})
    assert r.status_code == 201 and r.json()["estimated_wait_minutes"] == 0
    aid = r.json()["appointment"]["id"]
    assert client.post(f"/appointments/{aid}/no-show", headers=barber).status_code == 422
    client.clock.current = client.clock.current.replace(minute=20)
    assert client.post(f"/appointments/{aid}/no-show", headers=barber).json()["status"] == "NoShow"


# ----- Payments CRUD + audit (FR-21) ------------------------------------------------------
def _paid_visit(client, customer, barber, start="2026-12-14T10:00:00"):
    aid = book(client, customer, start).json()["id"]
    client.post(f"/appointments/{aid}/start", headers=barber)
    receipt = client.post(f"/appointments/{aid}/complete", headers=barber, json={"method": "cash"})
    return aid, receipt.json()["payment"]["id"]


def test_payment_crud_with_audit_log(client, customer, barber, owner):
    aid, pid = _paid_visit(client, customer, barber)
    assert client.get(f"/payments/{pid}", headers=barber).json()["amount"] == 30.0
    assert len(client.get("/payments", headers=barber, params={"day": "2026-12-14"}).json()) == 1
    put = client.put(f"/payments/{pid}", headers=owner,
                     json={"method": "momo", "amount": 30, "reference": "MP1234567"})
    assert put.status_code == 200 and put.json()["reference"] == "MP1234567"
    assert client.patch(f"/payments/{pid}", headers=owner, json={"method": "cash"}).json()["method"] == "cash"
    assert client.post("/payments", headers=barber, json={"appointment_id": aid, "method": "cash"}).status_code == 409
    assert client.delete(f"/payments/{pid}", headers=owner).status_code == 204
    recreated = client.post("/payments", headers=barber, json={"appointment_id": aid, "method": "cash"})
    assert recreated.status_code == 201
    log = client.get("/payments/audit-log", headers=owner).json()
    assert [e["action"] for e in log] == ["update", "update", "delete"]
    assert log[0]["before"]["method"] == "cash" and log[0]["after"]["method"] == "momo"


# ----- Product sale (FR-13) --------------------------------------------------------------
def test_product_sale_and_overselling(client, owner, barber):
    pid = client.post("/products", headers=owner, json={"name": "Pomade", "price": 35, "stock": 3}).json()["id"]
    r = client.post(f"/products/{pid}/sales", headers=barber, json={"quantity": 2, "method": "cash"})
    assert r.status_code == 201 and r.json()["product"]["stock"] == 1 and r.json()["total"] == 70.0
    r = client.post(f"/products/{pid}/sales", headers=barber, json={"quantity": 2, "method": "cash"})
    assert r.status_code == 422 and r.json()["error"] == "insufficient_stock"
    assert client.get(f"/products/{pid}", headers=barber).json()["stock"] == 1


# ----- Close day (SD-3, FR-15) and reports ----------------------------------------------
def test_close_day_flow(client, customer, barber, owner):
    _paid_visit(client, customer, barber)
    expected = client.get("/closures/expected", headers=owner, params={"day": "2026-12-14"}).json()
    assert expected == {"date": "2026-12-14", "cash": 30.0, "momo": 0.0}
    body = {"date": "2026-12-14", "counted_cash": 25, "counted_momo": 0}
    r = client.post("/closures", headers=owner, json=body)
    assert r.status_code == 422 and r.json()["error"] == "note_required"
    r = client.post("/closures", headers=owner, json={**body, "note": "GHS 5 given as change"})
    assert r.status_code == 201 and r.json()["cash_variance"] == -5.0
    assert client.post("/closures", headers=owner, json={**body, "note": "again"}).status_code == 409
    assert client.get("/closures/2026-12-14", headers=owner).json()["balanced"] is False
    assert client.get("/closures/2026-12-15", headers=owner).status_code == 404


def test_reports_and_campaign(client, customer, barber, owner):
    _paid_visit(client, customer, barber)
    rows = client.get("/reports/commission", headers=owner,
                      params={"start": "2026-12-14", "end": "2026-12-14"}).json()
    assert rows[0]["customers_served"] == 1 and rows[0]["commission"] == 9.0
    assert client.get("/customers/lapsed", headers=owner, params={"days": 30}).json() == []
    sent = client.post("/customers/win-back-campaign", headers=owner,
                       json={"days": 30, "message": "We miss you!"}).json()
    assert sent == {"sent": 0}


def test_referral_through_api(client, customer, barber):
    code = client.get("/customers/me", headers=customer).json()["referral_code"]
    r = client.post("/auth/register", json={"name": "Kofi", "phone": "+233550000002",
                                            "password": "kofi12345", "referral_code": code})
    assert r.status_code == 201
    kofi = login(client, "+233550000002", "kofi12345")
    aid = book(client, kofi).json()["id"]
    client.post(f"/appointments/{aid}/start", headers=barber)
    receipt = client.post(f"/appointments/{aid}/complete", headers=barber, json={"method": "cash"}).json()
    assert receipt["payment"]["amount"] == 27.0
    assert client.get("/customers/me", headers=customer).json()["referral_credits"] == 1
