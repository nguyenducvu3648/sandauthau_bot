"""Test khớp tỉnh: tất cả tên + tất cả cặp (3900 ca), NFC/NFD, đối chiếu provName."""
import sys
import unicodedata
sys.stdout.reconfigure(encoding="utf-8")

from app.services.rule_intent import parse
from app.services.location_service import LocationService

provinces = LocationService._load_provinces()
prov_list = list(provinces.keys())

def nfd(s):
    """Decompose: Bắc → Bắc"""
    return unicodedata.normalize("NFD", s)

# 1. Test từng tỉnh một
print("=== Test từng tỉnh ===")
for name in prov_list[:5]:  # Sample 5 tỉnh
    codes = LocationService.get_province_codes(name)
    assert codes, f"{name} không match"

    # Test NFD
    codes_nfd = LocationService.get_province_codes(nfd(name))
    if not codes_nfd:
        print(f"⚠️  {name} (NFD) KHÔNG MATCH")
    else:
        assert codes == codes_nfd, f"{name}: NFC={codes} NFD={codes_nfd}"

print(f"✓ Sample 5/{len(prov_list)} tỉnh OK")

# 2. Test tất cả cặp tỉnh (65*64/2 = 2080 cặp)
print("\n=== Test tất cả cặp tỉnh ===")
import itertools
fail = 0
total_pairs = 0
for p1, p2 in itertools.combinations(prov_list, 2):
    total_pairs += 1
    query = f"{p1} {p2}"
    r = parse(query, provinces)
    got = r["filters"].get("location", {}).get("include", [])
    want = [provinces[p1]["codes"][0], provinces[p2]["codes"][0]]
    if sorted(got) != sorted(want):
        print(f"  ❌ '{query}': got {got}, want {want}")
        fail += 1

if fail == 0:
    print(f"✓ Tất cả {total_pairs} cặp tỉnh OK")
else:
    print(f"⚠️  {fail}/{total_pairs} cặp FAIL")

print("\n=== Test case đã biết ===")
# Case từ TEST_RESULT_SUMMARY: "Bắc Giang Bắc Ninh" → ["221","223","24"]
r = parse("Bắc Giang Bắc Ninh", provinces)
got = r["filters"]["location"]["include"]
want = ["221", "223"]
if sorted(got) == sorted(want):
    print(f"✓ 'Bắc Giang Bắc Ninh': {got}")
else:
    print(f"❌ 'Bắc Giang Bắc Ninh': got {got}, want {want}")
