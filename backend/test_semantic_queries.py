import requests
import json

queries = [
    "cải thiện lưu thông giữa các khu đô thị",
    "nâng cao chất lượng khám chữa bệnh"
]

url = "http://localhost:8000/search/v4"

output = []

for idx, query in enumerate(queries, 1):
    payload = {"query": query, "top_k": 10, "session_id": f"semantic_test_{idx}"}

    resp = requests.post(url, json=payload)
    result = resp.json()

    output.append(f"\n{'='*80}")
    output.append(f"Query {idx}: {query}")
    output.append(f"Total: {result['total']}")
    output.append(f"Intent: {result.get('intent')}")
    output.append(f"Method: {result.get('methods_used')}")
    output.append(f"Filters: {result.get('filters_applied')}")
    output.append(f"\nTop 10 results:")

    for i, bid in enumerate(result['results'][:10], 1):
        output.append(f"{i}. [{bid['score']:.2f}] {bid['bid_name'][:80]}")
        if bid.get('procuring_entity'):
            output.append(f"   Ben moi: {bid['procuring_entity'][:60]}")

    # Luu full result
    with open(f"semantic_result_{idx}.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    output.append(f"\nFull result saved to semantic_result_{idx}.json")

# Luu tat ca output
with open("semantic_analysis.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Analysis saved to semantic_analysis.txt")
