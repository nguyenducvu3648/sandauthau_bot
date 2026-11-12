"""Verify provName trong ES khớp với provinces.json codes."""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import json
from elasticsearch import Elasticsearch

# Load provinces.json
with open("config/provinces.json", encoding="utf-8") as f:
    provinces = json.load(f)

# Build map: code -> province name
code_to_name = {}
for name, entry in provinces.items():
    if isinstance(entry, dict):
        codes = entry.get("codes", [])
        for code in codes:
            code_to_name[code] = name

# Get all unique provName from ES
es = Elasticsearch(["http://localhost:9200"])
agg_query = {
    "size": 0,
    "aggs": {
        "unique_provnames": {
            "terms": {"field": "locations.provName.keyword", "size": 1000}
        }
    }
}

result = es.search(index="dauthaus_prod_526k_v2", body=agg_query)
buckets = result["aggregations"]["unique_provnames"]["buckets"]

print(f"=== Verify provName trong ES ===")
print(f"Tổng số provName unique trong ES: {len(buckets)}")

unknown = []
for bucket in buckets:
    prov_code = bucket["key"]
    doc_count = bucket["doc_count"]

    if prov_code not in code_to_name:
        unknown.append((prov_code, doc_count))

if unknown:
    print(f"\n⚠️  {len(unknown)} mã tỉnh trong ES KHÔNG có trong provinces.json:")
    for code, count in sorted(unknown, key=lambda x: -x[1])[:20]:
        print(f"  {code}: {count} docs")
else:
    print(f"\n✓ Tất cả {len(buckets)} mã tỉnh trong ES đều có trong provinces.json")

# Check reverse: codes in provinces.json but not in ES
print(f"\n=== Codes trong provinces.json ===")
es_codes = {b["key"] for b in buckets}
missing_in_es = []
for code in code_to_name.keys():
    if code not in es_codes:
        missing_in_es.append((code, code_to_name[code]))

if missing_in_es:
    print(f"⚠️  {len(missing_in_es)} mã trong provinces.json KHÔNG có docs trong ES:")
    for code, name in sorted(missing_in_es)[:10]:
        print(f"  {code}: {name}")
else:
    print(f"✓ Tất cả {len(code_to_name)} mã trong provinces.json đều có docs trong ES")
