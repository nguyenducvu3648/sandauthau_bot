"""Đo latency LLM intent: p50/p95 trên nhiều lần gọi. Không cần server."""
import asyncio
import statistics
import sys
import time

from app.config import settings
from app.services.deepseek_client import DeepSeekClient

QUERIES = [
    "thiết bị y tế ở Hà Nội",
    "gói thầu xây dựng trên 10 tỷ",
    "gói thầu tư vấn giám sát ở Hải Phòng dưới 1 tỷ",
    "mua sắm máy tính năm 2024",
    "gói thầu đang mở thầu ở Đà Nẵng",
    "gói đắt nhất ở TP.HCM",
]

PROMPT = """Bóc filter tìm gói thầu, trả JSON thuần:
{{"topic":str,"province":str|null,"year":int|null,"price_min":int|null,"price_max":int|null,"status":"open"|"closed"|null,"sort":"price_desc"|"price_asc"|"newest"|"deadline_asc"|null}}
Câu hỏi: {q}"""


async def one(q):
    t = time.time()
    try:
        out = await asyncio.wait_for(
            DeepSeekClient.chat(
                messages=[{"role": "user", "content": PROMPT.format(q=q)}],
                temperature=0,
                max_tokens=200,
            ),
            timeout=30,
        )
        return (time.time() - t) * 1000, len(out or "")
    except Exception as e:
        return (time.time() - t) * 1000, f"ERR {type(e).__name__}"


async def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    print(f"endpoint={settings.DEEPSEEK_ENDPOINT} model={settings.DEEPSEEK_MODEL}")
    lat, fails = [], 0
    for r in range(rounds):
        for q in QUERIES:
            ms, info = await one(q)
            if isinstance(info, str):
                fails += 1
            lat.append(ms)
            print(f"  {ms:7.0f}ms  len={info}  {q[:40]}")
    lat.sort()
    n = len(lat)
    print(f"\nn={n} fail={fails}")
    print(f"p50={statistics.median(lat):.0f}ms  p95={lat[int(n*0.95)-1]:.0f}ms  max={lat[-1]:.0f}ms")
    await DeepSeekClient.close()


asyncio.run(main())
