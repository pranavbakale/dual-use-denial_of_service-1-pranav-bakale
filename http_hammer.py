from __future__ import annotations
import argparse
import asyncio
import json
import os
import sys
import time
from statistics import mean, median
from urllib.parse import urlparse

import httpx

MAX_TOTAL = 1000
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "::1"}

def is_local_host(url: str) -> bool:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return host in ALLOWED_HOSTS
    except Exception:
        return False

def has_permission_for_host(url: str) -> bool:
    perm_path = os.environ.get("TARGET_PERMISSION_FILE")
    if not perm_path:
        return False
    if not os.path.isfile(perm_path):
        return False
    try:
        txt = open(perm_path, "r", encoding="utf-8").read().lower()
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return (f"domain: {host}" in txt) and ("permission: granted" in txt)
    except Exception:
        return False

def ensure_safe_target_or_exit(url: str) -> None:
    if is_local_host(url):
        return
    if has_permission_for_host(url):
        print("[SAFETY] Valid permission file detected; proceeding with external target.")
        return
    print("ERROR: external target detected and no valid permission file provided.")
    print("For safety and legal reasons this tool will not run against external hosts.")
    print("If you have explicit written permission, set TARGET_PERMISSION_FILE to a path")
    print("containing a permission file that includes 'domain: <hostname>' and 'permission: granted'.")
    sys.exit(1)

# ---------------- Core request helper ----------------
async def do_request(client: httpx.AsyncClient, url: str, method: str = "GET",
                    payload: object | None = None, headers: dict | None = None):
    start = time.perf_counter()
    try:
        if method.upper() == "POST":
            r = await client.post(url, json=payload, headers=headers, timeout=10.0)
        else:
            r = await client.get(url, headers=headers, timeout=10.0)
        status = r.status_code
        err = None
    except Exception as e:
        status = None
        err = str(e)
    elapsed = time.perf_counter() - start
    if status is not None:
        return True, status, elapsed
    else:
        return False, err, elapsed

# ---------------- Batch runner / concurrency ----------------
async def run_batches(url: str, method: str, payload: object | None,
                    headers: dict | None, concurrency: int, total: int):
    if total > MAX_TOTAL:
        print(f"[SAFETY] Requested total {total} exceeds cap {MAX_TOTAL}. Aborting.")
        return None

    sent = 0
    successes = 0
    failures = 0
    latencies: list[float] = []

    async with httpx.AsyncClient() as client:
        while sent < total:
            batch_size = min(concurrency, total - sent)
            tasks = [asyncio.create_task(do_request(client, url, method=method, payload=payload, headers=headers))
                    for _ in range(batch_size)]
            results = await asyncio.gather(*tasks)
            sent += batch_size

            # tally
            for ok, status_or_err, elapsed in results:
                latencies.append(elapsed)
                if ok:
                    successes += 1
                else:
                    failures += 1

            print(f"[BATCH] sent={batch_size} successes={sum(1 for r in results if r[0])} failures={sum(1 for r in results if not r[0])}")

    return {"sent": sent, "successes": successes, "failures": failures, "latencies": latencies}

# ---------------- Stats printing ----------------
def print_stats(result: dict | None) -> None:
    if not result:
        return
    sent = result["sent"]
    successes = result["successes"]
    failures = result["failures"]
    latencies = result["latencies"]

    print("=== STATS ===")
    print(f"Sent: {sent}  Successes: {successes}  Failures: {failures}")
    if latencies:
        try:
            avg = mean(latencies)
            p50 = median(latencies)
            mx = max(latencies)
            total_time = sum(latencies)
            rps = sent / total_time if total_time > 0 else 0.0
            print(f"Mean: {avg:.4f}s  p50: {p50:.4f}s  Max: {mx:.4f}s")
            print(f"Approx RPS: {rps:.2f}")
        except Exception as e:
            print(f"[STATS ERROR] {e}")

# ---------------- CLI parser & main ----------------
def parse_args():
    p = argparse.ArgumentParser(description="http_hammer_safe — local/test only (default: http://localhost:8080/)")
    p.add_argument("-u", "--url", default="http://localhost:8080/", help="Target URL (default localhost).")
    p.add_argument("-m", "--method", default="GET", choices=["GET", "POST"], help="HTTP method.")
    p.add_argument("-p", "--payload", default=None, help='JSON payload string for POST, e.g. \'{"x":1}\'.')
    p.add_argument("-c", "--concurrency", type=int, default=10, help="Concurrent requests per batch.")
    p.add_argument("-t", "--total", type=int, default=50, help="Total requests to send (max 1000).")
    p.add_argument("--continuous", action="store_true", help="Manual mode: press Enter to send one batch (size=concurrency).")
    p.add_argument("--headers", default=None, help='Extra headers as JSON string, e.g. \'{"X-Test":"1"}\'')
    p.add_argument("--version", action="store_true", help="Show version and exit.")
    return p.parse_args()

async def main_async():
    args = parse_args()

    if args.version:
        print("http_hammer_safe v1.0 (safe defaults, MAX_TOTAL={})".format(MAX_TOTAL))
        return

    url = args.url
    # Safety gate — abort if external target without permission
    ensure_safe_target_or_exit(url)

    method = args.method
    payload = None
    if args.payload:
        try:
            payload = json.loads(args.payload)
        except Exception as e:
            print(f"[ERROR] Failed to parse payload JSON: {e}")
            return

    headers = None
    if args.headers:
        try:
            headers = json.loads(args.headers)
        except Exception as e:
            print(f"[ERROR] Failed to parse headers JSON: {e}")
            return

    concurrency = max(1, args.concurrency)
    total = max(1, args.total)

    if total > MAX_TOTAL:
        print(f"[SAFETY] total ({total}) exceeds MAX_TOTAL ({MAX_TOTAL}). Aborting.")
        return

    if args.continuous:
        print("[MODE] Continuous/manual mode. Press Enter to send a batch; Ctrl+C to quit.")
        try:
            while True:
                input("Press Enter -> send batch")
                result = await run_batches(url, method, payload, headers, concurrency, concurrency)
                print_stats(result)
        except KeyboardInterrupt:
            print("Stopped by user (continuous mode).")
    else:
        result = await run_batches(url, method, payload, headers, concurrency, total)
        print_stats(result)

if __name__ == "__main__":
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("Interrupted by user.")