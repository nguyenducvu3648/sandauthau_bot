"""Phase 4 answer grounding and citation audit."""
from __future__ import annotations
import json, re, sys, time
from pathlib import Path
import requests

BASE_URL = "http://127.0.0.1:8000"
REPORT = Path(__file__).with_name("phase4_grounding_report.json")
CASES = [
    "gói thầu xây dựng ở Hà Nội",
    "thiết bị y tế ở Bắc Ninh năm 2023",
    "gói thầu đang mở thầu ở Đà Nẵng",
    "mua sắm máy tính và phần mềm",
    "ISO 9001",
    "gói thầu không tìm thấy với mã 99/9999/ZZ",
]


def events_for(query: str, index: int):
    response = requests.post(
        f"{BASE_URL}/search/v4/answer",
        json={"query": query, "session_id": f"phase4_grounding_{index}"},
        timeout=20,
    )
    events = []
    for line in response.text.splitlines():
        if not line.startswith("data: "):
            continue
        try:
            events.append(json.loads(line[6:]))
        except json.JSONDecodeError:
            pass
    return response, events


def audit(query: str, index: int):
    started = time.perf_counter()
    response, events = events_for(query, index)
    metadata = next((event for event in events if event.get("type") == "metadata"), {})
    chunks = "".join(event.get("content", "") for event in events if event.get("type") == "chunk")
    citations = "".join(event.get("content", "") for event in events if event.get("type") == "citations")
    docs = metadata.get("docs") or []
    citation_ids = [int(value) for value in re.findall(r"\[(\d+)\]", citations)]
    unique_ids = sorted(set(citation_ids))
    valid_ids = all(1 <= value <= len(docs) for value in unique_ids)
    citation_names = []
    for value in unique_ids:
        if 1 <= value <= len(docs):
            citation_names.append(docs[value - 1].get("bid_name", ""))
    citations_present = bool(citations.strip()) if unique_ids else True
    sensitive = any(token in (chunks + citations).lower() for token in ("api_key", "traceback", "exception:"))
    types = [event.get("type") for event in events]
    passed = (
        response.status_code == 200
        and types[:1] == ["metadata"]
        and types[-1:] == ["done"]
        and not sensitive
        and valid_ids
        and citations_present
    )
    return {
        "query": query,
        "passed": passed,
        "status": response.status_code,
        "event_types": types,
        "docs": len(docs),
        "citation_ids": unique_ids,
        "valid_citation_ids": valid_ids,
        "citation_content_present": citations_present,
        "sensitive_content": sensitive,
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        "answer_preview": chunks[:300],
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    results = [audit(query, index) for index, query in enumerate(CASES, 1)]
    passed = sum(result["passed"] for result in results)
    report = {"phase": "4-grounding", "passed": passed, "total": len(results), "pass_rate": round(passed / len(results) * 100, 2), "results": results}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Phase 4 grounding: {passed}/{len(results)} ({report['pass_rate']}%)")
    for result in results:
        print(f"{'PASS' if result['passed'] else 'FAIL'} | {result['query']} | citations={result['citation_ids']} | {result['elapsed_ms']}ms")
    print(f"Report: {REPORT}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())

