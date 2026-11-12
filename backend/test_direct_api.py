"""Test API trực tiếp để debug."""
import requests
import json

url = "http://localhost:8000/search/v4"
payload = {"query": "cải thiện lưu thông", "top_k": 3}

try:
    resp = requests.post(url, json=payload, timeout=30)

    with open("direct_api_debug.txt", "w", encoding="utf-8") as f:
        f.write(f"Status: {resp.status_code}\n")
        f.write(f"Headers: {dict(resp.headers)}\n\n")

        if resp.status_code == 200:
            data = resp.json()
            f.write(f"Parsed JSON keys: {list(data.keys())}\n")
            f.write(f"Methods used: {data.get('methods_used')}\n")
            f.write(f"Total: {data.get('total')}\n")
            f.write(f"Results count: {len(data.get('results', []))}\n\n")

            if data.get('timings'):
                f.write(f"Timings keys: {list(data['timings'].keys())}\n")
                if 'branch_info' in data['timings']:
                    f.write(f"\nBranch info:\n")
                    f.write(json.dumps(data['timings']['branch_info'], indent=2, ensure_ascii=False))
                    f.write("\n")

            if data.get('results'):
                f.write(f"\nFirst result:\n")
                f.write(json.dumps(data['results'][0], indent=2, ensure_ascii=False))
        else:
            f.write(f"Error body:\n{resp.text}")

    print("Debug info written to direct_api_debug.txt")
except Exception as e:
    with open("direct_api_debug.txt", "w", encoding="utf-8") as f:
        f.write(f"Error: {type(e).__name__}: {e}\n")
    print(f"Error written to direct_api_debug.txt")

