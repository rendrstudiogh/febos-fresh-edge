from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from api.dependencies import ANY_USER, AppState, Container, get_container, get_state
from api.schemas import CustomerOut, RegisterIn, TokenOut
from infrastructure.security import create_token

router = APIRouter(prefix="/auth", tags=["auth (UC-02)"])


@router.post("/register", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, c: Container = Depends(get_container)):
    """FR-01: a customer registers with phone number and password (optional referral code, FR-22)."""
    return c.auth.register_customer(body.name, body.phone, body.password, body.referral_code)


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), c: Container = Depends(get_container),
          state: AppState = Depends(get_state)):
    """Log in with phone number as username. Returns a JWT valid for 8 hours (NFR-06)."""
    account = c.auth.authenticate(form.username, form.password)
    token = create_token(account.id, account.role.value, state.settings.jwt_secret,
                         state.settings.token_ttl_hours)
    return TokenOut(access_token=token, role=account.role.value)


@router.get("/me")
def me(account=Depends(ANY_USER)):
    return {"account_id": account.id, "phone": account.phone, "role": account.role.value,
            "customer_id": account.customer_id, "barber_id": account.barber_id}
