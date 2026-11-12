"""Test category extraction."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, 'app')

from services.rule_intent import parse

tests = [
    ('gói thầu xây lắp ở Hà Nội', 'XL', []),
    ('tư vấn giám sát', 'TV', []),
    ('phi tư vấn năm 2024', 'PTV', []),
    ('hàng hóa dưới 5 tỷ', 'HH', []),
    ('xây lắp không phải tư vấn', 'XL', ['TV']),
    ('không phải tư vấn', None, ['TV']),
]

print('=== Test category extraction ===')
fail = 0
for query, want_cat, want_excl in tests:
    r = parse(query, None)
    got_cat = r['filters'].get('category')
    got_excl = r['filters'].get('category_exclude', [])

    cat_ok = got_cat == want_cat
    excl_ok = sorted(got_excl) == sorted(want_excl)

    if cat_ok and excl_ok:
        print(f'✓ "{query}"')
    else:
        print(f'❌ "{query}"')
        if not cat_ok:
            print(f'   category: got {got_cat}, want {want_cat}')
        if not excl_ok:
            print(f'   exclude: got {got_excl}, want {want_excl}')
        fail += 1

if fail == 0:
    print(f'\n✓ All {len(tests)} tests passed')
else:
    print(f'\n⚠️  {fail}/{len(tests)} tests failed')
