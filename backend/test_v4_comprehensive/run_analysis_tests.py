"""
Runner cho golden_analysis_seed.jsonl
Chạy 52 cases và ghi raw_turns.jsonl + report theo từng field.
"""
import json
import time
from pathlib import Path
from collections import defaultdict
from harness_v2 import call_search_api, Validator, CaseResult, TurnResult
from dataclasses import asdict

SEED_FILE = "golden_analysis_seed.jsonl"
OUTPUT_RAW = "raw_analysis_turns.jsonl"
OUTPUT_REPORT = "analysis_report.txt"

def load_cases():
    """Load test cases từ seed file."""
    cases = []
    with open(SEED_FILE, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            data = json.loads(line)
            cases.append({"case_id": i, **data})
    return cases

def run_single_case(case: dict) -> CaseResult:
    """Chạy một case."""
    query = case["query"]
    expected = case["expected"]
    session_id = f"test_analysis_{case['case_id']}"

    # Gọi API
    turn_result = call_search_api(query, session_id, top_k=10)

    # Validate
    case_result = Validator.validate_case(
        case_id=case["case_id"],
        query=query,
        expected=expected,
        turn_result=turn_result
    )

    return case_result

def main():
    output_lines = []
    output_lines.append("=== ANALYSIS TEST REPORT ===\n")

    # Load cases
    cases = load_cases()
    output_lines.append(f"Loaded {len(cases)} cases from {SEED_FILE}\n")

    # Run tests
    results = []
    raw_turns = []

    for case in cases:
        # Don't print Vietnamese to console (Windows encoding issue)
        print(f"Running case {case['case_id']}/{len(cases)}...")

        try:
            result = run_single_case(case)
            results.append(result)

            # Save raw turn
            raw_turn = {
                "case_id": result.case_id,
                "query": result.query,
                "http_status": result.turn_result.http_status,
                "metadata": result.turn_result.metadata,
                "answer": result.turn_result.answer,
                "ttfb_ms": result.turn_result.ttfb_ms,
                "total_ms": result.turn_result.total_ms,
                "error": result.turn_result.error,
                "validations": [asdict(v) for v in result.validations],
                "overall_status": result.overall_status
            }
            raw_turns.append(raw_turn)

            # Dừng nếu HTTP status != 200 hoặc metadata null
            if result.turn_result.http_status != 200:
                output_lines.append(f"\n!!! HARNESS ERROR: HTTP {result.turn_result.http_status} at case {case['case_id']}")
                output_lines.append(f"Error: {result.turn_result.error}")
                output_lines.append("STOPPING - backend not responding correctly\n")
                break

            if result.turn_result.metadata is None:
                output_lines.append(f"\n!!! HARNESS ERROR: metadata is null at case {case['case_id']}")
                output_lines.append("STOPPING - backend not returning metadata\n")
                break

        except Exception as e:
            output_lines.append(f"\n!!! EXCEPTION at case {case['case_id']}: {e}")
            break

    # Write raw turns
    with open(OUTPUT_RAW, "w", encoding="utf-8") as f:
        for turn in raw_turns:
            f.write(json.dumps(turn, ensure_ascii=False) + "\n")

    output_lines.append(f"\nRaw turns written to {OUTPUT_RAW}")

    # Aggregate results
    total = len(results)
    pass_count = sum(1 for r in results if r.overall_status == "pass")
    fail_count = sum(1 for r in results if r.overall_status == "fail")
    not_eval_count = sum(1 for r in results if r.overall_status == "not_evaluated")

    output_lines.append(f"\n=== OVERALL RESULTS ===")
    output_lines.append(f"Total cases: {total}")
    output_lines.append(f"Pass: {pass_count} ({pass_count/total*100:.1f}%)")
    output_lines.append(f"Fail: {fail_count} ({fail_count/total*100:.1f}%)")
    output_lines.append(f"Not evaluated: {not_eval_count} ({not_eval_count/total*100:.1f}%)")

    # Per-field accuracy
    field_stats = defaultdict(lambda: {"pass": 0, "fail": 0, "not_evaluated": 0})

    for result in results:
        for val in result.validations:
            field_stats[val.field][val.status] += 1

    output_lines.append(f"\n=== PER-FIELD ACCURACY ===")
    for field, stats in sorted(field_stats.items()):
        total_field = stats["pass"] + stats["fail"] + stats["not_evaluated"]
        pass_pct = stats["pass"] / total_field * 100 if total_field > 0 else 0
        output_lines.append(f"{field}: {stats['pass']}/{total_field} pass ({pass_pct:.1f}%), "
                          f"{stats['fail']} fail, {stats['not_evaluated']} not_eval")

    # Latency stats
    latencies = [r.turn_result.total_ms for r in results if r.turn_result.total_ms]
    if latencies:
        latencies.sort()
        p50 = latencies[len(latencies)//2]
        p95 = latencies[int(len(latencies)*0.95)]
        output_lines.append(f"\n=== LATENCY ===")
        output_lines.append(f"p50: {p50:.0f} ms")
        output_lines.append(f"p95: {p95:.0f} ms")
        output_lines.append(f"min: {min(latencies):.0f} ms")
        output_lines.append(f"max: {max(latencies):.0f} ms")

    # Write report
    with open(OUTPUT_REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(output_lines))

    print(f"\nReport written to {OUTPUT_REPORT}")

if __name__ == "__main__":
    main()
