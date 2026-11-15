"""Phase 4 session regression runner.

Runs the 12 golden multi-turn scenarios against the live V4 API and checks
method, scope, state isolation, filter continuity, references, and pagination.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

import requests
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_URL = "http://127.0.0.1:8000"
GOLDEN = Path(__file__).parent / "test_v4_comprehensive" / "golden_sessions_seed.jsonl"
REPORT = Path(__file__).parent / "phase4_session_report.json"


def load_cases() -> List[Dict[str, Any]]:
    return [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]


def call(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    last_error: Exception | None = None
    for _ in range(3):
        try:
            response = requests.post(f"{BASE_URL}{path}", json=payload, timeout=45)
            response.raise_for_status()
            return response.json()
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = exc
            time.sleep(1)
    if last_error:
        raise last_error
    raise RuntimeError("request failed")


def state(session_id: str) -> Dict[str, Any]:
    last_error: Exception | None = None
    for _ in range(3):
        try:
            response = requests.get(f"{BASE_URL}/search/session/{session_id}", timeout=30)
            response.raise_for_status()
            return response.json().get("state") or {}
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = exc
            time.sleep(1)
    if last_error:
        raise last_error
    return {}


def contains_topic(actual: str | None, expected: str) -> bool:
    return expected.lower() in (actual or "").lower()

def normalize_filter(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: normalize_filter(item)
            for key, item in value.items()
            if not (key == "exclude" and item == [])
        }
    if isinstance(value, list):
        return [normalize_filter(item) for item in value]
    return value


def check_turn(session_id: str, query: str, response: Dict[str, Any], expected: Dict[str, Any]) -> List[str]:
    failures: List[str] = []
    method = (response.get("methods_used") or [None])[0]
    scope = response.get("scope")
    state_view = state(session_id)

    expected_method = expected.get("method")
    compatible_methods = {"filter_sorted", "hybrid"} if expected_method == "filter_sorted" else {expected_method}
    if expected_method and method not in compatible_methods:
        failures.append(f"method expected={expected_method}, got={method}")
    if expected.get("scope") and scope != expected["scope"]:
        failures.append(f"scope expected={expected['scope']}, got={scope}")
    if expected.get("no_new_search") is True and response.get("no_new_search") is not True:
        failures.append("no_new_search expected=true")
    if expected.get("focus_rank") is not None and response.get("focus_rank") != expected["focus_rank"]:
        failures.append(f"focus_rank expected={expected['focus_rank']}, got={response.get('focus_rank')}")
    if expected.get("topic") and not contains_topic(state_view.get("topic"), expected["topic"]):
        failures.append(f"topic expected contains={expected['topic']!r}, got={state_view.get('topic')!r}")

    filters = state_view.get("filters") or response.get("filters_applied") or {}
    expected_facts = state_view.get("last_reference_facts") or {}
    for key, value in (expected.get("filters") or {}).items():
        expected_value = expected_facts.get(key) if value == "from_previous_answer" else value
        if value == "from_previous_answer" and key not in expected_facts:
            failures.append(f"filters.{key} missing reference fact")
        elif normalize_filter(filters.get(key)) != normalize_filter(expected_value):
            failures.append(f"filters.{key} expected={value!r}, got={filters.get(key)!r}")
    for key, value in (expected.get("filters_added") or {}).items():
        actual = filters.get(key)
        if isinstance(value, dict) and isinstance(actual, dict):
            if normalize_filter(actual) != normalize_filter(value):
                failures.append(f"filters_added.{key} expected={value!r}, got={actual!r}")
        elif actual != value:
            failures.append(f"filters_added.{key} expected={value!r}, got={actual!r}")

    if expected.get("location_replaced_not_added"):
        locations = (filters.get("location") or {}).get("include", [])
        if locations != ["103"]:
            failures.append(f"location was not replaced: {locations!r}")
    if expected.get("year_removed") and "year" in filters:
        failures.append("year was not removed")
    if expected.get("price_cleared") and (filters.get("price_min") or filters.get("price_max")):
        failures.append("price was not cleared")
    if expected.get("previous_state_cleared") and "101" in json.dumps(filters):
        failures.append("previous location remained after new topic")
    if expected.get("no_location_from_previous_session") and "location" in filters:
        failures.append("location leaked into new session")

    return failures


def run_case(case: Dict[str, Any]) -> Dict[str, Any]:
    session_id = f"phase4_session_{case['session_id']}_{uuid.uuid4().hex[:8]}"
    turns = case["turns"]
    results = []
    for turn_index, turn in enumerate(turns, 1):
        query = turn["query"]
        if query == "__NEW_SESSION__":
            continue
        started = time.perf_counter()
        try:
            response = call("/search/v4", {"query": query, "top_k": 10, "session_id": session_id})
            expected = turn.get("expected") or turn.get("expect") or {}
            failures = check_turn(session_id, query, response, expected)
            results.append({
                "turn": turn_index,
                "query": query,
                "passed": not failures,
                "failures": failures,
                "method": (response.get("methods_used") or [None])[0],
                "scope": response.get("scope"),
                "no_new_search": response.get("no_new_search"),
                "focus_rank": response.get("focus_rank"),
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
            })
        except Exception as exc:
            results.append({"turn": turn_index, "query": query, "passed": False, "failures": [f"{type(exc).__name__}: {exc}"]})
    passed = sum(1 for result in results if result["passed"])
    return {"session_id": case["session_id"], "passed": passed, "total": len(results), "results": results}


def main() -> int:
    cases = load_cases()
    reports = [run_case(case) for case in cases]
    passed = sum(report["passed"] for report in reports)
    total = sum(report["total"] for report in reports)
    output = {"phase": "4-session-regression", "passed": passed, "total": total, "pass_rate": round(passed / total * 100, 2), "sessions": reports}
    REPORT.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Phase 4 session regression: {passed}/{total} ({output['pass_rate']}%)")
    for report in reports:
        bad = [r for r in report["results"] if not r["passed"]]
        status = "PASS" if not bad else "FAIL"
        print(f"[{status}] {report['session_id']}: {report['passed']}/{report['total']}")
        for result in bad:
            print(f"  turn {result['turn']} {result['query']}: {'; '.join(result['failures'])}")
    print(f"Report: {REPORT}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())

