import secrets
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .config import COOKIE_NAME, SECURE_COOKIE
from .models import Account, Audit, LoginLimit, LoginSession, Membership, Store, iso, utc_now
from .schemas import AccountInput, LoginInput
from .security import DB, DUMMY_PASSWORD, SESSION_LIFETIME, Admin, User, client_ip, digest, memberships, password_hash, verify_password

router = APIRouter()


def account_view(account):
    return {"id": account.id, "name": account.name, "email": account.email, "role": account.role}


@router.post("/auth/login")
def login(data: LoginInput, request: Request, response: Response, db: DB):
    now = utc_now()
    key = digest(str(client_ip(request)))
    limit = db.get(LoginLimit, key, with_for_update=True)
    if limit is None:
        try:
            with db.begin_nested():
                limit = LoginLimit(key=key, attempts=0, until=now + timedelta(minutes=10))
                db.add(limit)
                db.flush()
        except IntegrityError:
            limit = db.get(LoginLimit, key, with_for_update=True)
    if limit.until <= now:
        limit.attempts = 0
        limit.until = now + timedelta(minutes=10)
    if limit.attempts >= 30:
        raise HTTPException(429, "Too many sign-in attempts. Try again in a few minutes.")
    account = db.scalar(select(Account).where(Account.email == data.email, Account.enabled.is_(True)))
    valid = verify_password(data.password, account.password_hash if account else DUMMY_PASSWORD)
    if not valid or account is None:
        limit.attempts += 1
        db.commit()
        raise HTTPException(401, "Email or password is incorrect.")

    token = secrets.token_urlsafe(32)
    previous_token = request.cookies.get(COOKIE_NAME)
    if previous_token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(previous_token)))
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(LoginSession(account_id=account.id, token_hash=digest(token), expires_at=now + SESSION_LIFETIME))
    limit.attempts = 0
    db.commit()
    response.set_cookie(
        COOKIE_NAME, token, max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True, secure=SECURE_COOKIE, samesite="lax",
    )
    return account_view(account)


@router.get("/auth/me")
def me(user: User, db: DB):
    return {
        **account_view(user),
        "stores": [{"id": store.id, "name": store.name, "url": store.url} for store in memberships(db, user)],
    }


@router.post("/auth/logout", status_code=204)
def logout(request: Request, db: DB):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == digest(token)))
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(COOKIE_NAME, secure=SECURE_COOKIE, httponly=True, samesite="lax")
    return response


@router.get("/console/accounts")
def accounts(db: DB, user: Admin, store_id: int | None = None):
    query = select(Account)
    if store_id is not None:
        query = query.join(Membership).where(Membership.store_id == store_id)
    else:
        query = query.where(Account.role == "reviewer")
    return [
        {**account_view(account), "enabled": account.enabled, "created_at": iso(account.created_at)}
        for account in db.scalars(query.order_by(Account.name))
    ]


@router.post("/console/accounts", status_code=201)
def create_account(data: AccountInput, db: DB, user: Admin):
    if data.role == "store":
        store = db.get(Store, data.store_id, with_for_update=True) if data.store_id is not None else None
        if store is None or store.archived_at is not None:
            raise HTTPException(422, "Choose a current store for this account.")
    if data.role == "reviewer" and data.store_id is not None:
        raise HTTPException(422, "Reviewer accounts are assigned to the review queue.")
    account = Account(
        name=data.name, email=data.email, role=data.role, password_hash=password_hash(data.password)
    )
    db.add(account)
    try:
        db.flush()
        if data.store_id:
            db.add(Membership(account_id=account.id, store_id=data.store_id))
        db.add(Audit(
            account_id=user.id, store_id=data.store_id, action="account.created", details={"id": account.id},
        ))
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "An account already uses that email address.") from exc
    return account_view(account)


@router.patch("/console/accounts/{account_id}/enabled")
def set_enabled(account_id: int, enabled: bool, db: DB, user: Admin):
    account = db.get(Account, account_id, with_for_update=True)
    if account is None or account.role == "admin":
        raise HTTPException(404, "Account not found.")
    account.enabled = enabled
    if not enabled:
        db.execute(delete(LoginSession).where(LoginSession.account_id == account_id))
    db.add(Audit(account_id=user.id, action="account.access_changed", details={"id": account_id, "enabled": enabled}))
    db.commit()
    return {**account_view(account), "enabled": account.enabled}
