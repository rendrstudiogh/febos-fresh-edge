"""InventoryService: product sales and stock (UC-08, FR-13, FR-17)."""
from __future__ import annotations

from typing import List, Optional

from application.payment_service import PaymentService
from domain.entities import Product, ProductSale, money
from domain.errors import NotFound
from domain.payments import strategy_for
from domain.ports import Clock
from domain.repositories import ProductRepository, ProductSaleRepository


class InventoryService:
    def __init__(self, products: ProductRepository, sales: ProductSaleRepository,
                 payment_service: PaymentService, clock: Clock):
        self.products = products
        self.sales = sales
        self.payment_service = payment_service
        self.clock = clock

    def sell(self, product_id: int, quantity: int, method, reference: Optional[str] = None):
        product = self.products.get(product_id)
        if product is None:
            raise NotFound("Product not found.")
        product.remove_stock(quantity)          # Update stock (include), rejects negatives
        total = money(product.price * quantity)
        # Validate payment before anything is stored.
        strategy_for(method).validate(total, reference)
        sale = self.sales.save(ProductSale(product_id=product.id, quantity=quantity,
                                           unit_price=product.price, sold_at=self.clock.now()))
        payment = self.payment_service.record(None, method, total, reference,
                                              product_sale_id=sale.id)
        self.products.save(product)
        return sale, payment, product

    def low_stock(self) -> List[Product]:
        return [p for p in self.products.list() if p.is_low_stock]
