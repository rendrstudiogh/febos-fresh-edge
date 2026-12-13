"""CatalogService: generic CRUD for customers, barbers, services and products (FR-14)."""
from __future__ import annotations

from dataclasses import fields
from typing import Generic, List, TypeVar

from domain.errors import NotFound
from domain.repositories import AppointmentRepository, CustomerRepository, Repository

T = TypeVar("T")


class CrudService(Generic[T]):
    def __init__(self, repository: Repository, label: str):
        self.repository = repository
        self.label = label

    def create(self, entity: T) -> T:
        return self.repository.save(entity)

    def get(self, entity_id: int) -> T:
        entity = self.repository.get(entity_id)
        if entity is None:
            raise NotFound(f"{self.label} not found.")
        return entity

    def list(self) -> List[T]:
        return self.repository.list()

    def update(self, entity_id: int, changes: dict) -> T:
        entity = self.get(entity_id)
        allowed = {f.name for f in fields(entity)} - {"id"}
        for key, value in changes.items():
            if key in allowed:
                setattr(entity, key, value)
        return self.repository.save(entity)

    def delete(self, entity_id: int) -> None:
        self.get(entity_id)
        self.repository.delete(entity_id)


class CustomerService(CrudService):
    def __init__(self, customers: CustomerRepository, appointments: AppointmentRepository):
        super().__init__(customers, "Customer")
        self.appointments = appointments

    def delete(self, entity_id: int) -> None:
        """Erase personal data. Customers with visits are anonymised so that
        payment and appointment history stays consistent (NFR-07)."""
        customer = self.get(entity_id)
        if self.appointments.list_for(customer_id=entity_id):
            customer.anonymise()
            self.repository.save(customer)
        else:
            self.repository.delete(entity_id)
