"""End-to-end test: API endpoint → response qua FastAPI."""
import sys
import asyncio
import json
import httpx
sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://localhost:8000"

async def test_api_endpoint(query: str, session_id: str = None):
    """Test 1 query qua API endpoint."""
    print(f"\n{'='*60}")
    print(f"Query: {query}")
    print('='*60)

    payload = {"query": query}
    if session_id:
        payload["session_id"] = session_id

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.post(
                f"{BASE_URL}/search/v4",
                json=payload
            )

            print(f"Status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print(f"Total: {data.get('total', 0)}")
                print(f"Method: {data.get('methods_used', ['N/A'])[0] if data.get('methods_used') else 'N/A'}")
                print(f"Intent source: {data.get('intent', 'N/A')}")
                print(f"Filters: {json.dumps(data.get('filters_applied', {}), ensure_ascii=False)}")
                print(f"Took: {data.get('took_ms', 0):.0f}ms")

                bids = data.get("results", [])
                if bids:
                    print(f"\nTop 3 results:")
                    for i, bid in enumerate(bids[:3], 1):
                        print(f"{i}. {bid.get('bid_name', 'N/A')[:80]}")
                        print(f"   investField: N/A, price: {bid.get('bid_price')}")
                else:
                    print("No results")

                return data
            else:
                print(f"Error: {response.text}")
                return None

        except httpx.ConnectError:
            print("❌ Cannot connect to API. Server running?")
            return None
        except Exception as e:
            print(f"❌ Error: {e}")
            return None

async def test_phase_1():
    """Phase 1: Basic API endpoint test với 4 queries."""
    print("\n" + "="*60)
    print("PHASE 1: API ENDPOINT TEST")
    print("="*60)

    # Test server health
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            response = await client.get(f"{BASE_URL}/health")
            if response.status_code == 200:
                print("✅ Server health check passed")
            else:
                print("⚠️ Server unhealthy")
                return
        except:
            print("❌ Server not running. Start with: python -m app.main")
            return

    queries = [
        "hàng hóa không phải xây lắp",
        "gói thầu trên 5 tỷ năm 2024",
        "xây dựng cầu đường Hà Nội",
        "gói thầu ở Bắc Giang sắp hết hạn",
    ]

    results = []
    for q in queries:
        result = await test_api_endpoint(q, session_id=f"e2e_{hash(q)}")
        results.append((q, result))
        await asyncio.sleep(0.5)

    # Summary
    print("\n" + "="*60)
    print("PHASE 1 SUMMARY")
    print("="*60)

    passed = sum(1 for _, r in results if r is not None and r.get('total', 0) > 0)
    print(f"Passed: {passed}/{len(queries)}")

    for q, r in results:
        status = "✅" if r and r.get('total', 0) > 0 else "❌"
        total = r.get('total', 0) if r else 0
        print(f"{status} {q[:40]:40} → {total:>6} results")

if __name__ == "__main__":
    asyncio.run(test_phase_1())
