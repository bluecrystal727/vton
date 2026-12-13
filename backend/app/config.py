import json
import os
from pathlib import Path

from sqlalchemy import URL


def database_url():
    if url := os.getenv("DATABASE_URL"):
        return url
    return URL.create(
        "mysql+pymysql",
        username=os.getenv("MYSQL_USER", "vton"),
        password=os.getenv("MYSQL_PASSWORD"),
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DATABASE", "vton"),
        query={"charset": "utf8mb4"},
    )


IMAGE_ROOT = Path(os.getenv("IMAGE_ROOT", "./data")).resolve()
PUBLIC_ORIGIN = os.getenv("PUBLIC_ORIGIN", "http://localhost:3000").rstrip("/")
SECURE_COOKIE = PUBLIC_ORIGIN.startswith("https://")
COOKIE_NAME = "fitting_room_session"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_ACTIVE_JOBS = 10
INFERENCE_MODE = os.getenv("INFERENCE_MODE", "disabled")
INFERENCE_TIMEOUT = int(os.getenv("INFERENCE_TIMEOUT", "180"))
INFERENCE_VERSION = os.getenv("INFERENCE_VERSION") or INFERENCE_MODE
INFERENCE_COMMAND = json.loads(os.getenv("INFERENCE_COMMAND", "[]"))

if INFERENCE_MODE not in {"disabled", "preview", "command"}:
    raise ValueError("INFERENCE_MODE must be disabled, preview, or command")
if INFERENCE_MODE == "command" and (
    not isinstance(INFERENCE_COMMAND, list)
    or not INFERENCE_COMMAND
    or not all(isinstance(arg, str) and arg for arg in INFERENCE_COMMAND)
):
    raise ValueError("INFERENCE_COMMAND must be a JSON array of command arguments")
if INFERENCE_TIMEOUT < 1:
    raise ValueError("INFERENCE_TIMEOUT must be positive")
