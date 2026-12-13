"""Customer CRUD (FR-01, FR-09, FR-18) with ownership checks (FR-20)."""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from api.dependencies import ANY_USER, OWNER, STAFF, Container, get_container
from api.schemas import CampaignIn, CampaignOut, CustomerIn, CustomerOut, CustomerPatch
from domain.entities import Customer, Role, UserAccount

router = APIRouter(prefix="/customers", tags=["customers"])


def _self_or_staff(customer_id: int, account: UserAccount) -> None:
    if account.role == Role.CUSTOMER and account.customer_id != customer_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Customers can only access their own record")


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(STAFF)])
def create_customer(body: CustomerIn, c: Container = Depends(get_container)):
    customer = Customer(name=body.name, phone=body.phone, created_at=c.booking.clock.now(),
                        referral_code=c.referrals.new_code())
    return c.customers.create(customer)


@router.get("", response_model=List[CustomerOut], dependencies=[Depends(STAFF)])
def list_customers(c: Container = Depends(get_container)):
    return c.customers.list()


@router.get("/me", response_model=CustomerOut)
def my_record(account: UserAccount = Depends(ANY_USER), c: Container = Depends(get_container)):
    """FR-09: a customer views their points balance and referral code."""
    if account.customer_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This account has no customer record")
    return c.customers.get(account.customer_id)


@router.get("/lapsed", response_model=List[CustomerOut], dependencies=[Depends(OWNER)])
def lapsed(days: int = Query(21, ge=1), c: Container = Depends(get_container)):
    """FR-18: customers with no completed visit in the last `days` days."""
    return c.reports.lapsed_customers(days)


@router.post("/win-back-campaign", response_model=CampaignOut, dependencies=[Depends(OWNER)])
def win_back(body: CampaignIn, c: Container = Depends(get_container)):
    """UC-12: send a promotion to lapsed customers (through the notifier)."""
    return CampaignOut(sent=c.retention.send_win_back(body.days, body.message))


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: int, account: UserAccount = Depends(ANY_USER),
                 c: Container = Depends(get_container)):
    _self_or_staff(customer_id, account)
    return c.customers.get(customer_id)


@router.put("/{customer_id}", response_model=CustomerOut)
def replace_customer(customer_id: int, body: CustomerIn, account: UserAccount = Depends(ANY_USER),
                     c: Container = Depends(get_container)):
    _self_or_staff(customer_id, account)
    return c.customers.update(customer_id, body.model_dump())


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, body: CustomerPatch,
                    account: UserAccount = Depends(ANY_USER),
                    c: Container = Depends(get_container)):
    _self_or_staff(customer_id, account)
    return c.customers.update(customer_id, body.model_dump(exclude_unset=True))


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(OWNER)])
def delete_customer(customer_id: int, c: Container = Depends(get_container)):
    """Removes personal data; customers with history are anonymised (NFR-07)."""
    c.customers.delete(customer_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
