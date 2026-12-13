import hashlib
import hmac
import ipaddress
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import COOKIE_NAME
from .models import AccessPeriod, Account, ApiKey, LoginSession, Membership, Store, db_session, utc_now

DB = Annotated[Session, Depends(db_session)]
SESSION_LIFETIME = timedelta(hours=12)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(value.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64 * 1024**2, dklen=32)
    return f"{salt.hex()}:{derived.hex()}"


DUMMY_PASSWORD = password_hash(secrets.token_urlsafe(32))


def verify_password(value: str, stored: str) -> bool:
    salt, _ = stored.split(":")
    return hmac.compare_digest(password_hash(value, bytes.fromhex(salt)), stored)


def signed_in(request: Request, db: DB) -> Account:
    token = request.cookies.get(COOKIE_NAME, "")
    account = db.scalar(
        select(Account).join(LoginSession).where(
            LoginSession.token_hash == digest(token), LoginSession.expires_at > utc_now(), Account.enabled.is_(True)
        )
    ) if token else None
    if account is None:
        raise HTTPException(401, "Sign in to continue.")
    return account


User = Annotated[Account, Depends(signed_in)]


def roles(*allowed: str):
    def require(user: User) -> Account:
        if user.role not in allowed:
            raise HTTPException(403, "Your account does not have access to this page.")
        return user
    return require


Admin = Annotated[Account, Depends(roles("admin"))]
Reviewer = Annotated[Account, Depends(roles("admin", "reviewer"))]


def memberships(db: Session, user: Account):
    return list(db.scalars(
        select(Store).join(Membership).where(
            Membership.account_id == user.id, Store.archived_at.is_(None)
        ).order_by(Store.name)
    ))


def store_for_user(db: Session, user: Account, store_id: int) -> Store:
    store = db.get(Store, store_id)
    if store and (user.role == "admin" or (
        user.role == "store" and store.archived_at is None and db.get(Membership, (user.id, store_id)) is not None
    )):
        return store
    raise HTTPException(404, "Store not found.")


def active_period(db: Session, store_id: int, now=None):
    now = now or utc_now()
    return db.scalar(select(AccessPeriod).where(
        AccessPeriod.store_id == store_id, AccessPeriod.starts_at <= now, AccessPeriod.ends_at > now
    ).order_by(AccessPeriod.ends_at.desc()).limit(1))


def client_ip(request: Request):
    try:
        address = ipaddress.ip_address(request.client.host if request.client else "")
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def api_store(request: Request, db: DB) -> Store:
    scheme, _, secret = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not secret.startswith("vton_") or len(secret) > 80:
        raise HTTPException(401, "Send a valid store API key.", headers={"WWW-Authenticate": "Bearer"})
    store = db.scalar(select(Store).join(ApiKey).where(
        ApiKey.secret_hash == digest(secret), ApiKey.revoked_at.is_(None)
    ))
    if store is None:
        raise HTTPException(401, "Store API key is invalid or revoked.", headers={"WWW-Authenticate": "Bearer"})
    address = client_ip(request)
    if store.archived_at is not None or not store.enabled or active_period(db, store.id) is None:
        raise HTTPException(403, "Store API access is inactive or outside its paid period.")
    if address is None or all(address not in ipaddress.ip_network(network) for network in store.allowed_ips):
        raise HTTPException(403, "This source IP is not allowed for the store.")
    return store


APIStore = Annotated[Store, Depends(api_store)]
