"""AuthService: registration and login (UC-02, FR-01, FR-20)."""
from __future__ import annotations

from typing import Callable, Optional

from application.referral_service import ReferralService
from domain.entities import Customer, Role, UserAccount
from domain.errors import AuthenticationFailed, DuplicateRecord
from domain.ports import Clock
from domain.repositories import CustomerRepository, UserAccountRepository


class AuthService:
    def __init__(self, accounts: UserAccountRepository, customers: CustomerRepository,
                 referrals: ReferralService, hash_password: Callable[[str], str],
                 verify_password: Callable[[str, str], bool], clock: Clock):
        self.accounts = accounts
        self.customers = customers
        self.referrals = referrals
        self.hash_password = hash_password
        self.verify_password = verify_password
        self.clock = clock

    def register_customer(self, name: str, phone: str, password: str,
                          referral_code: Optional[str] = None) -> Customer:
        if self.accounts.get_by_phone(phone):
            raise DuplicateRecord("An account with this phone number already exists.")
        customer = self.customers.get_by_phone(phone) or Customer(
            name=name, phone=phone, created_at=self.clock.now())
        customer.name = name
        self.referrals.link_referrer(customer, referral_code)
        if not customer.referral_code:
            customer.referral_code = self.referrals.new_code()
        customer = self.customers.save(customer)
        self.accounts.save(UserAccount(phone=phone, password_hash=self.hash_password(password),
                                       role=Role.CUSTOMER, customer_id=customer.id))
        return customer

    def create_staff_account(self, phone: str, password: str, role: Role,
                             barber_id: Optional[int] = None) -> UserAccount:
        if self.accounts.get_by_phone(phone):
            raise DuplicateRecord("An account with this phone number already exists.")
        return self.accounts.save(UserAccount(phone=phone, password_hash=self.hash_password(password),
                                              role=role, barber_id=barber_id))

    def authenticate(self, phone: str, password: str) -> UserAccount:
        account = self.accounts.get_by_phone(phone)
        if account is None or not self.verify_password(password, account.password_hash):
            raise AuthenticationFailed("Incorrect phone number or password.")
        return account
