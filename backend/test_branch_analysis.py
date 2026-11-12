"""Test riêng BM25, vector, hybrid cho 5 câu semantic - kiểm tra H1/H2/H3."""
import requests
import json
from typing import List, Dict

SEMANTIC_QUERIES = [
    "cải thiện lưu thông giữa các khu đô thị",
    "nâng cao chất lượng khám chữa bệnh",
    "tăng cường năng lực đội ngũ giáo viên",
    "đảm bảo nguồn nước sạch cho dân cư",
    "hiện đại hóa hạ tầng công nghệ thông tin",
]

def test_query(query: str) -> Dict:
    """Test 1 query, lấy branch_info."""
    url = "http://localhost:8000/search/v4"
    payload = {"query": query, "top_k": 10}

    try:
        resp = requests.post(url, json=payload, timeout=30)
        result = resp.json()

        # Extract branch info từ timings
        branch_info = result.get("timings", {}).get("branch_info", {})

        docs = result.get("results", [])

        return {
            "query": query,
            "total": result.get("total", 0),
            "method": result.get("method", ""),
            "num_results": len(docs),
            "branch_info": branch_info,
            "top_3_scores": [d.get("_score", 0) for d in docs[:3]],
            "top_3_names": [d.get("bid_name", "")[:80] for d in docs[:3]],
        }
    except Exception as e:
        return {"query": query, "error": str(e)}

# Test 5 câu
results = []
output_lines = []
for q in SEMANTIC_QUERIES:
    output_lines.append(f"\n{'='*80}")
    output_lines.append(f"Query: {q}")
    result = test_query(q)
    results.append(result)

    if "error" in result:
        output_lines.append(f"  ERROR: {result['error']}")
        continue

    output_lines.append(f"  Total: {result['total']:,}")
    output_lines.append(f"  Method: {result['method']}")
    output_lines.append(f"  Returned: {result['num_results']} docs")

    branch = result["branch_info"]
    output_lines.append(f"\n  BM25 branch: {branch.get('bm25_count', 0)} docs")
    output_lines.append(f"  Vector branch: {branch.get('vector_count', 0)} docs, status={branch.get('vector_status', 'unknown')}")

    # Check H2: vector có chạy không
    if branch.get('vector_status') != 'ok':
        output_lines.append(f"  ⚠️  H2 CONFIRMED: Vector không chạy - {branch.get('vector_status')}")

    # Check H3: _score = 0 nghĩa là có sort field
    top_scores = result["top_3_scores"]
    if all(s == 0 for s in top_scores):
        output_lines.append(f"  ⚠️  H3 POSSIBLE: Tất cả _score = 0, có thể do sort field")
    else:
        output_lines.append(f"  Top 3 scores: {top_scores}")

    # Check overlap BM25 vs final
    bm25_ranks = branch.get("bm25_ranks", {})
    output_lines.append(f"\n  Top 3 xuất hiện ở BM25 rank:")
    for i, name in enumerate(result["top_3_names"][:3], 1):
        # Cần doc_id để check rank, tạm bỏ qua
        output_lines.append(f"    {i}. {name}")

# Tổng hợp
output_lines.append(f"\n\n{'='*80}")
output_lines.append("SUMMARY")
output_lines.append(f"{'='*80}")

vector_ok_count = sum(1 for r in results if r.get("branch_info", {}).get("vector_status") == "ok")
all_zero_score = sum(1 for r in results if all(s == 0 for s in r.get("top_3_scores", [1])))

output_lines.append(f"Vector status OK: {vector_ok_count}/{len(results)} queries")
output_lines.append(f"Queries with all _score=0: {all_zero_score}/{len(results)}")

if vector_ok_count == 0:
    output_lines.append("\n🔴 H2 CONFIRMED: Vector không chạy cho tất cả queries")
elif vector_ok_count < len(results):
    output_lines.append(f"\n🟡 H2 PARTIAL: Vector chỉ chạy {vector_ok_count}/{len(results)} queries")
else:
    output_lines.append("\n🟢 Vector hoạt động bình thường")

if all_zero_score == len(results):
    output_lines.append("🔴 H3 CONFIRMED: Tất cả queries có _score=0 → có sort field")
elif all_zero_score > 0:
    output_lines.append(f"🟡 H3 PARTIAL: {all_zero_score}/{len(results)} queries có _score=0")

# Save results
with open("branch_analysis.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

with open("branch_analysis_report.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output_lines))

output_lines.append(f"\nSaved: branch_analysis.json, branch_analysis_report.txt")
