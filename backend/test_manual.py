"""Manual test: verify fixes work end-to-end."""
import sys
import asyncio
import json
sys.stdout.reconfigure(encoding='utf-8')
from app.services.search_service_v4 import SearchServiceV4

service = SearchServiceV4()

async def test_query(q):
    print(f"\n{'='*60}")
    print(f"Query: {q}")
    print('='*60)

    result = await service.search(q, session_id=f"test_{hash(q)}")

    print(f"Method: {result.method}")
    print(f"Fast path: {result.fast_path}")
    print(f"Intent source: {result.intent_source}")
    print(f"Total: {result.total}")
    print(f"Filters: {result.filters_applied}")
    print(f"Took: {result.took_ms:.0f}ms")

    if result.bids:
        print(f"\nTop 3 results:")
        for i, bid in enumerate(result.bids[:3], 1):
            print(f"{i}. {bid.get('bidName', 'N/A')[:80]}")
            print(f"   investField: {bid.get('investField')}, price: {bid.get('bidPrice')}")

queries = [
    "hàng hóa không phải xây lắp",
    "gói thầu trên 5 tỷ năm 2024",
    "xây dựng cầu đường Hà Nội",
    "gói thầu ở Bắc Giang sắp hết hạn",
]

async def main():
    for q in queries:
        await test_query(q)

if __name__ == "__main__":
    asyncio.run(main())
