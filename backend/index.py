import argparse
import os
from pathlib import Path
from threading import Event, Thread

import uvicorn
from dotenv import load_dotenv


def port_number(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("enter a port from 1 to 65535") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("enter a port from 1 to 65535")
    return port


def main():
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
    parser = argparse.ArgumentParser(description="Start the Fitting Room API and inference worker.")
    parser.add_argument(
        "--port", type=port_number, default=os.getenv("VTON_API_PORT", "8000"),
        help="Loopback API port. Use the same VTON_API_PORT for the frontend (default: 8000).",
    )
    arguments = parser.parse_args()

    from app import bootstrap, worker
    from app.config import IMAGE_ROOT, INFERENCE_MODE

    IMAGE_ROOT.mkdir(parents=True, exist_ok=True)
    bootstrap.main()
    stop = Event()
    inference = None
    if INFERENCE_MODE != "disabled":
        inference = Thread(target=worker.main, args=(stop,), name="try-on-worker")
        inference.start()

    try:
        uvicorn.run(
            "app.main:app", host="127.0.0.1", port=arguments.port,
            proxy_headers=True, forwarded_allow_ips="127.0.0.1",
        )
    finally:
        stop.set()
        if inference is not None:
            inference.join()


if __name__ == "__main__":
    main()
