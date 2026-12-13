import csv
from io import StringIO
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased

from .models import Account, Audit, Product, ProductVersion, Review, Store, iso
from .schemas import ActiveInput, Category, PhotoType, ProductInput, ReviewInput, Text120, Text160
from .security import APIStore, DB, Admin, Reviewer, User, store_for_user
from .storage import discard_image, read_image, save_image, serve_image

router = APIRouter()
PAGE_SIZE = 20
CSV_IMPORT_COLUMNS = ("external_id", "name", "category", "photo_type", "image_file")
Status = Literal["pending", "published", "rejected"]
Latest = aliased(ProductVersion)
Published = aliased(ProductVersion)


def product_query(latest_only=True):
    latest_id = select(func.max(ProductVersion.id)).where(
        ProductVersion.product_id == Product.id
    ).correlate(Product).scalar_subquery()
    approved_id = select(func.max(ProductVersion.id)).where(
        ProductVersion.product_id == Product.id, ProductVersion.status == "published"
    ).correlate(Product).scalar_subquery()
    submission = Latest.product_id == Product.id
    if latest_only:
        submission = and_(submission, Latest.id == latest_id)
    return select(Product, Latest, Published, Store, Review).select_from(Product).join(
        Store, Store.id == Product.store_id
    ).join(Latest, submission).outerjoin(
        Published, and_(Published.product_id == Product.id, Published.id == approved_id)
    ).outerjoin(Review, Review.version_id == Latest.id)


def version_view(version):
    return {
        "version_id": version.id, "name": version.name, "category": version.category,
        "photo_type": version.photo_type, "status": version.status, "created_at": iso(version.created_at),
        "image_url": f"/api/console/product-versions/{version.id}/image",
    }


def product_view(row):
    product, latest, published, store, review = row
    return {
        "id": product.id, "external_id": product.external_id, "active": product.active,
        "is_published": published is not None, "published_version_id": published.id if published else None,
        "store_id": store.id, "store_name": store.name, "store_url": store.url,
        "reject_note": review.note if review and review.decision == "rejected" else None,
        **version_view(latest),
    }


def filtered_products(store_id, search, status, active, category):
    query = product_query().where(Store.archived_at.is_(None))
    if store_id is not None:
        query = query.where(Product.store_id == store_id)
    if search:
        query = query.where(or_(*(
            field.contains(search.strip(), autoescape=True) for field in (Latest.name, Product.external_id, Store.name)
        )))
    if status:
        query = query.where(Latest.status == status)
    if active is not None:
        query = query.where(Product.active.is_(active))
    if category:
        query = query.where(Latest.category == category)
    return query


def product_list(db, page, store_id, search, status, active, category):
    query = filtered_products(store_id, search, status, active, category)
    return {
        "items": [product_view(row) for row in db.execute(
            query.order_by(Latest.id.desc()).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE)
        )],
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
        "page": page, "page_size": PAGE_SIZE,
    }


@router.get("/console/products")
def products(
    db: DB, user: User, store_id: int | None = None, search: str = Query("", max_length=160),
    status: Status | None = None, active: bool | None = None, category: Category | None = None,
    page: int = Query(1, ge=1, le=100_000),
):
    if user.role == "store":
        if store_id is None:
            raise HTTPException(422, "Choose a store.")
        store_for_user(db, user, store_id)
    elif user.role != "admin":
        raise HTTPException(403, "Catalog access requires a store or admin account.")
    return product_list(db, page, store_id, search, status, active, category)


def submit_product(db, store_id, data, image, actor_id):
    store = db.get(Store, store_id, populate_existing=True, with_for_update=True)
    if store is not None and store.archived_at is not None:
        raise HTTPException(403, "The store is archived.")
    if store is None or not store.enabled:
        raise HTTPException(403, "The store is paused.")
    product = db.scalar(select(Product).where(
        Product.store_id == store_id, Product.external_id == data.external_id
    ).with_for_update())
    if product is None:
        product = Product(store_id=store_id, external_id=data.external_id)
        db.add(product)
        db.flush()
    elif db.scalar(select(ProductVersion.id).where(
        ProductVersion.product_id == product.id, ProductVersion.status == "pending"
    ).limit(1)):
        raise HTTPException(409, "This product already has a submission awaiting review.")

    relative = save_image(image, "products")
    try:
        version = ProductVersion(
            product_id=product.id, name=data.name, category=data.category, photo_type=data.photo_type,
            image_path=relative,
        )
        db.add(version)
        db.flush()
        db.add(Audit(
            account_id=actor_id, store_id=store_id, action="product.submitted", details={"version_id": version.id},
        ))
        db.flush()
    except Exception:
        discard_image(relative)
        raise
    db.commit()
    return product_view(db.execute(product_query().where(Product.id == product.id)).one())


