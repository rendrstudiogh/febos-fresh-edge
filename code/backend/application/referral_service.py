"""ReferralService (FR-22, W7).

Each customer gets a referral code. A new customer who registers with a
code gets a discount on their first completed visit, and at that moment
the referrer earns one credit worth the same discount on their next visit.
"""
from __future__ import annotations

import secrets
import string
from decimal import Decimal
from typing import Optional

from application.config import BusinessRules
from domain.entities import ZERO, Customer, money
from domain.errors import InvalidReferralCode
from domain.repositories import CustomerRepository

ALPHABET = string.ascii_uppercase + string.digits


class ReferralService:
    def __init__(self, customers: CustomerRepository, rules: BusinessRules = BusinessRules()):
        self.customers = customers
        self.rate = rules.referral_discount_rate

    def new_code(self) -> str:
        while True:
            code = "FE" + "".join(secrets.choice(ALPHABET) for _ in range(6))
            if self.customers.get_by_referral_code(code) is None:
                return code

    def link_referrer(self, customer: Customer, code: Optional[str]) -> None:
        if not code:
            return
        referrer = self.customers.get_by_referral_code(code.strip().upper())
        if referrer is None or referrer.id == customer.id:
            raise InvalidReferralCode("Referral code not recognised.")
        customer.referred_by_id = referrer.id

    def apply_discount(self, customer: Customer, price: Decimal) -> Decimal:
        """Return the discount for this visit and update both parties' records.

        Called when a visit is completed, so "first completed visit" holds.
        The caller saves `customer`; the referrer is saved here.
        """
        discount = money(price * self.rate)
        if customer.referred_by_id and not customer.referral_discount_used:
            customer.referral_discount_used = True
            referrer = self.customers.get(customer.referred_by_id)
            if referrer is not None:
                referrer.referral_credits += 1
                self.customers.save(referrer)
            return discount
        if customer.referral_credits > 0:
            customer.referral_credits -= 1
            return discount
        return ZERO
