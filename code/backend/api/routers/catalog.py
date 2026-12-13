"""CRUD for barbers, services and products (UC-09, FR-14) plus product sales (UC-08)."""
from datetime import date
from typing import List

from fastapi import APIRouter, Depends, Query, Response, status

from api.dependencies import OWNER, STAFF, Container, get_container
from api.schemas import (BarberIn, BarberOut, BarberPatch, BarberPublicOut, PaymentOut, ProductIn,
                         ProductOut, ProductPatch, SaleIn, SaleOut, ServiceIn, ServiceOut,
                         ServicePatch)
from domain.entities import Barber, Product, Service

barbers = APIRouter(prefix="/barbers", tags=["barbers (UC-09)"])
services = APIRouter(prefix="/services", tags=["services (UC-01, UC-09)"])
products = APIRouter(prefix="/products", tags=["products (UC-08, UC-09)"])


# ----- barbers -----------------------------------------------------------
@barbers.get("", response_model=List[BarberPublicOut])
def list_barbers(c: Container = Depends(get_container)):
    """FR-02: public list of barbers."""
    return [b for b in c.barbers.list() if b.active]


@barbers.get("/{barber_id}", response_model=BarberPublicOut)
def get_barber(barber_id: int, c: Container = Depends(get_container)):
    return c.barbers.get(barber_id)


@barbers.get("/{barber_id}/slots")
def free_slots(barber_id: int, service_id: int, day: date, c: Container = Depends(get_container)):
    """Check availability: free start times for this barber, service and day."""
    c.barbers.get(barber_id)
    return [t.isoformat() for t in c.booking.available_slots(barber_id, service_id, day)]


@barbers.post("", response_model=BarberOut, status_code=status.HTTP_201_CREATED,
              dependencies=[Depends(OWNER)])
def create_barber(body: BarberIn, c: Container = Depends(get_container)):
    return c.barbers.create(Barber(**body.model_dump()))


@barbers.put("/{barber_id}", response_model=BarberOut, dependencies=[Depends(OWNER)])
def replace_barber(barber_id: int, body: BarberIn, c: Container = Depends(get_container)):
    return c.barbers.update(barber_id, body.model_dump())


@barbers.patch("/{barber_id}", response_model=BarberOut, dependencies=[Depends(OWNER)])
def update_barber(barber_id: int, body: BarberPatch, c: Container = Depends(get_container)):
    return c.barbers.update(barber_id, body.model_dump(exclude_unset=True))


@barbers.delete("/{barber_id}", status_code=status.HTTP_204_NO_CONTENT,
                dependencies=[Depends(OWNER)])
def delete_barber(barber_id: int, c: Container = Depends(get_container)):
    c.barbers.delete(barber_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----- services ----------------------------------------------------------
@services.get("", response_model=List[ServiceOut])
def list_services(c: Container = Depends(get_container)):
    """FR-02: anyone can view services and prices without logging in."""
    return [s for s in c.services.list() if s.active]


@services.get("/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, c: Container = Depends(get_container)):
    return c.services.get(service_id)


@services.post("", response_model=ServiceOut, status_code=status.HTTP_201_CREATED,
               dependencies=[Depends(OWNER)])
def create_service(body: ServiceIn, c: Container = Depends(get_container)):
    return c.services.create(Service(**body.model_dump()))


@services.put("/{service_id}", response_model=ServiceOut, dependencies=[Depends(OWNER)])
def replace_service(service_id: int, body: ServiceIn, c: Container = Depends(get_container)):
    return c.services.update(service_id, body.model_dump())


@services.patch("/{service_id}", response_model=ServiceOut, dependencies=[Depends(OWNER)])
def update_service(service_id: int, body: ServicePatch, c: Container = Depends(get_container)):
    return c.services.update(service_id, body.model_dump(exclude_unset=True))


@services.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT,
                 dependencies=[Depends(OWNER)])
def delete_service(service_id: int, c: Container = Depends(get_container)):
    c.services.delete(service_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----- products ----------------------------------------------------------
@products.get("", response_model=List[ProductOut], dependencies=[Depends(STAFF)])
def list_products(c: Container = Depends(get_container)):
    return c.products.list()


@products.get("/low-stock", response_model=List[ProductOut], dependencies=[Depends(STAFF)])
def low_stock(c: Container = Depends(get_container)):
    """FR-17: products at or below their reorder level."""
    return c.inventory.low_stock()


@products.get("/{product_id}", response_model=ProductOut, dependencies=[Depends(STAFF)])
def get_product(product_id: int, c: Container = Depends(get_container)):
    return c.products.get(product_id)


@products.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED,
               dependencies=[Depends(OWNER)])
def create_product(body: ProductIn, c: Container = Depends(get_container)):
    return c.products.create(Product(**body.model_dump()))


@products.put("/{product_id}", response_model=ProductOut, dependencies=[Depends(OWNER)])
def replace_product(product_id: int, body: ProductIn, c: Container = Depends(get_container)):
    return c.products.update(product_id, body.model_dump())


@products.patch("/{product_id}", response_model=ProductOut, dependencies=[Depends(OWNER)])
def update_product(product_id: int, body: ProductPatch, c: Container = Depends(get_container)):
    return c.products.update(product_id, body.model_dump(exclude_unset=True))


@products.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT,
                 dependencies=[Depends(OWNER)])
def delete_product(product_id: int, c: Container = Depends(get_container)):
    c.products.delete(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@products.post("/{product_id}/sales", response_model=SaleOut,
               status_code=status.HTTP_201_CREATED, dependencies=[Depends(STAFF)])
def sell_product(product_id: int, body: SaleIn, c: Container = Depends(get_container)):
    """UC-08 / FR-13: record a sale, take payment and reduce stock."""
    sale, payment, product = c.inventory.sell(product_id, body.quantity, body.method, body.reference)
    return SaleOut(sale_id=sale.id, product=ProductOut.model_validate(product),
                   quantity=sale.quantity, total=sale.total,
                   payment=PaymentOut.model_validate(payment))
