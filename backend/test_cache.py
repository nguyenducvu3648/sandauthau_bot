"""Test cache phân tích intent."""
import asyncio
import time
from app.services.search_service_v4 import IntentAnalyzer
from app.services.location_service import LocationService

async def main():
    analyzer = IntentAnalyzer(None, LocationService())
    today = time.strftime("%Y-%m-%d")
    # Câu có phủ định -> cần LLM
    query = "gói thầu xây lắp không phải tư vấn"

    print(f"Query: {query}\n")

    # Lần 1 - gọi LLM
    print("Lần 1 (LLM):")
    t1 = time.time()
    a1 = await analyzer.analyze(query, None, today, timeout_ms=4000)
    lat1 = (time.time() - t1) * 1000
    print(f"  source={a1.source} latency={lat1:.0f}ms")
    print(f"  topic={a1.topic}")

    # Lần 2 - từ cache
    print("\nLần 2 (cache):")
    t2 = time.time()
    a2 = await analyzer.analyze(query, None, today, timeout_ms=4000)
    lat2 = (time.time() - t2) * 1000
    print(f"  source={a2.source} latency={lat2:.0f}ms")
    print(f"  topic={a2.topic}")

    # Kiểm tra
    assert lat2 < 50, f"cache phải <50ms, thực tế {lat2:.0f}ms"
    assert a1.topic == a2.topic, "kết quả phải giống nhau"
    assert lat1 > 1000, f"LLM phải >1000ms, thực tế {lat1:.0f}ms"
    print(f"\n✓ Cache OK - giảm từ {lat1:.0f}ms xuống {lat2:.0f}ms")

    from app.services.deepseek_client import DeepSeekClient
    await DeepSeekClient.close()

asyncio.run(main())
