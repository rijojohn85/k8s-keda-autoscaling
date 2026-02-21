#!/usr/bin/env python3
# /// script
# dependencies = ["requests"]
# ///
"""
Usage:
    uv run load_test.py <api-url>

Example:
    uv run load_test.py http://127.0.0.1:54321
"""

import random
import subprocess
import sys
import threading
import time

import requests

API_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
NAMESPACE = "celery"
DURATION = 120  # seconds to run the test

TASK_NAMES = ["process-image", "send-email", "generate-report", "sync-data", "cleanup", "analyze"]
TASK_BODIES = ["batch-1", "batch-2", "user-42", "nightly-run", "on-demand", "scheduled"]

stats = {"sent": 0, "failed": 0}
lock = threading.Lock()


def send_task():
    payload = {
        "task_name": f"{random.choice(TASK_NAMES)}-{random.randint(1, 999)}",
        "task_body": random.choice(TASK_BODIES),
    }
    try:
        resp = requests.post(f"{API_URL}/tasks", json=payload, timeout=5)
        with lock:
            if resp.status_code == 200:
                stats["sent"] += 1
            else:
                stats["failed"] += 1
    except Exception:
        with lock:
            stats["failed"] += 1


def get_worker_pods() -> int:
    try:
        result = subprocess.run(
            [
                "kubectl", "get", "pods",
                "-n", NAMESPACE,
                "-l", "app=worker",
                "--field-selector=status.phase=Running",
                "--no-headers",
            ],
            capture_output=True,
            text=True,
        )
        lines = [l for l in result.stdout.strip().splitlines() if l]
        return len(lines)
    except Exception:
        return -1


def get_metric() -> dict:
    try:
        resp = requests.get(f"{API_URL}/metrics/celery-scaling", timeout=5)
        return resp.json()
    except Exception:
        return {"value": "?", "pending": "?", "active": "?"}


def request_loop(stop: threading.Event):
    while not stop.is_set():
        send_task()
        time.sleep(random.uniform(0.5, 3))


def monitor_loop(stop: threading.Event):
    print(f"\n{'Time':>10}  {'Workers':>8}  {'Pending':>9}  {'Active':>8}  {'Total':>7}  {'Sent':>6}  {'Failed':>7}")
    print("-" * 70)
    while not stop.is_set():
        pods = get_worker_pods()
        metric = get_metric()
        print(
            f"{time.strftime('%H:%M:%S'):>10}  "
            f"{pods:>8}  "
            f"{metric.get('pending', '?'):>9}  "
            f"{metric.get('active', '?'):>8}  "
            f"{metric.get('value', '?'):>7}  "
            f"{stats['sent']:>6}  "
            f"{stats['failed']:>7}"
        )
        time.sleep(5)


stop = threading.Event()

print(f"Load testing {API_URL} for {DURATION}s")
print("Sending tasks at random intervals (0.5–3s), polling pods every 5s.")

request_thread = threading.Thread(target=request_loop, args=(stop,), daemon=True)
monitor_thread = threading.Thread(target=monitor_loop, args=(stop,), daemon=True)

request_thread.start()
monitor_thread.start()

try:
    time.sleep(DURATION)
except KeyboardInterrupt:
    print("\nInterrupted.")

stop.set()
request_thread.join()
monitor_thread.join()

print("-" * 70)
print(f"Done. Sent: {stats['sent']}  Failed: {stats['failed']}")
