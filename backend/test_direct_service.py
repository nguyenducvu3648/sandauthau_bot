"""Test SearchServiceV4.search() trực tiếp."""
import asyncio
import sys
sys.path.insert(0, '.')

from app.services.search_service_v4 import SearchServiceV4

async def test():
    service = SearchServiceV4()
    result = await service.search(
        query="gói thầu trên 5 tỷ năm 2024",
        session_id="test_direct",
        session={}
    )

    print(f"Type: {type(result)}")
    print(f"method: {result.method}")
    print(f"intent_source: {result.intent_source}")
    print(f"filters_applied: {result.filters_applied}")
    print(f"total: {result.total}")

asyncio.run(test())
