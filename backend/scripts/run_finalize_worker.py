"""Entrypoint for the finalize-worker container.

Starts a single Celery worker that runs the audio.session.finalize consumer.

Usage (inside container):
    celery -A app.celery.app worker \
        --queues finalize \
        --concurrency 1 \
        --loglevel INFO
"""
import subprocess
import sys


def main():
    cmd = [
        sys.executable, "-m", "celery",
        "-A", "app.celery.app",
        "worker",
        "--queues", "finalize",
        "--concurrency", "1",
        "--loglevel", "INFO",
    ]
    print(f"Starting finalize worker: {' '.join(cmd)}", flush=True)
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
