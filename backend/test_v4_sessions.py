"""Phase 2: Session management test runner."""
import json
import requests
from pathlib import Path
from typing import Dict, Any, List

BASE_URL = "http://127.0.0.1:8000"

def call_search_v4(query: str, session_id: str = None, top_k: int = 10) -> Dict[str, Any]:
    """Gọi /search/v4 POST."""
    payload = {"query": query, "top_k": top_k}
    if session_id:
        payload["session_id"] = session_id
    resp = requests.post(f"{BASE_URL}/search/v4", json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()

def get_session_state(session_id: str) -> Dict[str, Any]:
    """Lấy state phiên từ /session/{session_id}."""
    resp = requests.get(f"{BASE_URL}/session/{session_id}", timeout=10)
    if resp.status_code == 404:
        return {}
    resp.raise_for_status()
    return resp.json()

def load_golden_sessions() -> List[Dict[str, Any]]:
    """Load golden_sessions_seed.jsonl."""
    path = Path(__file__).parent / "test_v4_comprehensive" / "golden_sessions_seed.jsonl"
    cases = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    return cases

def run_session_test(case: Dict[str, Any]) -> Dict[str, Any]:
    """Chạy 1 session, trả về kết quả validate."""
    session_id = case["session_id"]
    turns = case["turns"]
    results = []

    for idx, turn in enumerate(turns, 1):
        query = turn["query"]
        expect = turn.get("expect", {})

        # __NEW_SESSION__ marker → bỏ session_id
        sid = None if query == "__NEW_SESSION__" else session_id
        if query == "__NEW_SESSION__":
            query = turns[idx]["query"] if idx < len(turns) else ""
            expect = turns[idx].get("expect", {})

        try:
            resp = call_search_v4(query, sid)
            state = get_session_state(session_id) if sid else {}

            result = {
                "turn": idx,
                "query": query,
                "pass": True,
                "failures": [],
            }

            # Validate scope
            if "scope" in expect:
                if resp.get("scope") != expect["scope"]:
                    result["pass"] = False
                    result["failures"].append(f"scope: expect={expect['scope']}, got={resp.get('scope')}")

            # Validate no_new_search
            if "no_new_search" in expect:
                if resp.get("no_new_search") != expect["no_new_search"]:
                    result["pass"] = False
                    result["failures"].append(f"no_new_search: expect={expect['no_new_search']}, got={resp.get('no_new_search')}")

            # Validate focus_rank
            if "focus_rank" in expect:
                if resp.get("focus_rank") != expect["focus_rank"]:
                    result["pass"] = False
                    result["failures"].append(f"focus_rank: expect={expect['focus_rank']}, got={resp.get('focus_rank')}")

            # Validate session_state.offset
            if "session_state" in expect and "offset" in expect["session_state"]:
                got_offset = state.get("offset", 0)
                if got_offset != expect["session_state"]["offset"]:
                    result["pass"] = False
                    result["failures"].append(f"offset: expect={expect['session_state']['offset']}, got={got_offset}")

            # Validate filters merge/overwrite/clear
            if "session_state" in expect and "filters" in expect["session_state"]:
                exp_filters = expect["session_state"]["filters"]
                got_filters = state.get("filters", {})

                # Check từng key
                for key in set(exp_filters.keys()) | set(got_filters.keys()):
                    if exp_filters.get(key) != got_filters.get(key):
                        result["pass"] = False
                        result["failures"].append(f"filters.{key}: expect={exp_filters.get(key)}, got={got_filters.get(key)}")

            results.append(result)
        except Exception as e:
            results.append({
                "turn": idx,
                "query": query,
                "pass": False,
                "failures": [f"Exception: {e}"],
            })

    passed = sum(1 for r in results if r["pass"])
    total = len(results)
    return {
        "session_id": session_id,
        "passed": passed,
        "total": total,
        "pass_rate": passed / total if total > 0 else 0,
        "results": results,
    }

def main():
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=== Phase 2: Session Management Test ===\n")

    cases = load_golden_sessions()
    all_results = []

    for case in cases:
        print(f"Running {case['session_id']}...")
        result = run_session_test(case)
        all_results.append(result)
        print(f"  {result['passed']}/{result['total']} passed ({result['pass_rate']*100:.1f}%)")

    # Tổng hợp
    total_passed = sum(r["passed"] for r in all_results)
    total_turns = sum(r["total"] for r in all_results)
    overall_rate = total_passed / total_turns if total_turns > 0 else 0

    print(f"\n=== Overall: {total_passed}/{total_turns} ({overall_rate*100:.1f}%) ===")

    # Chi tiết các lượt fail
    print("\n=== Failed Turns ===")
    for res in all_results:
        for turn in res["results"]:
            if not turn["pass"]:
                print(f"{res['session_id']} turn {turn['turn']}: {turn['query']}")
                for failure in turn["failures"]:
                    print(f"  - {failure}")

    # Ghi report
    report_path = Path(__file__).parent / "test_v4_sessions_report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\nReport: {report_path}")

if __name__ == "__main__":
    main()
