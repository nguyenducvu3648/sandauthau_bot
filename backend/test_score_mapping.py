"""Debug score mapping."""
import requests
import json

resp = requests.post('http://localhost:8000/search/v4', json={'query': 'cải thiện lưu thông', 'top_k': 3}, timeout=30)
data = resp.json()

# Check timings.branch_info
if data.get('timings', {}).get('branch_info'):
    branch = data['timings']['branch_info']
    rrf = branch.get('rrf_scores', {})

    print(f"RRF scores count: {len(rrf)}")
    print(f"\nFirst 3 RRF score keys:")
    for i, (doc_id, score) in enumerate(list(rrf.items())[:3]):
        print(f"  {doc_id}: {score}")

    print(f"\nFirst 3 result IDs:")
    for i, result in enumerate(data['results'][:3]):
        print(f"  mongo_id: {result['mongo_id']}, score: {result['score']}")
        if result['mongo_id'] in rrf:
            print(f"    ✓ Found in RRF with score {rrf[result['mongo_id']]}")
        else:
            print(f"    ✗ NOT found in RRF scores")
