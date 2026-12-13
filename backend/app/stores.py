import calendar
import secrets
from datetime import datetime, time, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import distinct, func, select

from .config import INFERENCE_MODE, INFERENCE_VERSION
from .models import AccessPeriod, ApiKey, Audit, Job, Product, ProductVersion, Store, iso, utc_now
from .schemas import PeriodInput, StoreInput, TestStoreInput
from .security import DB, Admin, client_ip, digest

router = APIRouter(prefix="/console")


def store_view(store, coverage=None):
    return {
        "id": store.id, "name": store.name, "url": store.url, "contact_number": store.contact_number,
        "allowed_ips": store.allowed_ips, "enabled": store.enabled, "created_at": iso(store.created_at),
        "access_ends_at": iso(coverage), "archived_at": iso(store.archived_at),
    }


def current_coverage(periods, now):
    end = None
    for period in periods:
        if period.ends_at <= now:
            continue
        if end is None and period.starts_at <= now:
            end = period.ends_at
        elif end is not None and period.starts_at <= end:
            end = max(period.ends_at, end)
        else:
            break
    return end


def period_map(db):
    periods = {}
    for period in db.scalars(select(AccessPeriod).where(AccessPeriod.ends_at > utc_now()).order_by(
        AccessPeriod.store_id, AccessPeriod.starts_at, AccessPeriod.ends_at
    )):
        periods.setdefault(period.store_id, []).append(period)
    return periods


def key_view(key):
    return {"id": key.id, "prefix": key.prefix, "created_at": iso(key.created_at), "revoked_at": iso(key.revoked_at)}


@router.get("/stores")
def stores(db: DB, user: Admin, state: Literal["current", "archived", "all"] = "current"):
    periods = period_map(db)
    now = utc_now()
    query = select(Store).order_by(Store.name, Store.id)
    if state == "current":
        query = query.where(Store.archived_at.is_(None))
    elif state == "archived":
        query = query.where(Store.archived_at.is_not(None))
    return [store_view(store, current_coverage(periods.get(store.id, []), now)) for store in db.scalars(query)]


@router.get("/stores/{store_id}")
def store_details(store_id: int, db: DB, user: Admin):
    store = db.get(Store, store_id)
    if store is None:
        raise HTTPException(404, "Store not found.")
    periods = list(db.scalars(select(AccessPeriod).where(AccessPeriod.store_id == store_id).order_by(
        AccessPeriod.starts_at, AccessPeriod.ends_at
    )))
    keys = list(db.scalars(select(ApiKey).where(ApiKey.store_id == store_id).order_by(ApiKey.id.desc())))
    return {
        **store_view(store, current_coverage(periods, utc_now())),
        "periods": [
            {"id": period.id, "starts_at": iso(period.starts_at), "ends_at": iso(period.ends_at)}
            for period in reversed(periods)
        ],
        "keys": [key_view(key) for key in keys],
    }


def record_store(db, data, account_id):
    store = Store(**data.model_dump(mode="json"))
    db.add(store)
    db.flush()
    db.add(Audit(account_id=account_id, store_id=store.id, action="store.created"))
    return store


@router.post("/stores", status_code=201)
def create_store(data: StoreInput, db: DB, user: Admin):
    store = record_store(db, data, user.id)
    db.commit()
    return store_view(store)


def lock_store(db, store_id, *, allow_archived=False):
    store = db.get(Store, store_id, populate_existing=True, with_for_update=True)
    if store is None:
        raise HTTPException(404, "Store not found.")
    if store.archived_at is not None and not allow_archived:
        raise HTTPException(409, "Restore this store before making changes.")
    return store


@router.patch("/stores/{store_id}/archived")
def set_archived(store_id: int, archived: bool, db: DB, user: Admin):
    store = lock_store(db, store_id, allow_archived=True)
    if archived != (store.archived_at is not None):
        store.archived_at = utc_now() if archived else None
        action = "store.archived" if archived else "store.restored"
        db.add(Audit(account_id=user.id, store_id=store_id, action=action))
        db.commit()
    return {"archived_at": iso(store.archived_at)}


@router.put("/stores/{store_id}")
def update_store(store_id: int, data: StoreInput, db: DB, user: Admin):
    store = lock_store(db, store_id)
    for name, value in data.model_dump(mode="json").items():
        setattr(store, name, value)
    db.add(Audit(account_id=user.id, store_id=store.id, action="store.updated"))
    db.commit()
    return store_details(store_id, db, user)


def record_period(db, store_id, data, account_id):
    start = datetime.combine(data.start_date, time.min)
    if start.year > 2099:
        raise HTTPException(422, "Choose an access start date before 2100.")
    year, month = divmod(start.year * 12 + start.month - 1 + data.months, 12)
    end = start.replace(year=year, month=month + 1, day=min(start.day, calendar.monthrange(year, month + 1)[1]))
    if end <= utc_now():
        raise HTTPException(422, "The access period must end in the future.")
    overlapping = db.scalar(select(AccessPeriod.id).where(
        AccessPeriod.store_id == store_id, AccessPeriod.starts_at < end, AccessPeriod.ends_at > start
    ).limit(1))
    if overlapping is not None:
        raise HTTPException(409, "This period overlaps an existing term. Start on or after its end date.")
    period = AccessPeriod(store_id=store_id, starts_at=start, ends_at=end)
    db.add(period)
    db.flush()
    db.add(Audit(account_id=account_id, store_id=store_id, action="access.created", details={"id": period.id}))
    return period


