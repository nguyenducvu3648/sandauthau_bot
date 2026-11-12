"""
Chấm bóc filter trên golden set config/eval_100.json (100 câu).
Chỉ chấm các filter chấm được tự động: location, year, min/max_price.
Không cần server - gọi thẳng IntentAnalyzer.
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import asyncio
import json
import sys
import time
import warnings
from collections import Counter

warnings.filterwarnings("ignore")

from app.services.location_service import LocationService
from app.services.search_service_v4 import IntentAnalyzer
from app.services.deepseek_client import DeepSeekClient

# golden dùng tên khác với schema V4
ALIAS = {"min_price": "price_min", "max_price": "price_max"}
SCORABLE = {"location", "year", "price_min", "price_max"}


def _names(codes):
    """Mã tỉnh -> tên chuẩn. Mã không tồn tại thì giữ nguyên mã."""
    out = set()
    for c in codes:
        out.add(LocationService.get_province_name(c) or f"?{c}")
    return out


def _matches_query(query: str, got) -> bool:
    """Tỉnh bóc ra có đúng là tỉnh nêu trong câu hỏi? (trọng tài khi golden sai mã)"""
    codes = (got or {}).get("include") or []
    if not codes:
        return False
    q = query.lower()
    names = {n for n in (LocationService.get_province_name(c) for c in codes) if n}
    return bool(names) and all(n.lower() in q for n in names)


def norm_expected(exp):
    out = {}
    for k, v in (exp or {}).items():
        k = ALIAS.get(k, k)
        if k in SCORABLE:
            out[k] = v
    return out


def cmp_one(key, want, got):
    if key == "location":
        # eval_100.json ghi sai mã vài tỉnh (403 là Nghệ An, không phải Quảng
        # Ninh; 124/106/31/22 = 0 docs trong index). Chấm theo TÊN TỈNH để
        # không phạt code vì lỗi của golden set.
        want_names = _names(want if isinstance(want, list) else [want])
        got_names = _names((got or {}).get("include") or [])
        return bool(want_names & got_names)
    if key in ("price_min", "price_max"):
        return got is not None and abs(got - want) < max(1, want * 0.01)
    return got == want


async def main():
    cases = json.load(open("config/eval_100.json", encoding="utf-8"))
    analyzer = IntentAnalyzer(None, LocationService())
    today = time.strftime("%Y-%m-%d")

    hit = miss = 0
    detail_miss = []
    bad_golden = []
    src = Counter()
    lat = []

    for c in cases:
        want = norm_expected(c.get("expected_filters"))
        t = time.time()
        a = await analyzer.analyze(c["query"], None, today, timeout_ms=4000)
        lat.append((time.time() - t) * 1000)
        src[a.source] += 1

        for k, v in want.items():
            if cmp_one(k, v, a.filters.get(k)):
                hit += 1
                continue
            # Golden ghi sai mã tỉnh ở vài câu. Chốt lại bằng tỉnh NÊU TRONG
            # câu hỏi - đó mới là chân lý, không phải expected_filters.
            if k == "location" and _matches_query(c["query"], a.filters.get(k)):
                bad_golden.append((c["query"], v, a.filters.get(k)))
                continue
            miss += 1
            detail_miss.append((c["query"], k, v, a.filters.get(k), a.source))

    total = hit + miss
    lat.sort()
    print(f"\n{'='*78}")
    print(f"Golden set: {len(cases)} câu, {total} điều kiện chấm được")
    print(f"Bóc đúng: {hit}/{total} = {100*hit/total:.1f}%")
    print(f"Nguồn phân tích: {dict(src)}")
    print(f"Latency phân tích: p50={lat[len(lat)//2]:.0f}ms p95={lat[int(len(lat)*0.95)-1]:.0f}ms max={lat[-1]:.0f}ms")
    if detail_miss:
        print(f"\nSai ({len(detail_miss)}):")
        for q, k, want, got, s in detail_miss:
            print(f"  [{s}] {q[:46]:<46} {k}: muốn={want} được={got}")
    if bad_golden:
        print(f"\nGolden ghi sai mã tỉnh - tính đúng theo câu hỏi ({len(bad_golden)}):")
        for q, want, got in bad_golden:
            print(f"  {q[:46]:<46} golden={want} code trả={got.get('include')}")
    await DeepSeekClient.close()
    return 0 if miss == 0 else 1


sys.exit(asyncio.run(main()))
