"""Test score mapping fix directly without API."""
import sys
sys.path.insert(0, 'D:/ProjectPython/sandauthaubot/backend')

from app.services.search_service_v4 import SearchServiceV4

# Create service instance
service = SearchServiceV4()

# Test search
result = service.search("cải thiện lưu thông", top_k=1)

print(f"Total results: {result.total}")
if result.bids:
    first = result.bids[0]
    print(f"\nFirst result:")
    print(f"  mongo_id: {first.get('mongo_id')}")
    print(f"  _score: {first.get('_score')}")
    print(f"  rrf_score: {first.get('rrf_score')}")
    print(f"  score: {first.get('score')}")
    print(f"  bid_no: {first.get('bidNo')}")