@router.post("/console/stores/{store_id}/products", status_code=201)
def portal_submit(
    store_id: int, db: DB, user: User, external_id: Annotated[Text120, Form()],
    name: Annotated[Text160, Form()], category: Annotated[Category, Form()],
    photo_type: Annotated[PhotoType, Form()], image: UploadFile = File(),
):
    store_for_user(db, user, store_id)
    data = ProductInput(external_id=external_id, name=name, category=category, photo_type=photo_type)
    return submit_product(db, store_id, data, read_image(image.file), user.id)


@router.post("/v1/products", status_code=201)
def api_submit(
    store: APIStore, db: DB, external_id: Annotated[Text120, Form()], name: Annotated[Text160, Form()],
    category: Annotated[Category, Form()], photo_type: Annotated[PhotoType, Form()], image: UploadFile = File(),
):
    data = ProductInput(external_id=external_id, name=name, category=category, photo_type=photo_type)
    view = submit_product(db, store.id, data, read_image(image.file), None)
    return {key: value for key, value in view.items() if key != "image_url"}


@router.get("/v1/products/{external_id}")
def api_product(external_id: str, store: APIStore, db: DB):
    row = db.execute(product_query().where(Product.store_id == store.id, Product.external_id == external_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Product not found.")
    return {key: value for key, value in product_view(row).items() if key != "image_url"}


@router.get("/console/product-versions/{version_id}/image")
def product_image(version_id: int, db: DB, user: User):
    version = db.get(ProductVersion, version_id)
    if version is None:
        raise HTTPException(404, "Image not found.")
    product = db.get(Product, version.product_id)
    if user.role == "reviewer":
        if db.get(Store, product.store_id).archived_at is not None:
            raise HTTPException(404, "Image not found.")
    else:
        store_for_user(db, user, product.store_id)
    return serve_image(version.image_path)


@router.post("/console/products/activate")
def set_active(data: ActiveInput, db: DB, user: Admin):
    products = list(db.scalars(select(Product).join(Store).where(
        Product.id.in_(data.ids), Store.archived_at.is_(None),
    ).order_by(Product.id).with_for_update()))
    if len(products) != len(set(data.ids)):
        raise HTTPException(404, "A selected product was not found.")
    approved = set(db.scalars(select(ProductVersion.product_id).where(
        ProductVersion.product_id.in_(data.ids), ProductVersion.status == "published"
    )))
    if data.active and any(product.id not in approved for product in products):
        raise HTTPException(409, "Only published products can be activated.")
    for product in products:
        product.active = data.active
    db.add(Audit(
        account_id=user.id, action="products.activation_changed", details={"ids": data.ids, "active": data.active},
    ))
    db.commit()
    return {"updated": len(products)}


@router.get("/console/reviews")
def review_queue(
    db: DB, user: Reviewer, page: int = Query(1, ge=1, le=100_000),
    status: Status = "pending",
):
    query = product_query(latest_only=False).where(Store.archived_at.is_(None), Latest.status == status)
    return {
        "items": [product_view(row) for row in db.execute(query.order_by(
            Latest.id.asc() if status == "pending" else Latest.id.desc()
        ).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE))],
        "total": db.scalar(select(func.count()).select_from(query.subquery())),
        "page": page, "page_size": PAGE_SIZE,
    }


@router.get("/console/reviews/{version_id}")
def review_details(version_id: int, db: DB, user: Reviewer):
    version = db.get(ProductVersion, version_id)
    if version is None:
        raise HTTPException(404, "Submission not found.")
    product = db.get(Product, version.product_id)
    store = db.get(Store, product.store_id)
    if user.role == "reviewer" and store.archived_at is not None:
        raise HTTPException(404, "Submission not found.")
    prior = db.execute(select(ProductVersion, Review, Account.name).join(
        Review, Review.version_id == ProductVersion.id
    ).join(Account, Account.id == Review.reviewer_id).where(
        ProductVersion.product_id == product.id
    ).order_by(Review.id.desc())).all()
    return {
        **version_view(version), "external_id": product.external_id, "store_name": store.name,
        "decisions": [
            {"version_id": item.id, "decision": review.decision, "reviewer": name, "note": review.note,
             "time": iso(review.created_at)} for item, review, name in prior
        ],
    }


@router.post("/console/reviews/{version_id}")
def decide(version_id: int, data: ReviewInput, db: DB, user: Reviewer):
    version = db.get(ProductVersion, version_id)
    if version is None:
        raise HTTPException(404, "Submission not found.")
    product = db.get(Product, version.product_id)
    if db.get(Store, product.store_id, with_for_update=True).archived_at is not None:
        raise HTTPException(409, "Restore this store before reviewing its products.")
    db.refresh(product, with_for_update=True)
    db.refresh(version, with_for_update=True)
    if version.status != "pending":
        raise HTTPException(409, "This submission has already been reviewed.")
    if data.decision == "rejected" and not data.note:
        raise HTTPException(422, "A rejection note is required.")
    if data.decision == "published":
        approved = db.scalar(select(ProductVersion.id).where(
            ProductVersion.product_id == product.id, ProductVersion.status == "published"
        ).limit(1))
        if approved is None:
            product.active = True
    version.status = data.decision
    db.add(Review(version_id=version.id, reviewer_id=user.id, decision=data.decision, note=data.note))
    db.add(Audit(
        account_id=user.id, store_id=product.store_id, action=f"review.{data.decision}", details={"version_id": version.id},
    ))
    db.commit()
    return review_details(version_id, db, user)


def csv_cell(value):
    value = str(value or "")
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


@router.get("/console/products/export")
def export_products(
    db: DB, user: Admin, store_id: int | None = None, search: str = Query("", max_length=160),
    status: Status | None = None, active: bool | None = None, category: Category | None = None,
):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow((*CSV_IMPORT_COLUMNS, "store_name", "store_url", "review_status", "published", "active"))
    for row in db.execute(filtered_products(store_id, search, status, active, category).order_by(Product.id)):
        view = product_view(row)
        writer.writerow([csv_cell(value) for value in (
            view["external_id"], view["name"], view["category"], view["photo_type"], row[1].image_path.rsplit("/", 1)[-1],
            view["store_name"], view["store_url"], view["status"], str(view["is_published"]), str(view["active"]),
        )])
    return Response("\ufeff" + output.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="products.csv"'
    })


