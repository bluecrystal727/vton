import logging
import subprocess
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import uuid4

from PIL import Image, ImageDraw, ImageOps
from sqlalchemy import and_, or_, select, update

from .config import IMAGE_ROOT, INFERENCE_COMMAND, INFERENCE_MODE, INFERENCE_TIMEOUT, INFERENCE_VERSION
from .models import Job, ProductVersion, SessionLocal, utc_now
from .storage import discard_image, image_path, read_image, save_image

log = logging.getLogger("fitting_room.worker")
MAX_ATTEMPTS = 2


@dataclass(frozen=True)
class Claim:
    job_id: str
    token: str
    attempt: int
    person_path: str
    garment_path: str
    category: str
    photo_type: str


def claim_job():
    now = utc_now()
    with SessionLocal.begin() as db:
        expired = and_(Job.status == "processing", Job.lease_until <= now)
        db.execute(update(Job).where(expired, Job.attempts >= MAX_ATTEMPTS).values(
            status="failed", error="The worker stopped before saving a result.", completed_at=now,
            lease_token=None, lease_until=None,
        ))
        row = db.execute(select(Job, ProductVersion).join(ProductVersion).where(
            or_(Job.status == "queued", expired), Job.attempts < MAX_ATTEMPTS,
        ).order_by(Job.created_at, Job.id).limit(1).with_for_update(skip_locked=True)).first()
        if row is None:
            return None
        job, garment = row
        token = uuid4().hex
        job.status = "processing"
        job.attempts += 1
        job.lease_token = token
        job.lease_until = now + timedelta(seconds=INFERENCE_TIMEOUT + 120)
        job.inference_version = INFERENCE_VERSION
        return Claim(
            job.id, token, job.attempts, job.person_path, garment.image_path, garment.category, garment.photo_type
        )


def preview_image(claim):
    canvas = Image.new("RGB", (800, 624), "#eef3fb")
    for x, path, title in ((24, claim.person_path, "Shopper"), (412, claim.garment_path, "Garment")):
        with Image.open(image_path(path)) as image:
            canvas.paste(ImageOps.contain(image, (364, 514)), (x, 62))
        ImageDraw.Draw(canvas).text((x, 34), title, fill="#152442")
    ImageDraw.Draw(canvas).text((24, 593), "PREVIEW MODE - No virtual try-on was generated", fill="#152442")
    return canvas


def generate(claim):
    if INFERENCE_MODE == "preview":
        return preview_image(claim)
    if INFERENCE_MODE != "command":
        raise RuntimeError("Inference is disabled")
    with TemporaryDirectory(prefix="render-", dir=IMAGE_ROOT) as workspace:
        output = Path(workspace) / "result.png"
        subprocess.run([
            *INFERENCE_COMMAND, "--person", str(image_path(claim.person_path)),
            "--garment", str(image_path(claim.garment_path)), "--category", claim.category,
            "--photo-type", claim.photo_type, "--output", str(output),
        ], timeout=INFERENCE_TIMEOUT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with output.open("rb") as handle:
            return read_image(handle)


def process_one():
    if INFERENCE_MODE == "disabled":
        return False
    claim = claim_job()
    if claim is None:
        return False

    relative = None
    error = None
    try:
        relative = save_image(generate(claim), "results")
    except subprocess.TimeoutExpired:
        error = "Image generation timed out."
    except Exception as exc:
        log.warning("Job %s failed during image generation (%s)", claim.job_id, type(exc).__name__)
        error = "Image generation failed. Check worker configuration and input images."

    retry = error is not None and claim.attempt < MAX_ATTEMPTS
    with SessionLocal.begin() as db:
        updated = db.execute(update(Job).where(Job.id == claim.job_id, Job.lease_token == claim.token).values(
            status="queued" if retry else ("failed" if error else "succeeded"),
            error=None if retry else error, result_path=relative, lease_token=None, lease_until=None,
            completed_at=None if retry else utc_now(),
        )).rowcount
    if not updated and relative:
        discard_image(relative)
    return True


def main(stop: Event | None = None):
    logging.basicConfig(level=logging.INFO)
    if INFERENCE_MODE == "disabled":
        log.info("Image generation is disabled.")
        return
    IMAGE_ROOT.mkdir(parents=True, exist_ok=True)
    log.info("Worker running in %s mode", INFERENCE_MODE)
    stop = stop or Event()
    while not stop.is_set():
        try:
            if not process_one():
                stop.wait(2)
        except Exception as exc:
            log.error("Worker could not process the queue (%s)", type(exc).__name__)
            stop.wait(5)


if __name__ == "__main__":
    main()