@router.post("/stores/{store_id}/periods", status_code=201)
def add_period(store_id: int, data: PeriodInput, db: DB, user: Admin):
    lock_store(db, store_id)
    period = record_period(db, store_id, data, user.id)
    db.commit()
    return {"id": period.id, "starts_at": iso(period.starts_at), "ends_at": iso(period.ends_at)}


def record_key(db, store, account_id):
    if not store.allowed_ips or db.scalar(select(AccessPeriod.id).where(
        AccessPeriod.store_id == store.id, AccessPeriod.ends_at > utc_now()
    ).limit(1)) is None:
        raise HTTPException(422, "Add an allowed IP and a current or future paid period before issuing a key.")
    secret = "vton_" + secrets.token_urlsafe(32)
    key = ApiKey(store_id=store.id, prefix=secret[:13], secret_hash=digest(secret))
    db.add(key)
    db.flush()
    db.add(Audit(account_id=account_id, store_id=store.id, action="key.issued", details={"id": key.id}))
    return {**key_view(key), "secret": secret}


@router.post("/stores/{store_id}/keys", status_code=201)
def issue_key(store_id: int, db: DB, user: Admin):
    store = lock_store(db, store_id)
    key = record_key(db, store, user.id)
    db.commit()
    return key


@router.get("/try-on-test")
def try_on_test_context(request: Request, user: Admin):
    address = client_ip(request)
    return {"source_ip": str(address) if address is not None else None,
            "inference_mode": INFERENCE_MODE, "inference_version": INFERENCE_VERSION}


@router.post("/try-on-test/stores", status_code=201)
def create_test_store(data: TestStoreInput, db: DB, user: Admin):
    if not data.store.enabled or not data.store.allowed_ips:
        raise HTTPException(422, "An enabled test store needs at least one allowed IP address.")
    store = record_store(db, data.store, user.id)
    period = record_period(db, store.id, data.period, user.id)
    key = record_key(db, store, user.id)
    db.commit()
    return {"store": store_view(store), "starts_at": iso(period.starts_at),
            "ends_at": iso(period.ends_at), "key": key}


@router.post("/stores/{store_id}/keys/{key_id}/revoke")
def revoke_key(store_id: int, key_id: int, db: DB, user: Admin):
    key = db.get(ApiKey, key_id, with_for_update=True)
    if key is None or key.store_id != store_id:
        raise HTTPException(404, "API key not found.")
    if key.revoked_at is None:
        key.revoked_at = utc_now()
        db.add(Audit(account_id=user.id, store_id=store_id, action="key.revoked", details={"id": key.id}))
        db.commit()
    return key_view(key)


@router.get("/dashboard")
def dashboard(db: DB, user: Admin, days: int = 30):
    if days not in (7, 30, 90, 0):
        raise HTTPException(422, "Choose 7, 30, 90, or all days.")
    now = utc_now()
    store_list = list(db.scalars(select(Store).where(Store.archived_at.is_(None)).order_by(Store.name, Store.id)))
    periods = period_map(db)
    active_counts = dict(db.execute(select(Product.store_id, func.count()).join(Store).where(
        Store.archived_at.is_(None), Product.active.is_(True),
        select(ProductVersion.id).where(
            ProductVersion.product_id == Product.id, ProductVersion.status == "published"
        ).exists(),
    ).group_by(Product.store_id)).all())
    users_query = select(Job.store_id, func.count(distinct(Job.shopper_id))).group_by(Job.store_id)
    if days:
        users_query = users_query.where(Job.created_at >= now - timedelta(days=days))
    shoppers = dict(db.execute(users_query).all())
    by_store = []
    expiring = []
    for store in store_list:
        end = current_coverage(periods.get(store.id, []), now)
        by_store.append({
            **store_view(store, end), "active_products": active_counts.get(store.id, 0),
            "shoppers": shoppers.get(store.id, 0),
        })
        if store.enabled and end and end <= now + timedelta(days=3):
            expiring.append({"id": store.id, "name": store.name, "ends_at": iso(end)})
    expiring.sort(key=lambda row: row["ends_at"])
    return {
        "products": db.scalar(select(func.count()).select_from(Product).join(Store).where(Store.archived_at.is_(None))),
        "active_products": sum(active_counts.values()),
        "stores": len(store_list),
        "pending": db.scalar(select(func.count()).select_from(ProductVersion).join(Product).join(Store).where(
            Store.archived_at.is_(None), ProductVersion.status == "pending"
        )),
        "by_store": by_store, "expiring": expiring,
    }
