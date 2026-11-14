"""Test runner cho 60 hard queries - đánh giá chất lượng retrieval."""
import json
import requests
import sys
import io
import asyncio
import time
from pathlib import Path
from typing import Dict, Any, List

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from app.services.location_service import LocationService
from app.services.search_service_v4 import IntentAnalyzer

BASE_URL = "http://127.0.0.1:8000"

def load_queries() -> List[Dict[str, Any]]:
    """Load queries từ JSONL file."""
    path = Path(__file__).parent / "test_v4_comprehensive" / "golden_hard_queries.jsonl"
    queries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                queries.append(json.loads(line))
    return queries

def call_search(query: str, top_k: int = 10) -> Dict[str, Any]:
    """Gọi API search v4."""
    resp = requests.post(
        f"{BASE_URL}/search/v4",
        json={"query": query, "top_k": top_k},
        timeout=30
    )
    resp.raise_for_status()
    return resp.json()

async def analyze_intent(query: str) -> Dict[str, Any]:
    """Phân tích intent trực tiếp qua IntentAnalyzer."""
    analyzer = IntentAnalyzer(None, LocationService())
    today = time.strftime("%Y-%m-%d")
    result = await analyzer.analyze(query, None, today, timeout_ms=4000)
    return {
        "filters": result.filters,
        "topic": result.topic,
        "source": result.source
    }

def _result_text(result: Dict) -> str:
    locations = result.get("locations", []) or []
    location_text = " ".join(
        " ".join(str(item.get(key) or "") for key in ("provName", "districtName"))
        for item in locations if isinstance(item, dict)
    )
    values = [
        result.get("bid_name", ""),
        result.get("procuring_entity", ""),
        result.get("search_text", ""),
        location_text,
    ]
    return " ".join(str(value or "") for value in values).lower()


def check_topic_contains(
    results: List[Dict],
    expected: List[str],
    require_all: bool = True,
) -> bool:
    """Check topic coverage across the returned candidate set."""
    if not results:
        return False
    texts = [_result_text(result) for result in results[:10]]
    if require_all:
        return all(any(kw.lower() in text for text in texts) for kw in expected)
    return any(any(kw.lower() in text for text in texts) for kw in expected)

def check_not_contains(results: List[Dict], excluded: List[str]) -> bool:
    """Check xem top 3 không chứa từ khóa không mong muốn."""
    if not results:
        return True
    for result in results[:3]:
        text = _result_text(result)
        if any(kw.lower() in text for kw in excluded):
            return False
    return True

async def evaluate_query(case: Dict[str, Any]) -> Dict[str, Any]:
    """Đánh giá 1 query."""
    query = case["query"]
    expect = case.get("expect", {})

    try:
        # Phân tích intent
        intent = await analyze_intent(query)
        filters = intent["filters"]

        # Gọi API để lấy results
        resp = call_search(query, top_k=10)
        results = resp.get("results", [])
        total = resp.get("total", 0)

        checks = {}

        # Check topic_contains
        if "topic_contains" in expect:
            checks["topic_contains"] = check_topic_contains(
                results,
                expect["topic_contains"],
                require_all=case.get("category") != "semantic",
            )

        # Check not_contains
        if "not_contains" in expect:
            checks["not_contains"] = check_not_contains(results, expect["not_contains"])

        # Check category từ intent filters
        if "category" in expect:
            detected_cat = filters.get("category")
            checks["category"] = detected_cat == expect["category"] if detected_cat else False

        # Check location từ intent filters
        if "location" in expect:
            detected_loc = filters.get("location", {})
            include_list = detected_loc.get("include", [])
            # include_list có thể là tên tỉnh ["Bắc Ninh"] hoặc code ["105"]
            # Convert tên → code để so sánh với expect
            loc_service = LocationService()
            actual_codes = []
            for item in include_list:
                # Nếu là tên tỉnh → convert sang code
                codes = loc_service.get_province_codes(item)
                if codes:
                    actual_codes.extend(codes)
                else:
                    # Đã là code rồi
                    actual_codes.append(item)
            checks["location"] = expect["location"] in actual_codes if actual_codes else False

        # Check year
        if "year" in expect:
            detected_year = filters.get("year")
            checks["year"] = detected_year == expect["year"] if detected_year else False

        # Check price_min
        if "price_min" in expect:
            detected_min = filters.get("price_min")
            checks["price_min"] = detected_min == expect["price_min"] if detected_min else False

        # Check price_max
        if "price_max" in expect:
            detected_max = filters.get("price_max")
            checks["price_max"] = detected_max == expect["price_max"] if detected_max else False

        # Check total > threshold
        if "total_gt" in expect:
            checks["total_gt"] = total > expect["total_gt"]

        # Check clarification needed
        if "clarification" in expect:
            checks["clarification"] = bool(resp.get("clarification"))

        passed = all(checks.values()) if checks else False

        return {
            "query_id": case["query_id"],
            "category": case["category"],
            "query": query,
            "passed": passed,
            "total": total,
            "checks": checks,
            "intent_filters": filters,
            "intent_source": intent["source"],
            "top_result": results[0]["bid_name"] if results else None
        }

    except Exception as e:
        return {
            "query_id": case["query_id"],
            "category": case["category"],
            "query": query,
            "passed": False,
            "error": str(e)
        }

async def main_async():
    print("=== Phase 3 Task 1: Hard Queries Test ===\n")

    queries = load_queries()
    print(f"Loaded {len(queries)} queries\n")

    # Group by category
    by_category = {}
    for q in queries:
        cat = q["category"]
        if cat not in by_category:
            by_category[cat] = []
        by_category[cat].append(q)

    all_results = []
    category_stats = {}

    for cat, cases in sorted(by_category.items()):
        print(f"--- {cat} ({len(cases)} queries) ---")
        passed = 0

        for case in cases:
            result = await evaluate_query(case)
            all_results.append(result)

            if result["passed"]:
                passed += 1
                status = "✓"
            else:
                status = "✗"

            print(f"  {status} {result['query_id']}: {result['query'][:50]}...")
            if not result["passed"] and "checks" in result:
                for check_name, check_val in result["checks"].items():
                    if not check_val:
                        print(f"      FAIL: {check_name}")

        rate = passed / len(cases) * 100 if cases else 0
        category_stats[cat] = {"passed": passed, "total": len(cases), "rate": rate}
        print(f"  → {passed}/{len(cases)} passed ({rate:.1f}%)\n")

    # Overall stats
    total_passed = sum(s["passed"] for s in category_stats.values())
    total_queries = sum(s["total"] for s in category_stats.values())
    overall_rate = total_passed / total_queries * 100 if total_queries else 0

    print(f"=== Overall: {total_passed}/{total_queries} ({overall_rate:.1f}%) ===\n")

    # Save report
    report = {
        "overall": {
            "passed": total_passed,
            "total": total_queries,
            "pass_rate": overall_rate
        },
        "by_category": category_stats,
        "details": all_results
    }

    report_path = Path(__file__).parent / "test_hard_queries_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"Report: {report_path}")

def main():
    asyncio.run(main_async())

if __name__ == "__main__":
    main()
