from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from . import accounts, jobs, products, stores
from .config import MAX_UPLOAD_BYTES, PUBLIC_ORIGIN
from .security import DB

app = FastAPI(
    title="Fitting Room LAN API", version="1.0.0",
    docs_url=None, openapi_url="/api/openapi.json", redoc_url=None,
)


@app.middleware("http")
async def request_boundaries(request: Request, call_next):
    path = request.url.path
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and path.startswith(("/api/auth/", "/api/console/")):
        if request.headers.get("origin") != PUBLIC_ORIGIN:
            return JSONResponse({"detail": "Open the console using its configured URL."}, status_code=403)
    if request.headers.get("content-length"):
        try:
            length = int(request.headers["content-length"])
        except ValueError:
            return JSONResponse({"detail": "Invalid content length."}, status_code=400)
        if length < 0 or length > MAX_UPLOAD_BYTES:
            return JSONResponse({"detail": "Uploads must be 64 MB or smaller in total."}, status_code=413)
    response = await call_next(request)
    if path.startswith(("/api/auth/", "/api/console/", "/api/v1/")):
        response.headers.setdefault("Cache-Control", "private, no-store")
    return response


@app.get("/api/health")
def health(db: DB):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.get("/api/try-on-test.html", include_in_schema=False)
def try_on_test_page():
    path = Path(__file__).with_name("try-on-test.html")
    return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-store"})


for routes in (accounts.router, stores.router, products.router, jobs.router):
    app.include_router(routes, prefix="/api")