@router.post("/console/products/import")
def import_products(
    db: DB, user: Admin, store_id: Annotated[int, Form()], csv_file: UploadFile = File(),
    images: list[UploadFile] = File(default_factory=list), preview: Annotated[bool, Form()] = True,
):
    store = db.get(Store, store_id)
    if store is None or not store.enabled or store.archived_at is not None:
        raise HTTPException(422, "Select an enabled store.")
    try:
        raw = csv_file.file.read(262_145)
        if len(raw) > 262_144:
            raise HTTPException(413, "CSV files must be 256 KB or smaller.")
        reader = csv.DictReader(StringIO(raw.decode("utf-8-sig")), strict=True)
        if not reader.fieldnames or not set(CSV_IMPORT_COLUMNS).issubset(reader.fieldnames):
            raise HTTPException(422, "CSV columns must include " + ", ".join(CSV_IMPORT_COLUMNS) + ".")
        rows = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise HTTPException(422, "Use a valid UTF-8 CSV file.") from exc
    if not 1 <= len(rows) <= 100:
        raise HTTPException(422, "Upload between 1 and 100 rows at a time.")
    by_name = {file.filename: file for file in images}
    if len(by_name) != len(images):
        raise HTTPException(422, "Uploaded image filenames must be unique.")
    results, seen = [], set()
    for number, row in enumerate(rows, 2):
        try:
            data = ProductInput(**{name: row.get(name) for name in CSV_IMPORT_COLUMNS[:-1]})
            identifier = data.external_id
            if identifier in seen:
                raise HTTPException(422, "Product ID appears more than once in this file.")
            seen.add(identifier)
            file = by_name.get((row.get("image_file") or "").strip())
            if file is None:
                raise HTTPException(422, "Attach the image named in image_file.")
            file.file.seek(0)
            image = read_image(file.file)
            if preview:
                pending = db.scalar(select(ProductVersion.id).join(Product).where(
                    Product.store_id == store_id, Product.external_id == data.external_id,
                    ProductVersion.status == "pending",
                ).limit(1))
                if pending is not None:
                    raise HTTPException(409, "This product already has a submission awaiting review.")
            else:
                submit_product(db, store_id, data, image, user.id)
            results.append({"row": number, "external_id": data.external_id, "ok": True})
        except (HTTPException, ValidationError) as exc:
            db.rollback()
            error = exc.detail if isinstance(exc, HTTPException) else "; ".join(
                f"{item['loc'][0]} {item['msg']}" for item in exc.errors()
            )
            results.append({"row": number, "external_id": row.get("external_id"), "ok": False, "error": error})
    return {"preview": preview, "rows": results}
