import json
import requests
import time

BASE_URL = 'http://localhost:8000'

cases = []
with open('golden_analysis_seed.jsonl', 'r', encoding='utf-8') as f:
    for line in f:
        if line.strip():
            cases.append(json.loads(line))

print(f'Loaded {len(cases)} cases')

results = []
for i, case in enumerate(cases, 1):
    query = case['query']
    session_id = f'test-{i}'

    if i % 10 == 0:
        print(f'Progress: {i}/{len(cases)}')

    start = time.time()
    try:
        resp = requests.post(
            f'{BASE_URL}/search/v4/answer',
            json={'query': query, 'session_id': session_id},
            stream=True,
            timeout=30
        )

        metadata = None
        for line in resp.iter_lines(decode_unicode=True):
            if line and line.startswith('data: '):
                data = json.loads(line[6:])
                if data.get('type') == 'metadata':
                    metadata = data
                    break

        elapsed = int((time.time() - start) * 1000)
        results.append({
            'case_id': i,
            'query': query,
            'expected': case.get('expected', {}),
            'metadata': metadata,
            'latency_ms': elapsed
        })

    except Exception as e:
        results.append({
            'case_id': i,
            'query': query,
            'expected': case.get('expected', {}),
            'metadata': None,
            'error': str(e)
        })

with open('raw_analysis_turns.jsonl', 'w', encoding='utf-8') as f:
    for r in results:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')

pass_count = fail_count = 0
field_stats = {}

for r in results:
    exp = r.get('expected', {})
    meta = r.get('metadata')

    if not meta:
        fail_count += 1
        continue

    case_pass = True
    for field, exp_val in exp.items():
        if field not in field_stats:
            field_stats[field] = {'pass': 0, 'fail': 0}

        act_val = meta.get(field)

        if field == 'filters':
            matches = act_val == exp_val
        elif field == 'topic':
            act_val = meta.get('topic') or meta.get('search_query', '')
            matches = exp_val.lower() in str(act_val).lower() if act_val else False
        else:
            matches = act_val == exp_val

        if matches:
            field_stats[field]['pass'] += 1
        else:
            field_stats[field]['fail'] += 1
            case_pass = False

    if case_pass:
        pass_count += 1
    else:
        fail_count += 1

latencies = [r['latency_ms'] for r in results if 'latency_ms' in r]
latencies.sort()
p50 = latencies[len(latencies)//2] if latencies else 0
p95 = latencies[int(len(latencies)*0.95)] if latencies else 0

with open('analysis_report.txt', 'w', encoding='utf-8') as f:
    f.write('=== TEST REPORT ===\n\n')
    f.write(f'Total: {len(cases)}\n')
    f.write(f'Pass: {pass_count} ({pass_count*100/len(cases):.1f}%)\n')
    f.write(f'Fail: {fail_count} ({fail_count*100/len(cases):.1f}%)\n\n')
    f.write('=== FIELD ACCURACY ===\n')
    for field, stats in sorted(field_stats.items()):
        total = stats['pass'] + stats['fail']
        acc = stats['pass'] * 100 / total if total > 0 else 0
        f.write(f'{field}: {stats["pass"]}/{total} ({acc:.1f}%)\n')
    f.write(f'\n=== LATENCY ===\n')
    f.write(f'p50: {p50} ms\np95: {p95} ms\n')

print(f'\nDone: {pass_count}/{len(cases)} pass ({pass_count*100/len(cases):.1f}%)')
