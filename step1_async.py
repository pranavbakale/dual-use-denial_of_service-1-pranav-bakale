import asyncio
import httpx

async def single_nonblocking_request(url="http://localhost:8080/health"):
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, timeout=10.0)
        print("Status:", resp.status_code, "Body:", resp.json())

if __name__ == "__main__":
    asyncio.run(single_nonblocking_request())