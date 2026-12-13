"""Load demonstration data: 3 barbers, the services and prices from report
Section 1, 5 products, demo accounts and sample appointments for today.

Usage:  python seed.py            (adds data to an empty database)
        python seed.py --reset    (deletes febos.db first)

All names, phone numbers and prices are sample data (E), not client records.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from decimal import Decimal

from domain.appointment import Appointment
from domain.entities import Barber, Customer, Payment, PaymentMethod, Product, Role, Service
from infrastructure import repositories as repos
from infrastructure.config import get_settings
from infrastructure.database import create_schema, make_engine, make_session_factory
from infrastructure.security import hash_password
from application.auth_service import AuthService
from application.config import BusinessRules
from application.referral_service import ReferralService
from infrastructure.clock import SystemClock

D = Decimal

SERVICES = [  # report Section 1 table (E)
    ("Haircut", D("30"), 30),
    ("Kids cut", D("20"), 30),
    ("Beard trim", D("15"), 15),
    ("Shave", D("20"), 20),
    ("Colouring", D("60"), 60),
]
BARBERS = [("Kojo", "+233240000001"), ("Yaw", "+233240000002"), ("Kwesi", "+233240000003")]
PRODUCTS = [
    ("Pomade 100 g", D("35"), 12, 4),
    ("Hair oil 150 ml", D("25"), 10, 4),
    ("Beard balm", D("40"), 6, 3),
    ("Wave brush", D("30"), 3, 3),          # at reorder level: shows FR-17
    ("Clipper oil", D("15"), 8, 3),
]
OWNER_PHONE, BARBER_PASSWORD, OWNER_PASSWORD = "+233200000000", "barber123", "owner1234"
CUSTOMER_PHONE, CUSTOMER_PASSWORD = "+233550000001", "customer123"


def seed(database_url: str | None = None) -> None:
    url = database_url or get_settings().database_url
    engine = make_engine(url)
    create_schema(engine)
    session = make_session_factory(engine)()
    clock = SystemClock()
    customers = repos.SqlCustomerRepository(session)
    barbers = repos.SqlBarberRepository(session)
    services = repos.SqlServiceRepository(session)
    products = repos.SqlProductRepository(session)
    appointments = repos.SqlAppointmentRepository(session)
    payments = repos.SqlPaymentRepository(session)
    accounts = repos.SqlUserAccountRepository(session)
    if services.list():
        print("Database already seeded. Use --reset to start again.")
        return

    auth = AuthService(accounts, customers, ReferralService(customers), hash_password,
                       lambda p, h: False, clock)
    svc = [services.save(Service(name=n, price=p, duration_minutes=m)) for n, p, m in SERVICES]
    brb = [barbers.save(Barber(name=n, phone=ph)) for n, ph in BARBERS]
    for n, p, s, r in PRODUCTS:
        products.save(Product(name=n, price=p, stock=s, reorder_level=r))

    auth.create_staff_account(OWNER_PHONE, OWNER_PASSWORD, Role.OWNER)
    for b in brb:
        auth.create_staff_account(b.phone, BARBER_PASSWORD, Role.BARBER, barber_id=b.id)
    ama = auth.register_customer("Ama Mensah", CUSTOMER_PHONE, CUSTOMER_PASSWORD)
    walkers = [customers.save(Customer(name=n, phone=ph, created_at=clock.now(),
                                       referral_code=f"FESEED{i}"))
               for i, (n, ph) in enumerate([("Kofi Boateng", "+233550000002"),
                                            ("Esi Owusu", "+233550000003"),
                                            ("Nana Asante", "+233550000004")])]

    # Sample appointments today: three completed and paid earlier in the day
    # (so the owner can close the day), plus bookings later today and on the next open day.
    today = clock.now().replace(hour=0, minute=0, second=0, microsecond=0)
    haircut, beard = svc[0], svc[2]
    done = [(walkers[0], brb[0], haircut, 9, PaymentMethod.CASH, None),
            (walkers[1], brb[1], haircut, 9, PaymentMethod.MOMO, "MP2612120001"),
            (walkers[2], brb[2], beard, 10, PaymentMethod.CASH, None)]
    for cust, barber, service, hour, method, ref in done:
        start = today + timedelta(hours=hour)
        a = appointments.save(Appointment(customer_id=cust.id, barber_id=barber.id,
                                          service_id=service.id, start_time=start,
                                          end_time=start + timedelta(minutes=service.duration_minutes),
                                          price=service.price, status="Completed",
                                          created_at=start))
        payments.save(Payment(amount=service.price, method=method, reference=ref,
                              paid_at=a.end_time, appointment_id=a.id))
        cust.loyalty_points += 10
        customers.save(cust)
    next_open = today + timedelta(days=1)            # the next day the salon is open (FR-02)
    while next_open.weekday() not in BusinessRules().open_weekdays:
        next_open += timedelta(days=1)
    for cust, barber, day, hour in [(ama, brb[0], today, 17), (walkers[0], brb[1], today, 18),
                                    (ama, brb[2], next_open, 11)]:
        start = day + timedelta(hours=hour)
        appointments.save(Appointment(customer_id=cust.id, barber_id=barber.id,
                                      service_id=haircut.id, start_time=start,
                                      end_time=start + timedelta(minutes=30),
                                      price=haircut.price, created_at=clock.now()))
    session.commit()
    session.close()
    print("Seeded: 5 services, 3 barbers, 5 products, 4 customers, 6 appointments.")
    print(f"Owner login:    {OWNER_PHONE} / {OWNER_PASSWORD}")
    print(f"Barber login:   {BARBERS[0][1]} / {BARBER_PASSWORD}  (also {BARBERS[1][1]}, {BARBERS[2][1]})")
    print(f"Customer login: {CUSTOMER_PHONE} / {CUSTOMER_PASSWORD}")


if __name__ == "__main__":
    if "--reset" in sys.argv and os.path.exists("febos.db"):
        os.remove("febos.db")
    seed()
