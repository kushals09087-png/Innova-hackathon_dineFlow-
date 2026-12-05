from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import Customer, StaffUser
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    subject_id: int
    role: str
    restaurant_id: int | None


def get_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Actor:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in required")
    try:
        payload = decode_access_token(credentials.credentials)
        actor = Actor(
            subject_id=int(payload["sub"]),
            role=str(payload["role"]),
            restaurant_id=payload.get("restaurant_id"),
        )
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")

    if actor.role == "CUSTOMER":
        exists = db.get(Customer, actor.subject_id)
        if not exists or actor.restaurant_id is not None:
            exists = None
    elif actor.role in {"MANAGER", "CASHIER", "WAITER", "KITCHEN"}:
        exists = db.get(StaffUser, actor.subject_id)
        if exists and (
            not exists.is_active
            or exists.restaurant_id != actor.restaurant_id
            or exists.role != actor.role
        ):
            exists = None
    else:
        exists = None

    if not exists:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account is not active")
    return actor


def require_roles(*roles: str):
    allowed = frozenset(roles)

    def dependency(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have permission for this action")
        return actor

    return dependency
