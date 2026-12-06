from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..dependencies import Actor, require_roles
from ..models import Customer, OtpChallenge, StaffUser
from ..rate_limit import client_ip, rate_limiter
from ..realtime import ws_tickets
from ..schemas import AuthOut, OTPRequestIn, OTPRequestOut, OTPVerifyIn, StaffLoginIn
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])

_DEMO_SHOWCASE_IDENTIFIERS = frozenset({"guest@dineflow.demo", "+919999999999"})


def _is_demo_showcase(identifier: str) -> bool:
    return bool(settings.demo_showcase_enabled and identifier in _DEMO_SHOWCASE_IDENTIFIERS)


# Pre-computed dummy hash used when a staff account is absent/inactive to equalize login timing.
_DUMMY_PASSWORD_HASH = hash_password("DineflowDummyTimingGuard!987654")


def normalise_identifier(raw: str) -> tuple[str, str]:
    value = raw.strip()
    if "@" in value:
        if any(ch.isspace() for ch in value):
            raise HTTPException(status_code=422, detail="Enter a valid email address or phone number")
        local, separator, domain = value.rpartition("@")
        if (
            not separator
            or not local
            or not domain
            or "." not in domain
            or ".." in domain
            or domain.startswith(".")
            or domain.endswith(".")
            or len(value) > 255
        ):
            raise HTTPException(status_code=422, detail="Enter a valid email address or phone number")
        return value.casefold(), "EMAIL"
    cleaned = "".join(ch for ch in value if ch.isdigit() or ch == "+")
    digits = cleaned.lstrip("+")
    if not 8 <= len(digits) <= 15 or ("+" in cleaned[1:]):
        raise HTTPException(status_code=422, detail="Enter a valid phone number with country code")
    return cleaned, "PHONE"


def otp_digest(code: str, identifier: str) -> str:
    message = f"dineflow:otp:{identifier}:{code}".encode()
    return hmac.new(settings.secret_key.encode(), message, hashlib.sha256).hexdigest()


@router.post("/customer/request-otp", response_model=OTPRequestOut)
def request_customer_otp(payload: OTPRequestIn, request: Request, db: Session = Depends(get_db)):
    identifier, channel = normalise_identifier(payload.identifier)
    ip = client_ip(request)
    is_showcase = _is_demo_showcase(identifier)
    rate_limiter.check(f"otp:ip:{ip}", limit=25 if is_showcase else 10, window_seconds=900)
    if not is_showcase:
        rate_limiter.check(f"otp:id:{hashlib.sha256(identifier.encode()).hexdigest()}", limit=4, window_seconds=900)

    now = datetime.now(timezone.utc)
    if not is_showcase:
        # Invalidate all previous outstanding codes for this contact before issuing a new one.
        db.query(OtpChallenge).filter(
            OtpChallenge.identifier == identifier,
            OtpChallenge.consumed_at.is_(None),
        ).update({OtpChallenge.consumed_at: now}, synchronize_session=False)

    code = settings.demo_showcase_otp if is_showcase else f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        identifier=identifier,
        channel=channel,
        customer_name=payload.name.strip(),
        code_hash=otp_digest(code, identifier),
        expires_at=now + timedelta(minutes=settings.otp_expiry_minutes),
        attempts=0,
    )
    db.add(challenge)
    db.commit()

    # Development-only debug code (or reserved demo showcase account when explicitly enabled).
    debug_code = (
        code
        if is_showcase or (settings.env_name == "development" and settings.demo_otp_enabled)
        else None
    )
    return OTPRequestOut(
        message="Verification code generated. Check your registered contact method.",
        debug_otp=debug_code,
    )


@router.post("/customer/verify-otp", response_model=AuthOut)
def verify_customer_otp(payload: OTPVerifyIn, request: Request, db: Session = Depends(get_db)):
    identifier, channel = normalise_identifier(payload.identifier)
    ip = client_ip(request)
    is_showcase = _is_demo_showcase(identifier)
    rate_limiter.check(f"otp-verify:ip:{ip}", limit=30, window_seconds=900)
    if not is_showcase:
        rate_limiter.check(f"otp-verify:id:{hashlib.sha256(identifier.encode()).hexdigest()}", limit=8, window_seconds=900)

    challenge = (
        db.query(OtpChallenge)
        .filter(
            OtpChallenge.identifier == identifier,
            OtpChallenge.channel == channel,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .with_for_update()
        .first()
    )
    if not challenge:
        raise HTTPException(status_code=400, detail="Invalid verification code")

    now = datetime.now(timezone.utc)
    expires_at = challenge.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Verification code expired")

    if challenge.attempts >= 5:
        challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=429, detail="Too many attempts. Request a new verification code")

    expected = otp_digest(payload.code, identifier)
    if not hmac.compare_digest(challenge.code_hash, expected):
        challenge.attempts += 1
        if challenge.attempts >= 5:
            challenge.consumed_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid verification code")

    challenge_id = challenge.id
    customer_name = challenge.customer_name
    try:
        if channel == "EMAIL":
            customer = db.query(Customer).filter(Customer.email == identifier).first()
            if customer is None:
                customer = Customer(name=customer_name, email=identifier)
                db.add(customer)
            else:
                customer.name = customer_name
        else:
            customer = db.query(Customer).filter(Customer.phone == identifier).first()
            if customer is None:
                customer = Customer(name=customer_name, phone=identifier)
                db.add(customer)
            else:
                customer.name = customer_name

        challenge.consumed_at = now
        db.commit()
        db.refresh(customer)
    except IntegrityError:
        db.rollback()
        # A simultaneous verification may have created the same unique contact first.
        customer = (
            db.query(Customer).filter(Customer.email == identifier).first()
            if channel == "EMAIL"
            else db.query(Customer).filter(Customer.phone == identifier).first()
        )
        if customer is None:
            raise HTTPException(status_code=409, detail="Could not complete sign-in. Please retry")
        db_challenge = db.get(OtpChallenge, challenge_id)
        if db_challenge and db_challenge.consumed_at is None:
            db_challenge.consumed_at = now
            db.commit()

    token = create_access_token(str(customer.id), "CUSTOMER", None)
    return AuthOut(access_token=token, role="CUSTOMER", name=customer.name)


@router.post("/staff/login", response_model=AuthOut)
def staff_login(payload: StaffLoginIn, request: Request, db: Session = Depends(get_db)):
    email = payload.email.casefold()
    rate_limiter.check(f"staff-login:ip:{client_ip(request)}", limit=20, window_seconds=900)
    rate_limiter.check(f"staff-login:email:{hashlib.sha256(email.encode()).hexdigest()}", limit=8, window_seconds=900)
    user = db.query(StaffUser).filter(StaffUser.email == email).first()
    if not user or not user.is_active:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email or password is incorrect")
    token = create_access_token(str(user.id), user.role, user.restaurant_id)
    return AuthOut(access_token=token, role=user.role, name=user.name, restaurant_id=user.restaurant_id)


@router.post("/staff/ws-ticket")
async def create_staff_ws_ticket(actor: Actor = Depends(require_roles("MANAGER", "CASHIER", "WAITER", "KITCHEN")), db: Session = Depends(get_db)):
    user = db.get(StaffUser, actor.subject_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Staff account is not active")
    if actor.role == "WAITER" and not user.is_on_duty:
        raise HTTPException(status_code=409, detail="Go on duty before connecting to live waiter alerts")
    ticket = await ws_tickets.issue(user.id, user.restaurant_id, user.role)
    return {"ticket": ticket, "expires_in": 30}
