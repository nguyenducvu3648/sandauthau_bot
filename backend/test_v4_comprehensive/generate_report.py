"""Generate report từ raw_analysis_turns.jsonl"""
import json
from collections import defaultdict

RAW_FILE = "raw_analysis_turns.jsonl"
OUTPUT = "analysis_report.txt"

# Load raw data
turns = []
with open(RAW_FILE, "r", encoding="utf-8") as f:
    for line in f:
        turns.append(json.loads(line))

output = []
output.append("=== ANALYSIS TEST REPORT ===\n")
output.append(f"Total cases: {len(turns)}\n")

# Overall status
pass_count = sum(1 for t in turns if t["overall_status"] == "pass")
fail_count = sum(1 for t in turns if t["overall_status"] == "fail")
not_eval_count = sum(1 for t in turns if t["overall_status"] == "not_evaluated")

output.append("=== OVERALL RESULTS ===")
output.append(f"Pass: {pass_count}/{len(turns)} ({pass_count/len(turns)*100:.1f}%)")
output.append(f"Fail: {fail_count}/{len(turns)} ({fail_count/len(turns)*100:.1f}%)")
output.append(f"Not evaluated: {not_eval_count}/{len(turns)} ({not_eval_count/len(turns)*100:.1f}%)\n")

# Per-field accuracy
field_stats = defaultdict(lambda: {"pass": 0, "fail": 0, "not_evaluated": 0})
for turn in turns:
    for val in turn["validations"]:
        field_stats[val["field"]][val["status"]] += 1

output.append("=== PER-FIELD ACCURACY ===")
for field in sorted(field_stats.keys()):
    stats = field_stats[field]
    total = stats["pass"] + stats["fail"] + stats["not_evaluated"]
    pass_pct = stats["pass"] / total * 100 if total > 0 else 0
    output.append(f"{field:20s}: {stats['pass']:2d}/{total:2d} pass ({pass_pct:5.1f}%), "
                  f"{stats['fail']:2d} fail, {stats['not_evaluated']:2d} not_eval")

# Latency stats
latencies = [t["total_ms"] for t in turns if t.get("total_ms")]
if latencies:
    latencies.sort()
    p50 = latencies[len(latencies)//2]
    p95 = latencies[int(len(latencies)*0.95)]
    p99 = latencies[int(len(latencies)*0.99)] if len(latencies) >= 100 else latencies[-1]

    output.append("\n=== LATENCY ===")
    output.append(f"p50: {p50:.0f} ms")
    output.append(f"p95: {p95:.0f} ms")
    output.append(f"p99: {p99:.0f} ms")
    output.append(f"min: {min(latencies):.0f} ms")
    output.append(f"max: {max(latencies):.0f} ms")

ttfb_list = [t["ttfb_ms"] for t in turns if t.get("ttfb_ms")]
if ttfb_list:
    ttfb_list.sort()
    output.append(f"\nTTFB p50: {ttfb_list[len(ttfb_list)//2]:.0f} ms")
    output.append(f"TTFB p95: {ttfb_list[int(len(ttfb_list)*0.95)]:.0f} ms")

# Failed cases
failures = [t for t in turns if t["overall_status"] == "fail"]
if failures:
    output.append("\n=== FAILED CASES (first 10) ===")
    for t in failures[:10]:
        output.append(f"\nCase {t['case_id']}: {t['query'][:60]}")
        output.append(f"  HTTP: {t['http_status']}, Error: {t.get('error', 'N/A')}")
        failed_validations = [v for v in t["validations"] if v["status"] == "fail"]
        for v in failed_validations:
            output.append(f"  - {v['field']}: expected {v['expected']}, got {v['actual']}")
            if v.get("reason"):
                output.append(f"    Reason: {v['reason']}")

# Write report
with open(OUTPUT, "w", encoding="utf-8") as f:
    f.write("\n".join(output))

print(f"Report written to {OUTPUT}")
