import hashlib
import json
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, File, Form, Header, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import func, select

from .config import INFERENCE_MODE, MAX_ACTIVE_JOBS, MAX_IMAGE_BYTES
from .models import Job, Product, ProductVersion, Store, iso, utc_now
from .schemas import Text120, TryOnInput
from .security import APIStore, DB, User, active_period, store_for_user
from .storage import discard_image, read_image, save_image, serve_image

router = APIRouter()
PAGE_SIZE = 20
JobStatus = Literal["queued", "processing", "succeeded", "failed"]


def job_view(job, version, product, store, console=False):
    return {
        "id": job.id, "status": job.status, "error": job.error, "product_id": product.external_id,
        "product_name": version.name, "store_id": store.id, "store_name": store.name,
        "shopper_id": job.shopper_id, "shopper_info": job.shopper_info,
        "created_at": iso(job.created_at), "completed_at": iso(job.completed_at),
        "inference_version": job.inference_version,
        "result_url": (
            f"/api/console/history/{job.id}/images/result" if console else f"/api/v1/try-ons/{job.id}/result"
        ) if job.result_path else None,
        **({
            "person_url": f"/api/console/history/{job.id}/images/person",
            "garment_url": f"/api/console/history/{job.id}/images/garment",
        } if console else {}),
    }


def job_query():
    return select(Job, ProductVersion, Product, Store).join(
        ProductVersion, ProductVersion.id == Job.version_id
    ).join(Product, Product.id == ProductVersion.product_id).join(Store, Store.id == Job.store_id)


def find_job(db, job_id, store_id=None):
    query = job_query().where(Job.id == job_id)
    if store_id is not None:
        query = query.where(Job.store_id == store_id)
    result = db.execute(query).one_or_none()
    if result is None:
        raise HTTPException(404, "Try-on request not found.")
    return result


@router.post("/v1/try-ons", status_code=202)
def create_job(
    db: DB, store: APIStore, response: Response, product_id: Annotated[Text120, Form()],
    shopper_id: Annotated[Text120, Form()], photo: UploadFile = File(),
    shopper_info: Annotated[str, Form(max_length=2000)] = "{}",
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=150)] = None,
):
    try:
        data = TryOnInput(product_id=product_id, shopper_id=shopper_id, shopper_info=json.loads(shopper_info))
    except (ValidationError, json.JSONDecodeError) as exc:
        raise HTTPException(422, 'shopper_info must be a JSON object with display_name or reference.') from exc

    upload = photo.file.read(MAX_IMAGE_BYTES + 1)
    if len(upload) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Each image must be 8 MB or smaller.")
    metadata = json.dumps(data.model_dump(), sort_keys=True).encode()
    checksum = hashlib.sha256(metadata + b"\0" + upload).hexdigest()

    store = db.get(Store, store.id, populate_existing=True, with_for_update=True)
    if store.archived_at is not None or not store.enabled or active_period(db, store.id) is None:
        raise HTTPException(403, "Store API access is inactive or outside its paid period.")
    if idempotency_key:
        previous = db.scalar(select(Job).where(Job.store_id == store.id, Job.idempotency_key == idempotency_key))
        if previous:
            if previous.payload_hash != checksum:
                raise HTTPException(409, "This idempotency key belongs to a different submission.")
            response.headers["Location"] = f"/api/v1/try-ons/{previous.id}"
            return job_view(*find_job(db, previous.id, store.id))

    if INFERENCE_MODE == "disabled":
        raise HTTPException(503, "Image generation is unavailable.")
    published = db.execute(select(ProductVersion, Product).join(Product).where(
        Product.store_id == store.id, Product.external_id == data.product_id, Product.active.is_(True),
        ProductVersion.status == "published",
    ).order_by(ProductVersion.id.desc()).limit(1)).first()
    if published is None:
        raise HTTPException(404, "Product is not available for try-on.")
    version, product = published
    outstanding = db.scalar(select(func.count()).select_from(Job).where(
        Job.store_id == store.id, Job.status.in_(("queued", "processing")),
    ))
    if outstanding >= MAX_ACTIVE_JOBS:
        raise HTTPException(429, "This store has too many outstanding try-ons.", headers={"Retry-After": "15"})

    photo.file.seek(0)
    person_path = save_image(read_image(photo.file), "shoppers")
    job = Job(
        id=uuid4().hex, store_id=store.id, version_id=version.id, shopper_id=data.shopper_id,
        shopper_info=data.shopper_info, person_path=person_path, idempotency_key=idempotency_key,
        payload_hash=checksum, status="queued", created_at=utc_now(),
    )
    try:
        db.add(job)
        db.flush()
    except Exception:
        discard_image(person_path)
        raise
    db.commit()
    response.headers["Location"] = f"/api/v1/try-ons/{job.id}"
    response.headers["Retry-After"] = "2"
    return job_view(job, version, product, store)


@router.get("/v1/try-ons/{job_id}")
def api_job(job_id: str, store: APIStore, db: DB):
    return job_view(*find_job(db, job_id, store.id))


@router.get("/v1/try-ons/{job_id}/result")
def api_result(job_id: str, store: APIStore, db: DB):
    job, *_ = find_job(db, job_id, store.id)
    return serve_image(job.result_path, f"try-on-{job.id}.jpg")


def check_history_access(db, user, store_id):
    if user.role == "admin":
        return
    if user.role == "store" and store_id is not None:
        store_for_user(db, user, store_id)
        return
    raise HTTPException(403, "History is available to store members and admins.")


@router.get("/console/history")
def history(
    db: DB, user: User, page: int = Query(1, ge=1, le=100_000), store_id: int | None = None,
    status: JobStatus | None = None, search: str = Query("", max_length=160),
    after: date | None = None, before: date | None = None,
):
    check_history_access(db, user, store_id)
    if (before and before.year > 2099) or (after and before and after > before):
        raise HTTPException(422, "Choose a valid date range.")
    query = job_query()
    if store_id is not None:
        query = query.where(Job.store_id == store_id)
    if status:
        query = query.where(Job.status == status)
    if search:
        query = query.where(
            Job.shopper_id.contains(search, autoescape=True)
            | Product.external_id.contains(search, autoescape=True)
            | ProductVersion.name.contains(search, autoescape=True)
        )
    if after:
        query = query.where(Job.created_at >= datetime.combine(after, time.min))
    if before:
        query = query.where(Job.created_at < datetime.combine(before + timedelta(days=1), time.min))
    return {
        "items": [job_view(*row, console=True) for row in db.execute(query.order_by(
            Job.created_at.desc(), Job.id.desc()
        ).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))],
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
        "page": page, "page_size": PAGE_SIZE,
    }


@router.get("/console/history/{job_id}")
def history_detail(job_id: str, db: DB, user: User):
    job, version, product, store = find_job(db, job_id)
    check_history_access(db, user, store.id)
    return job_view(job, version, product, store, console=True)


@router.get("/console/history/{job_id}/images/{kind}")
def history_image(
    job_id: str, kind: Literal["person", "garment", "result"], db: DB, user: User, download: bool = False,
):
    job, version, _, store = find_job(db, job_id)
    check_history_access(db, user, store.id)
    relative = {"person": job.person_path, "garment": version.image_path, "result": job.result_path}[kind]
    return serve_image(relative, f"try-on-{job.id}-{kind}.jpg" if download else None)
