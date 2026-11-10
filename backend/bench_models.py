"""So sánh model cho intent analysis: p50/p95 + tỉ lệ trả JSON hợp lệ."""
import asyncio
import json
import re
import statistics
import time

import httpx

from app.config import settings

MODELS = [
    "gemini-3.8-flash",
    "cuzem3/gemini-3.8-flash-low",
    "glm-5.3-flash",
    "tranhieu13102003/claude-haiku-5-5",
    "deepseek-v4-flash",  # baseline hiện tại
]

# Prompt rút gọn: không dump schema dài, không dump danh mục tỉnh.
PROMPT = """Bóc điều kiện tìm gói thầu từ câu hỏi. Chỉ trả JSON, không giải thích.

{{"topic":"từ khoá lĩnh vực, bỏ tỉnh/giá/năm",
"province":"tên tỉnh hoặc null","year":int|null,
"price_min":số VNĐ|null,"price_max":số VNĐ|null,
"status":"open"|"closed"|null,
"sort":"price_desc"|"price_asc"|"newest"|"deadline_asc"|null,
"exclude":["từ khoá bị loại trừ"],"ref":true nếu hỏi về gói đã nói trước đó}}

Câu hỏi: {q}
JSON:"""

CASES = [
    ("thiết bị y tế ở Hà Nội", {"province": "Hà Nội"}),
    ("gói thầu xây dựng trên 10 tỷ", {"price_min": 10_000_000_000}),
    ("gói thầu tư vấn giám sát ở Hải Phòng dưới 1 tỷ",
     {"province": "Hải Phòng", "price_max": 1_000_000_000}),
    ("mua sắm máy tính năm 2024", {"year": 2024}),
    ("gói thầu đang mở thầu ở Đà Nẵng", {"status": "open"}),
    ("gói đắt nhất ở TP.HCM", {"sort": "price_desc"}),
    ("gói thầu xây lắp, không phải tư vấn", {"exclude": "*"}),
]


async def call(c, model, q):
    t = time.time()
    try:
        r = await c.post(
            settings.DEEPSEEK_ENDPOINT.rstrip("/") + "/chat/completions",
            json={
                "model": model,
                "messages": [{"role": "user", "content": PROMPT.format(q=q)}],
                "stream": False,
                "temperature": 0,
                "max_tokens": 250,
            },
        )
        ms = (time.time() - t) * 1000
        if r.status_code != 200:
            return ms, None, f"http{r.status_code}"
        txt = (r.json()["choices"][0]["message"].get("content") or "").strip()
        m = re.search(r"\{.*\}", txt, re.S)
        if not m:
            return ms, None, "empty" if not txt else "nojson"
        return ms, json.loads(m.group(0)), None
    except Exception as e:
        return (time.time() - t) * 1000, None, type(e).__name__


def check(data, want):
    for k, v in want.items():
        got = data.get(k)
        if v == "*":
            if not got:
                return False
        elif k == "province":
            if not got or v.split(".")[-1].lower() not in str(got).lower():
                return False
        elif got != v:
            return False
    return True


async def bench(model, rounds):
    async with httpx.AsyncClient(
        timeout=40.0,
        headers={"Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}"},
    ) as c:
        lat, bad, wrong = [], 0, 0
        for _ in range(rounds):
            for q, want in CASES:
                ms, data, err = await call(c, model, q)
                lat.append(ms)
                if err or data is None:
                    bad += 1
                elif not check(data, want):
                    wrong += 1
        lat.sort()
        n = len(lat)
        return {
            "model": model, "n": n,
            "p50": statistics.median(lat), "p95": lat[int(n * 0.95) - 1], "max": lat[-1],
            "bad": bad, "wrong": wrong,
            "ok_pct": 100 * (n - bad - wrong) / n,
        }


async def main():
    rounds = 3
    out = []
    for m in MODELS:
        r = await bench(m, rounds)
        out.append(r)
        print(f"{r['model']:<36} p50={r['p50']:6.0f} p95={r['p95']:6.0f} max={r['max']:6.0f} "
              f"fail={r['bad']:2d} sai={r['wrong']:2d} dung={r['ok_pct']:5.1f}%  (n={r['n']})")
    print()
    best = sorted([r for r in out if r["ok_pct"] >= 80], key=lambda r: r["p95"])
    print("Xep hang (dung>=80%, nhanh nhat p95):")
    for r in best:
        print(f"  {r['model']:<36} p95={r['p95']:.0f}ms dung={r['ok_pct']:.0f}%")


asyncio.run(main())
