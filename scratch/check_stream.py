import httpx

async def main():
    url = "http://127.0.0.1:8000/api/v1/miaoxiang/stock-diagnose-stream/600519?force_refresh=true"
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.get(url)
        with open("scratch/stream_output2.txt", "w", encoding="utf-8") as f:
            f.write(response.text)
        print("Done!")

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
