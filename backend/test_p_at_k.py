"""P@10 measurement cho semantic queries - đo search quality đúng."""
import requests
import json
from typing import List, Dict, Any

# Relevant terms cho từng semantic query
RELEVANT_TERMS = {
    "cải thiện lưu thông giữa các khu đô thị": ["giao thông", "đường", "cầu", "nút giao", "hầm", "tuyến"],
    "nâng cao chất lượng khám chữa bệnh": ["y tế", "bệnh viện", "thiết bị y tế", "khám", "chữa bệnh", "điều trị"],
    "tăng cường năng lực đội ngũ giáo viên": ["đào tạo", "giáo dục", "giảng viên", "giáo viên", "kỹ năng", "năng lực"],
    "đảm bảo nguồn nước sạch cho dân cư": ["nước", "cấp nước", "nước sạch", "xử lý nước", "cấp thoát"],
    "hiện đại hóa hạ tầng công nghệ thông tin": ["phần mềm", "máy tính", "mạng", "cntt", "công nghệ", "thiết bị"],
}

def normalize(s: str) -> str:
    """Chuẩn hóa để so sánh."""
    return s.lower().replace("đ", "d")

def is_relevant(bid_name: str, terms: List[str]) -> bool:
    """Bid có relevant nếu tên chứa ít nhất 1 term."""
    name_norm = normalize(bid_name)
    return any(normalize(t) in name_norm for t in terms)

def precision_at_k(docs: List[Dict], terms: List[str], k: int = 10) -> float:
    """Tính P@k."""
    top_k = docs[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for d in top_k if is_relevant(d.get("bid_name", ""), terms))
    return hits / len(top_k)

def test_config(query: str, terms: List[str], config: Dict[str, Any]) -> Dict[str, Any]:
    """Test 1 config."""
    url = "http://localhost:8000/search/v4"
    payload = {"query": query, "top_k": 10, **config}

    try:
        resp = requests.post(url, json=payload, timeout=30)
        result = resp.json()

        docs = result.get("results", [])
        p_at_10 = precision_at_k(docs, terms, 10)

        return {
            "query": query,
            "config": config,
            "total": result.get("total", 0),
            "method": result.get("methods_used", []),
            "p_at_10": p_at_10,
            "top_3": [d["bid_name"][:80] for d in docs[:3]]
        }
    except Exception as e:
        return {
            "query": query,
            "config": config,
            "error": str(e)
        }

# Configs để test ablation
CONFIGS = [
    {"session_id": "bm25_only"},  # Baseline
    {"session_id": "vector_only"},  # Nếu có flag
    {"session_id": "hybrid"},  # Default
]

results = []
for query, terms in RELEVANT_TERMS.items():
    for config in CONFIGS:
        result = test_config(query, terms, config)
        results.append(result)

# Group by config
by_config = {}
for r in results:
    cfg_name = r.get("config", {}).get("session_id", "unknown")
    if cfg_name not in by_config:
        by_config[cfg_name] = []
    by_config[cfg_name].append(r)

# Calculate average P@10 per config
output_lines = ["=== P@10 Measurement Results ===\n"]

for cfg_name, cfg_results in by_config.items():
    p_scores = [r.get("p_at_10", 0) for r in cfg_results if "p_at_10" in r]
    avg_p = sum(p_scores) / len(p_scores) if p_scores else 0

    output_lines.append(f"\n## Config: {cfg_name}")
    output_lines.append(f"Average P@10: {avg_p:.3f}\n")

    for r in cfg_results:
        output_lines.append(f"\nQuery: {r['query']}")
        if "error" in r:
            output_lines.append(f"  ERROR: {r['error']}")
        else:
            output_lines.append(f"  P@10: {r['p_at_10']:.3f} | Total: {r['total']} | Method: {r['method']}")
            output_lines.append(f"  Top 3:")
            for i, bid in enumerate(r.get("top_3", []), 1):
                output_lines.append(f"    {i}. {bid}")

# Save detailed results
with open("p_at_k_report.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output_lines))

with open("p_at_k_results.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print("Report saved to p_at_k_report.txt and p_at_k_results.json")
