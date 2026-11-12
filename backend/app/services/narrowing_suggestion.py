"""Gợi ý thu hẹp cho too_broad queries."""
from typing import Dict, Any, Optional, List
from elasticsearch import Elasticsearch


def detect_too_broad(query: str, topic: str, total: int, threshold: int = 50000) -> bool:
    """
    Query quá rộng nếu:
    - Total > threshold
    - Topic ngắn (< 3 từ)
    - Không có filter cụ thể (tỉnh, năm, giá)
    """
    if total < threshold:
        return False

    topic_words = topic.strip().split() if topic else []
    return len(topic_words) < 3


def generate_narrowing_suggestion(
    es: Elasticsearch,
    index: str,
    topic: str,
    filters: Dict[str, Any],
    total: int
) -> str:
    """
    Sinh gợi ý thu hẹp dựa trên aggregation thực tế.

    Returns:
        Suggestion string: "Có X gói [topic], chủ yếu [category]. Anh/chị muốn lọc theo tỉnh/năm/giá?"
    """
    # Build base query
    query_bool = {"must": [{"match_all": {}}]}

    if topic:
        query_bool["must"] = [{
            "multi_match": {
                "query": topic,
                "fields": ["search_text^3", "bidName^2", "procuringEntityName"]
            }
        }]

    # Apply existing filters
    if filters.get("category"):
        query_bool.setdefault("filter", []).append({
            "term": {"investField.keyword": filters["category"]}
        })

    if filters.get("year"):
        query_bool.setdefault("filter", []).append({
            "term": {"bidOpenDateYear": filters["year"]}
        })

    # Run aggregation
    agg_query = {
        "query": {"bool": query_bool},
        "size": 0,
        "aggs": {
            "by_category": {
                "terms": {"field": "investField.keyword", "size": 5}
            },
            "by_province": {
                "terms": {"field": "provName.keyword", "size": 5}
            },
            "by_year": {
                "terms": {"field": "bidOpenDateYear", "size": 5}
            }
        }
    }

    result = es.search(index=index, body=agg_query)

    # Extract top values
    cats = result["aggregations"]["by_category"]["buckets"]
    provs = result["aggregations"]["by_province"]["buckets"]
    years = result["aggregations"]["by_year"]["buckets"]

    # Format suggestion
    parts = [f"Có {total:,} gói thầu"]

    if topic:
        parts.append(f'"{topic}"')

    if cats:
        top_cat = cats[0]
        cat_name = {"HH": "hàng hóa", "XL": "xây lắp", "TV": "tư vấn"}.get(
            top_cat["key"], top_cat["key"]
        )
        parts.append(f", chủ yếu {cat_name} ({top_cat['doc_count']:,} gói)")

    suggestion = "".join(parts) + ". "

    # Add narrowing options
    options = []
    if provs and len(provs) > 1:
        top_provs = ", ".join(p["key"] for p in provs[:3])
        options.append(f"tỉnh ({top_provs}...)")

    if years and len(years) > 1:
        year_range = f"{years[-1]['key']}-{years[0]['key']}"
        options.append(f"năm ({year_range})")

    if not filters.get("price_min") and not filters.get("price_max"):
        options.append("khoảng giá")

    if options:
        suggestion += "Anh/chị muốn lọc theo " + ", ".join(options) + "?"

    return suggestion


# Example usage in search_service_v4.py:
"""
# After getting search results
if detect_too_broad(query, topic, total):
    suggestion = generate_narrowing_suggestion(
        self.es,
        settings.ELASTICSEARCH_INDEX,
        topic,
        filters,
        total
    )
    # Return suggestion in clarification field
"""
