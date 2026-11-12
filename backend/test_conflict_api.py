import requests
import json

url = "http://localhost:8000/search/v4"
payload = {
    "query": "tư vấn xây lắp",
    "top_k": 10,
    "session_id": "test_conflict"
}

resp = requests.post(url, json=payload)
print(f"Status: {resp.status_code}")

with open("conflict_api_response.json", "w", encoding="utf-8") as f:
    json.dump(resp.json(), f, ensure_ascii=False, indent=2)

print("Response saved to conflict_api_response.json")
