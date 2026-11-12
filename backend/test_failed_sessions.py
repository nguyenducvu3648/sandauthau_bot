"""Test lại các sessions failed."""
import json
import sys
import io
from pathlib import Path
from test_v4_sessions import call_search_v4, get_session_state

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# Sessions cần test lại
FAILED_SESSIONS = ["s01_pagination", "s02_reference_focus", "s04_filter_merge"]

def load_session(session_id: str):
    """Load 1 session từ golden file."""
    path = Path(__file__).parent / "test_v4_comprehensive" / "golden_sessions_seed.jsonl"
    with open(path, encoding="utf-8") as f:
        for line in f:
            case = json.loads(line.strip())
            if case["session_id"] == session_id:
                return case
    return None

def test_session(case):
    """Test 1 session, in kết quả chi tiết."""
    session_id = case["session_id"]
    turns = case["turns"]

    print(f"\n=== {session_id} ===")
    passed = 0

    for idx, turn in enumerate(turns, 1):
        query = turn["query"]
        expect = turn.get("expect", {})

        try:
            resp = call_search_v4(query, session_id)
            state = get_session_state(session_id)

            failures = []

            # Check scope
            if "scope" in expect and resp.get("scope") != expect["scope"]:
                failures.append(f"scope: expect={expect['scope']}, got={resp.get('scope')}")

            # Check no_new_search
            if "no_new_search" in expect and resp.get("no_new_search") != expect["no_new_search"]:
                failures.append(f"no_new_search: expect={expect['no_new_search']}, got={resp.get('no_new_search')}")

            # Check focus_rank
            if "focus_rank" in expect and resp.get("focus_rank") != expect["focus_rank"]:
                failures.append(f"focus_rank: expect={expect['focus_rank']}, got={resp.get('focus_rank')}")

            # Check offset
            if "session_state" in expect and "offset" in expect["session_state"]:
                got_offset = state.get("offset", 0)
                if got_offset != expect["session_state"]["offset"]:
                    failures.append(f"offset: expect={expect['session_state']['offset']}, got={got_offset}")

            # Check filters
            if "session_state" in expect and "filters" in expect["session_state"]:
                exp_filters = expect["session_state"]["filters"]
                got_filters = state.get("filters", {})
                for key in set(exp_filters.keys()) | set(got_filters.keys()):
                    if exp_filters.get(key) != got_filters.get(key):
                        failures.append(f"filters.{key}: expect={exp_filters.get(key)}, got={got_filters.get(key)}")

            if failures:
                print(f"  Turn {idx} [{query}]: FAIL")
                for f in failures:
                    print(f"    - {f}")
            else:
                print(f"  Turn {idx} [{query}]: PASS")
                passed += 1

        except Exception as e:
            print(f"  Turn {idx} [{query}]: ERROR - {e}")

    print(f"  Result: {passed}/{len(turns)} passed")
    return passed, len(turns)

def main():
    total_passed = 0
    total_turns = 0

    for sid in FAILED_SESSIONS:
        case = load_session(sid)
        if case:
            p, t = test_session(case)
            total_passed += p
            total_turns += t

    print(f"\n=== Overall: {total_passed}/{total_turns} ({total_passed/total_turns*100:.1f}%) ===")

if __name__ == "__main__":
    main()
