"""Check which code path executes."""
import requests
resp = requests.post('http://localhost:8000/search/v4', json={'query': 'cải thiện lưu thông', 'top_k': 3}, timeout=30)
data = resp.json()

print(f"Method: {data.get('methods_used')}")
print(f"Filters: {data.get('filters_applied')}")
print(f"Total: {data.get('total')}")
print(f"Results: {len(data.get('results', []))}")

if data.get('timings'):
    t = data['timings']
    print(f"\nTimings:")
    print(f"  fastpath: {t.get('fastpath', 0):.1f}ms")
    print(f"  pagination: {t.get('pagination', 0):.1f}ms")
    print(f"  llm_analysis: {t.get('llm_analysis', 0):.1f}ms")
    print(f"  search: {t.get('search', 0):.1f}ms")
    print(f"  rerank: {t.get('rerank', 0):.1f}ms")
    print(f"  fetch_final: {t.get('fetch_final', 0):.1f}ms")
