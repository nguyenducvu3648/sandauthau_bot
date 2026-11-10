"""Test canary request to debug endpoint."""
import requests
import json

url = "http://localhost:8000/search/v4/answer"
payload = {
    "query": "goi thau xay dung o Ha Noi",
    "top_k": 10,
    "session_id": "test_canary"
}

output = []
output.append("=== REQUEST ===")
output.append(f"URL: {url}")
output.append(f"Payload: {json.dumps(payload, indent=2)}")
output.append("")

try:
    response = requests.post(
        url,
        json=payload,
        headers={"Content-Type": "application/json"},
        stream=True,
        timeout=30
    )

    output.append("=== RESPONSE ===")
    output.append(f"HTTP Status: {response.status_code}")
    output.append(f"Headers: {json.dumps(dict(response.headers), indent=2)}")
    output.append("")

    if response.status_code != 200:
        output.append(f"Error body: {response.text}")
    else:
        output.append("=== SSE EVENTS ===")
        event_count = 0
        for line in response.iter_lines(decode_unicode=True):
            if line:
                output.append(f"[{event_count}] {line}")
                event_count += 1
                if event_count > 50:
                    output.append("... (truncated)")
                    break

except Exception as e:
    output.append("")
    output.append("=== EXCEPTION ===")
    output.append(f"{type(e).__name__}: {e}")

# Write to file
with open("canary_result.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print("Result written to canary_result.txt")
