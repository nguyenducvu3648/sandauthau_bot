"""Ablation study: so sánh BM25-only, Vector-only, Hybrid, Hybrid+Rerank."""
import json
import requests
import sys
import io
from pathlib import Path
from typing import Dict, Any, List

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

BASE_URL = "http://127.0.0.1:8000"

# Sample queries đại diện các loại
QUERIES = [
    {"id": "exact_match", "query": "xây dựng cầu đường", "type": "exact"},
    {"id": "semantic", "query": "cải thiện lưu thông giữa các khu đô thị", "type": "semantic"},
    {"id": "typo", "query": "xd cau duong", "type": "typo"},
    {"id": "rare_term", "query": "ISO 9001", "type": "rare"},
    {"id": "filter_multi", "query": "gói thầu xây dựng ở Hà Nội năm 2024 dưới 10 tỷ", "type": "filter"},
]

def call_search_method(query: str, method: str, top_k: int = 10) -> Dict[str, Any]:
    """Gọi API với method cụ thể."""
    resp = requests.post(
        f"{BASE_URL}/search/{method}",
        json={"query": query, "top_k": top_k},
        timeout=30
    )
    resp.raise_for_status()
    return resp.json()

def run_ablation():
    """Chạy ablation study cho 4 configs."""
    methods = ["bm25", "vector", "hybrid", "v4"]

    results = {}

    for q in QUERIES:
        qid = q["id"]
        query = q["query"]
        qtype = q["type"]

        print(f"\n=== {qid} ({qtype}) ===")
        print(f"Query: {query}")

        results[qid] = {"query": query, "type": qtype, "methods": {}}

        for method in methods:
            try:
                resp = call_search_method(query, method, top_k=5)
                total = resp.get("total", 0)
                took_ms = resp.get("took_ms", 0)
                top3 = [r["bid_name"][:60] for r in resp.get("results", [])[:3]]

                results[qid]["methods"][method] = {
                    "total": total,
                    "took_ms": took_ms,
                    "top3": top3
                }

                print(f"  {method:8s}: {total:6d} results, {took_ms:5.0f}ms")
                for i, name in enumerate(top3, 1):
                    print(f"    {i}. {name}")

            except Exception as e:
                print(f"  {method:8s}: ERROR - {e}")
                results[qid]["methods"][method] = {"error": str(e)}

    # Save report
    report_path = Path(__file__).parent / "test_ablation_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\n\nReport: {report_path}")

    # Summary
    print("\n=== Summary ===")
    for qid, data in results.items():
        print(f"\n{qid} ({data['type']}):")
        methods_data = data["methods"]
        for m in methods:
            if m in methods_data and "total" in methods_data[m]:
                print(f"  {m:8s}: {methods_data[m]['total']:6d} results")

if __name__ == "__main__":
    run_ablation()
