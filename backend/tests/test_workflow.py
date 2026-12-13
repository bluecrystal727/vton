import asyncio
import os
import sys
import tempfile
import unittest
import warnings
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import SAWarning
from sqlalchemy.schema import CreateTable

workspace = tempfile.TemporaryDirectory(prefix="fitting-room-test-")
root = Path(workspace.name)
os.environ["DATABASE_URL"] = os.getenv("VTON_TEST_DATABASE_URL", f"sqlite:///{(root / 'test.sqlite').as_posix()}")
os.environ["IMAGE_ROOT"] = str(root / "images")
os.environ["INFERENCE_MODE"] = "preview"
os.environ["PUBLIC_ORIGIN"] = "http://testserver"

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.main import app
from app.models import AccessPeriod, Account, Base, Job, SessionLocal, engine, utc_now
from app.security import password_hash
from app.worker import process_one


def photo(color="blue"):
    stream = BytesIO()
    Image.new("RGB", (80, 120), color).save(stream, "PNG")
    return ("photo.png", stream.getvalue(), "image/png")


def assert_response(test, response, status=200):
    test.assertEqual(response.status_code, status, response.text[:900])
    return response.json()


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        warning_scope = warnings.catch_warnings()
        warning_scope.__enter__()
        cls.addClassCleanup(warning_scope.__exit__, None, None, None)
        warnings.simplefilter("error", SAWarning)
        Base.metadata.create_all(engine)
        with SessionLocal.begin() as db:
            db.add(Account(
                name="Test Admin", email="admin@example.lan", role="admin",
                password_hash=password_hash("Example strong password"),
            ))

    @classmethod
    def tearDownClass(cls):
        engine.dispose()
        workspace.cleanup()

    def client(self, address="127.0.0.1"):
        client = TestClient(app, client=(address, 50000), headers={"Origin": "http://testserver"})
        self.addCleanup(client.close)
        return client

    def login(self, email, password="Example strong password"):
        client = self.client()
        assert_response(self, client.post("/api/auth/login", json={"email": email, "password": password}))
        return client

    def store(self, admin, name):
        store = assert_response(self, admin.post("/api/console/stores", json={
            "name": name, "url": "https://shop.example", "allowed_ips": ["127.0.0.1"],
        }), 201)
        store_id = store["id"]
        self.assertEqual(admin.post(f"/api/console/stores/{store_id}/keys").status_code, 422)
        assert_response(self, admin.post(f"/api/console/stores/{store_id}/periods", json={
            "start_date": utc_now().date().isoformat(), "months": 1,
        }), 201)
        key = assert_response(self, admin.post(f"/api/console/stores/{store_id}/keys"), 201)
        assert_response(self, admin.post("/api/console/accounts", json={
            "email": name.lower() + "@example.lan", "name": name, "role": "store",
            "store_id": store_id, "password": "Example strong password",
        }), 201)
        return store_id, key

    def test_mysql_schema_compiles(self):
        for table in Base.metadata.sorted_tables:
            self.assertIn("CREATE TABLE", str(CreateTable(table).compile(dialect=mysql.dialect())))

    def test_review_try_on_access_and_monthly_images(self):
        admin = self.login("admin@example.lan")
        a, key = self.store(admin, "North")
        b, other_key = self.store(admin, "South")
        assert_response(self, admin.post("/api/console/accounts", json={
            "email": "review@example.lan", "name": "Reviewer", "role": "reviewer",
            "password": "Example strong password",
        }), 201)
        reviewer, north, south = [self.login(email) for email in (
            "review@example.lan", "north@example.lan", "south@example.lan"
        )]
        store_api = self.client()
        auth = {"Authorization": "Bearer " + key["secret"]}
        other_auth = {"Authorization": "Bearer " + other_key["secret"]}
        product_data = {"external_id": "TS-1", "name": "Shirt", "category": "tops", "photo_type": "flat-lay"}

        with patch("app.storage.utc_now", return_value=datetime(2026, 1, 31, 23, 59)):
            old = assert_response(self, north.post(f"/api/console/stores/{a}/products", data=product_data, files={
                "image": photo(),
            }), 201)
        self.assertEqual(south.get(old["image_url"]).status_code, 404)
        self.assertEqual(north.get(old["image_url"]).status_code, 200)
        self.assertEqual(north.get(f"/api/console/products?store_id={b}").status_code, 404)
        self.assertEqual(north.get("/api/console/stores").status_code, 403)
        self.assertEqual(north.get("/api/console/reviews").status_code, 403)
        self.assertEqual(reviewer.get("/api/console/history").status_code, 403)
        self.assertEqual(self.client("127.0.0.2").get("/api/v1/products/TS-1", headers=auth).status_code, 403)

        args = {"data": {"product_id": "TS-1", "shopper_id": "shopper-1"}, "files": {"photo": photo("white")}}
        self.assertEqual(store_api.post("/api/v1/try-ons", headers=auth, **args).status_code, 404)
        assert_response(self, reviewer.post(f"/api/console/reviews/{old['version_id']}", json={"decision": "published"}))

        with patch("app.storage.utc_now", return_value=datetime(2026, 2, 1)):
            headers = {**auth, "Idempotency-Key": "checkout-1"}
            job = assert_response(self, store_api.post("/api/v1/try-ons", headers=headers, **args), 202)
            duplicate = assert_response(self, store_api.post("/api/v1/try-ons", headers=headers, **args), 202)
            self.assertEqual(job["id"], duplicate["id"])
            self.assertEqual(store_api.post("/api/v1/try-ons", headers=headers, data={
                "product_id": "TS-1", "shopper_id": "another-shopper",
            }, files=args["files"]).status_code, 409)
            self.assertTrue(process_one())

        with patch("app.storage.utc_now", return_value=datetime(2026, 2, 2)):
            new = assert_response(self, north.post(f"/api/console/stores/{a}/products", data={
                **product_data, "name": "New shirt",
            }, files={"image": photo("red")}), 201)
        self.assertEqual(new["published_version_id"], old["version_id"])
        self.assertEqual(reviewer.post(f"/api/console/reviews/{new['version_id']}", json={"decision": "rejected"}).status_code, 422)
        assert_response(self, reviewer.post(f"/api/console/reviews/{new['version_id']}", json={
            "decision": "rejected", "note": "Use a clearer image.",
        }))
        catalog = assert_response(self, north.get(f"/api/console/products?store_id={a}"))
        self.assertEqual(catalog["items"][0]["reject_note"], "Use a clearer image.")
        self.assertTrue(catalog["items"][0]["active"])
        published_reviews = assert_response(self, reviewer.get("/api/console/reviews?status=published"))
        self.assertEqual(published_reviews["items"][0]["version_id"], old["version_id"])

        record = assert_response(self, north.get(f"/api/console/history/{job['id']}"))
        self.assertEqual(record["status"], "succeeded")
        self.assertEqual(record["product_name"], "Shirt")
        self.assertEqual(north.get(record["garment_url"]).content, north.get(old["image_url"]).content)
        self.assertEqual(store_api.get(f"/api/v1/try-ons/{job['id']}", headers=other_auth).status_code, 404)
        self.assertEqual(south.get(record["result_url"]).status_code, 404)
        self.assertEqual(store_api.get(f"/api/v1/try-ons/{job['id']}/result", headers=auth).status_code, 200)
        with SessionLocal() as db:
            stored = db.get(Job, job["id"])
            self.assertTrue(stored.person_path.startswith("shoppers/2026/02/"))
            self.assertTrue(stored.result_path.startswith("results/2026/02/"))
        self.assertEqual(len(list((root / "images/products/2026/01").glob("*.jpg"))), 1)
        self.assertEqual(len(list((root / "images/products/2026/02").glob("*.jpg"))), 1)

        csv_file = b"external_id,name,category,photo_type,image_file\nB-1,Skirt,bottoms,flat-lay,photo.png\nB-2,Bad,bottoms,flat-lay,missing.jpg\n"
        for preview in ("true", "false"):
            imported = assert_response(self, admin.post("/api/console/products/import", data={
                "store_id": b, "preview": preview,
            }, files=[("csv_file", ("products.csv", csv_file, "text/csv")), ("images", photo())]))
            self.assertEqual([row["ok"] for row in imported["rows"]], [True, False])
        self.assertIn("B-1", admin.get(f"/api/console/products/export?store_id={b}").text)
        dashboard = assert_response(self, admin.get("/api/console/dashboard"))
        self.assertEqual(dashboard["products"], 2)
        self.assertEqual(dashboard["active_products"], 1)
        self.assertEqual(dashboard["by_store"][0]["shoppers"], 1)

        archive_url = f"/api/console/stores/{a}/archived"
        self.assertEqual(north.patch(archive_url + "?archived=true").status_code, 403)
        archived = assert_response(self, admin.patch(archive_url + "?archived=true"))
        self.assertIsNotNone(archived["archived_at"])
        self.assertEqual(assert_response(self, admin.patch(archive_url + "?archived=true")), archived)
        for state, expected in (("current", {b}), ("archived", {a}), ("all", {a, b})):
            stores = assert_response(self, admin.get(f"/api/console/stores?state={state}"))
            self.assertEqual({store["id"] for store in stores}, expected)
        dashboard = assert_response(self, admin.get("/api/console/dashboard"))
        self.assertEqual((dashboard["stores"], dashboard["products"], dashboard["active_products"]), (1, 1, 0))
        self.assertEqual(assert_response(self, admin.get(f"/api/console/products?store_id={a}"))["total"], 0)
        self.assertEqual(assert_response(self, reviewer.get("/api/console/reviews?status=published"))["total"], 0)
        self.assertEqual(assert_response(self, north.get("/api/auth/me"))["stores"], [])
        self.assertEqual(north.get(record["result_url"]).status_code, 404)
        self.assertEqual(store_api.get("/api/v1/products/TS-1", headers=auth).status_code, 403)
        history = assert_response(self, admin.get(f"/api/console/history?store_id={a}"))
        self.assertEqual([item["id"] for item in history["items"]], [job["id"]])
        self.assertEqual(admin.get(record["result_url"]).status_code, 200)

        restored = assert_response(self, admin.patch(archive_url + "?archived=false"))
        self.assertIsNone(restored["archived_at"])
        self.assertEqual(store_api.get("/api/v1/products/TS-1", headers=auth).status_code, 200)
        self.assertEqual(north.get(record["result_url"]).status_code, 200)

        with SessionLocal.begin() as db:
            period = db.scalar(select(AccessPeriod).where(AccessPeriod.store_id == a))
            period.starts_at = utc_now() - timedelta(days=5)
            period.ends_at = utc_now() - timedelta(days=1)
        self.assertEqual(store_api.get("/api/v1/products/TS-1", headers=auth).status_code, 403)
        assert_response(self, admin.post(f"/api/console/stores/{a}/keys/{key['id']}/revoke"))
        self.assertEqual(store_api.get("/api/v1/products/TS-1", headers=auth).status_code, 401)
        self.assertEqual(north.get(record["result_url"]).status_code, 200)


if __name__ == "__main__":
    unittest.main()
