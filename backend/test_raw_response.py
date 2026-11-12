"""Test raw JSON response từ API."""
import asyncio
import httpx
import json

async def test():
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            "http://localhost:8000/search/v4",
            json={"query": "gói thầu trên 5 tỷ năm 2024"}
        )

        print("Status:", response.status_code)
        data = response.json()

        print("\nResponse keys:", list(data.keys()))
        print("\nKey values:")
        print("  intent:", data.get('intent'))
        print("  methods_used:", data.get('methods_used'))
        print("  filters_applied:", data.get('filters_applied'))

asyncio.run(test())
