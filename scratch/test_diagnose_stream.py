import asyncio
import httpx
import json

async def main():
    url = "http://localhost:8000/api/v1/miaoxiang/stock-diagnose-stream/600519?force_refresh=true"
    print(f"Connecting to {url}...")
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream("GET", url) as response:
                print(f"Status Code: {response.status_code}")
                if response.status_code != 200:
                    body = await response.aread()
                    print(f"Response body: {body.decode()}")
                    return
                async for line in response.aiter_lines():
                    if line:
                        print(f"Line: {line}")
    except Exception as e:
        print(f"Error occurred: {e}")

if __name__ == "__main__":
    asyncio.run(main())
