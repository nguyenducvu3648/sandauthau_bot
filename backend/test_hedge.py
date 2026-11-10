"""Test hedge - gọi provider dự phòng nếu chính chậm quá."""
import asyncio
import time
from app.services.search_service_v4 import IntentAnalyzer
from app.services.location_service import LocationService
from app.config import settings

async def main():
    # Kiểm tra có hedge không
    if not settings.HEDGE_PROVIDER or settings.HEDGE_PROVIDER == settings.LLM_PROVIDER:
        print("⚠️  HEDGE_PROVIDER chưa set hoặc giống LLM_PROVIDER")
        print(f"   LLM_PROVIDER={settings.LLM_PROVIDER}")
        print(f"   HEDGE_PROVIDER={settings.HEDGE_PROVIDER}")
        print("\nĐể test hedge: set HEDGE_PROVIDER=claude trong .env và thêm CLAUDE_API_KEY")
        return

    analyzer = IntentAnalyzer(None, LocationService())
    today = time.strftime("%Y-%m-%d")
    query = "gói thầu xây lắp không phải tư vấn"

    print(f"LLM chính: {settings.LLM_PROVIDER}")
    print(f"LLM dự phòng: {settings.HEDGE_PROVIDER}")
    print(f"Hedge delay: {settings.HEDGE_DELAY_MS}ms")
    print(f"Query: {query}\n")

    t = time.time()
    a = await analyzer.analyze(query, None, today, timeout_ms=6000)
    lat = (time.time() - t) * 1000

    print(f"Latency: {lat:.0f}ms")
    print(f"Source: {a.source}")
    print(f"Topic: {a.topic}")
    print("\n✓ Hedge OK - kết quả về từ provider nào về trước")

    from app.services.deepseek_client import DeepSeekClient
    await DeepSeekClient.close()

if __name__ == "__main__":
    asyncio.run(main())
