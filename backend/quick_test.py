#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phân tích chi tiết test failures và timing bottlenecks"""

import json
from collections import defaultdict

# Đọc raw analysis turns
fails_by_field = defaultdict(list)
latencies = []
timing_breakdown = defaultdict(list)

with open('test_v4_comprehensive/raw_analysis_turns.jsonl', 'r', encoding='utf-8') as f:
    for i, line in enumerate(f, 1):
        data = json.loads(line)
        case_id = data.get('case_id', i)
        query = data.get('query', '')
        latency_ms = data.get('latency_ms', 0)
        latencies.append(latency_ms)

        metadata = data.get('metadata', {})
        timings = metadata.get('timings', {}) if metadata else {}

        # Thu thập timing cho mỗi case
        if timings:
            timing_breakdown['fastpath'].append(timings.get('fastpath', 0))
            timing_breakdown['llm_analysis'].append(timings.get('llm_analysis', 0))
            timing_breakdown['search'].append(timings.get('search', 0))
            timing_breakdown['rerank'].append(timings.get('rerank', 0))
            timing_breakdown['fetch_final'].append(timings.get('fetch_final', 0))

            # Branch info nếu có
            branch = timings.get('branch_info', {})
            if branch:
                timing_breakdown['bm25_count'].append(branch.get('bm25_count', 0))
                timing_breakdown['vector_count'].append(branch.get('vector_count', 0))

        # Thu thập failures
        result = data.get('result', {})
        for field, verdict in result.items():
            if isinstance(verdict, dict) and verdict.get('verdict') == 'fail':
                fails_by_field[field].append({
                    'case_id': case_id,
                    'query': query,
                    'expected': verdict.get('expected'),
                    'got': verdict.get('got'),
                    'latency_ms': latency_ms,
                    'timings': timings
                })

print("=" * 80)
print("PHÂN TÍCH TIMING BOTTLENECK")
print("=" * 80)

# Timing statistics
for component in ['fastpath', 'llm_analysis', 'search', 'rerank', 'fetch_final']:
    times = timing_breakdown[component]
    if times:
        avg = sum(times) / len(times)
        p50 = sorted(times)[len(times)//2]
        p95 = sorted(times)[int(len(times)*0.95)]
        print(f"\n{component.upper()}:")
        print(f"  Avg: {avg:.0f}ms | p50: {p50:.0f}ms | p95: {p95:.0f}ms | max: {max(times):.0f}ms")

# Branch counts
if timing_breakdown['bm25_count']:
    bm25 = timing_breakdown['bm25_count']
    vector = timing_breakdown['vector_count']
    print(f"\nBRANCH COUNTS:")
    print(f"  BM25: avg={sum(bm25)/len(bm25):.1f}, max={max(bm25)}")
    print(f"  Vector: avg={sum(vector)/len(vector):.1f}, max={max(vector)}")

print("\n" + "=" * 80)
print("PHÂN TÍCH FAILURES BY FIELD")
print("=" * 80)

for field in sorted(fails_by_field.keys(), key=lambda x: len(fails_by_field[x]), reverse=True):
    cases = fails_by_field[field]
    print(f"\n{'#' * 3} {field.upper()}: {len(cases)} lỗi")

    for idx, c in enumerate(cases[:3], 1):  # Top 3 per field
        print(f"\n  [{idx}] Case #{c['case_id']}")
        print(f"      Query: {c['query'][:80]}")
        print(f"      Expected: {c['expected']}")
        print(f"      Got: {c['got']}")
        print(f"      Latency: {c['latency_ms']}ms")

        if c['timings']:
            t = c['timings']
            print(f"      Breakdown: llm={t.get('llm_analysis',0):.0f}ms + search={t.get('search',0):.0f}ms + rerank={t.get('rerank',0):.0f}ms")

print("\n" + "=" * 80)
print("OVERALL LATENCY")
print("=" * 80)
print(f"Total cases: {len(latencies)}")
print(f"p50: {sorted(latencies)[len(latencies)//2]:.0f}ms")
print(f"p95: {sorted(latencies)[int(len(latencies)*0.95)]:.0f}ms")
print(f"max: {max(latencies):.0f}ms")
