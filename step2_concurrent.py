import asyncio
import httpx
import time
from statistics import mean

async def fetch(client, url):
    start = time.perf_counter()
    try:
        r = await client.get(url, timeout=10.0)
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

async def run_concurrent(url="http://localhost:8080/", concurrency=10, total=50):
    async with httpx.AsyncClient() as client:
        sent = 0
        all_latencies = []
        all_results = []
        while sent < total:
            batch_size = min(concurrency, total - sent)
            tasks = [asyncio.create_task(fetch(client, url)) for _ in range(batch_size)]
            results = await asyncio.gather(*tasks)
            sent += batch_size

            successes = sum(1 for ok, _, _ in results if ok)
            failures = batch_size - successes
            latencies = [t for _, _, t in results]
            all_latencies.extend(latencies)
            all_results.extend(results)
            print(f"Batch sent={batch_size} successes={successes} failures={failures}")
        
        if all_latencies:
            avg = mean(all_latencies)
            print(f"Total sent: {sent}, successes: {sum(1 for r in all_results if r[0])}, failures: {sum(1 for r in all_results if not r[0])}")
            print(f"Mean latency: {avg:.4f}s Max: {max(all_latencies):.4f}s Min: {min(all_latencies):.4f}s")
        else:
            print("No latencies recorded (no requests completed).")

if __name__ == "__main__":
    asyncio.run(run_concurrent(concurrency=10, total=50))
