import json

with open('test_hard_queries_report.json', encoding='utf-8') as f:
    report = json.load(f)

fixable = ['multi_filter', 'rare_term', 'long_query', 'conflict']

print('=== QUERIES FAIL CO THE FIX ===\n')
for d in report['details']:
    if not d['passed'] and d['category'] in fixable:
        print(f"{d['query_id']} ({d['category']})")
        print(f"  Q: {d['query'][:65]}")
        failed = [k for k, v in d.get('checks', {}).items() if not v]
        print(f"  Failed: {failed}")
        print(f"  Total: {d['total']}")
        print()
