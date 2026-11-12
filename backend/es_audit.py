"""ES audit: verify provName, investField, coverage, sort compatibility."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
import json
import os
from elasticsearch import Elasticsearch
from urllib3 import disable_warnings
from urllib3.exceptions import InsecureRequestWarning

disable_warnings(InsecureRequestWarning)

# Config from env
ES_URL = os.getenv("ES_URL", "https://localhost:9200")
ES_INDEX = os.getenv("ES_INDEX", "dauthaus_prod_526k_v2")
ES_USER = os.getenv("ES_USER")
ES_PASS = os.getenv("ES_PASS")
ES_API_KEY = os.getenv("ES_API_KEY")
ES_VERIFY = os.getenv("ES_VERIFY", "0") == "1"

# Auth
auth_kwargs = {}
if ES_API_KEY:
    auth_kwargs["api_key"] = ES_API_KEY
elif ES_USER and ES_PASS:
    auth_kwargs["basic_auth"] = (ES_USER, ES_PASS)

es = Elasticsearch([ES_URL], verify_certs=ES_VERIFY, **auth_kwargs)

def main(provinces_file, out_file):
    report = []

    # 1. Version and mapping
    info = es.info()
    report.append(f"# ES Audit Report\n")
    report.append(f"**ES Version:** {info['version']['number']}\n")
    report.append(f"**Index:** {ES_INDEX}\n\n")

    mapping = es.indices.get_mapping(index=ES_INDEX)
    props = mapping[ES_INDEX]['mappings']['properties']

    report.append("## Field Mapping\n")
    for field in ['publicDate', 'bidCloseDate', 'bidPrice', 'investField', 'bidCode', 'embedding']:
        if field in props:
            ftype = props[field].get('type', props[field])
            report.append(f"- `{field}`: {ftype}\n")
        else:
            report.append(f"- `{field}`: **MISSING**\n")

    locations = props.get('locations', {})
    is_nested = locations.get('type') == 'nested'
    report.append(f"- `locations`: {'nested' if is_nested else 'object'}\n")
    if is_nested and 'properties' in locations:
        prov_field = locations['properties'].get('provName', {})
        report.append(f"  - `provName`: {prov_field.get('type', prov_field)}\n")

    report.append("\n")

    # 2. Total docs
    count_resp = es.count(index=ES_INDEX)
    total_docs = count_resp['count']
    report.append(f"## Document Stats\n")
    report.append(f"**Total docs:** {total_docs:,}\n\n")

    # 3. Coverage
    report.append("## Field Coverage\n")
    for field in ['embedding', 'locations.provName', 'publicDate', 'bidCloseDate', 'bidPrice', 'investField']:
        q = {"query": {"bool": {"must_not": {"exists": {"field": field}}}}}
        missing = es.count(index=ES_INDEX, body=q)['count']
        pct = 100 * (total_docs - missing) / total_docs if total_docs else 0
        report.append(f"- `{field}`: {total_docs - missing:,}/{total_docs:,} ({pct:.1f}%)\n")
    report.append("\n")

    # 4. investField distribution
    agg_invest = {
        "size": 0,
        "aggs": {
            "by_invest": {"terms": {"field": "investField.keyword", "size": 20}}
        }
    }
    inv_result = es.search(index=ES_INDEX, body=agg_invest)
    buckets = inv_result['aggregations']['by_invest']['buckets']

    report.append("## investField Distribution\n")
    invest_total = 0
    for b in buckets:
        key = b['key'] if b.get('key') else '(missing)'
        count = b['doc_count']
        invest_total += count
        report.append(f"- `{key}`: {count:,}\n")
    report.append(f"**Sum:** {invest_total:,} (index total: {total_docs:,})\n\n")

    # 5. provName distribution
    agg_prov = {
        "size": 0,
        "aggs": {
            "prov": {"terms": {"field": "locations.provName.keyword", "size": 100}}
        }
    }
    prov_result = es.search(index=ES_INDEX, body=agg_prov)
    prov_buckets = prov_result['aggregations']['prov']['buckets']

    report.append(f"## Province Codes in ES ({len(prov_buckets)} unique)\n")

    # Load provinces.json
    with open(provinces_file, encoding='utf-8') as f:
        provinces = json.load(f)

    code_to_entry = {}
    for name, entry in provinces.items():
        if isinstance(entry, dict):
            codes = entry.get("codes", [])
            for code in codes:
                if code in code_to_entry:
                    report.append(f"⚠️  Duplicate code `{code}`: `{code_to_entry[code]}` and `{name}`\n")
                code_to_entry[code] = name

    # ES codes
    es_codes = {b['key']: b['doc_count'] for b in prov_buckets}

    # Compare
    orphan_codes = []
    for code, count in sorted(es_codes.items(), key=lambda x: -x[1])[:20]:
        owner = code_to_entry.get(code, "❌ NO OWNER")
        marker = "" if code in code_to_entry else " ⚠️"
        report.append(f"- `{code}`: {count:,} docs → {owner}{marker}\n")
        if code not in code_to_entry:
            orphan_codes.append((code, count))

    if len(prov_buckets) > 20:
        report.append(f"... +{len(prov_buckets) - 20} more codes\n")

    report.append("\n")

    if orphan_codes:
        report.append(f"### ⚠️  Orphan Codes ({len(orphan_codes)})\n")
        report.append("Codes in ES but not in provinces.json:\n")
        for code, count in orphan_codes[:10]:
            report.append(f"- `{code}`: {count:,} docs\n")
        report.append("\n")

    # Reverse: codes in provinces.json with 0 docs
    zero_codes = []
    for code, name in code_to_entry.items():
        if code not in es_codes:
            zero_codes.append((code, name))

    if zero_codes:
        report.append(f"### ⚠️  Zero-Doc Codes ({len(zero_codes)})\n")
        report.append("Codes in provinces.json but have 0 docs in ES:\n")
        for code, name in zero_codes[:10]:
            report.append(f"- `{code}`: {name}\n")
        report.append("\n")

    # 6. bidCode uniqueness
    report.append("## bidCode Uniqueness\n")
    agg_bid = {
        "size": 0,
        "aggs": {
            "dup": {
                "terms": {"field": "bidCode.keyword", "min_doc_count": 2, "size": 10}
            }
        }
    }
    bid_result = es.search(index=ES_INDEX, body=agg_bid)
    dup_buckets = bid_result['aggregations']['dup']['buckets']

    if dup_buckets:
        report.append(f"⚠️  Found {len(dup_buckets)} duplicate bidCodes:\n")
        for b in dup_buckets[:5]:
            report.append(f"- `{b['key']}`: {b['doc_count']} docs\n")
    else:
        report.append("✓ No duplicate bidCodes\n")
    report.append("\n")

    # 7. Sort compatibility test
    report.append("## Sort Compatibility Test\n")

    sort_tests = [
        ("publicDate desc + _id", [{"publicDate": {"order": "desc", "time_zone": "+07:00"}}, {"_id": "asc"}]),
        ("bidCloseDate asc + _id", [{"bidCloseDate": {"order": "asc", "time_zone": "+07:00"}}, {"_id": "asc"}]),
        ("bidPrice desc + _id", [{"bidPrice": "desc"}, {"_id": "asc"}])
    ]

    for name, sort_clause in sort_tests:
        try:
            test_q = {"query": {"match_all": {}}, "size": 1, "sort": sort_clause}
            es.search(index=ES_INDEX, body=test_q)
            report.append(f"✓ `{name}`: OK\n")
        except Exception as e:
            report.append(f"❌ `{name}`: {e}\n")

    report.append("\n")

    # 8. Date format sample
    report.append("## Date Format Sample\n")
    q = {"query": {"exists": {"field": "publicDate"}}, "size": 3, "_source": ["publicDate", "bidCloseDate"]}
    sample = es.search(index=ES_INDEX, body=q)
    for hit in sample['hits']['hits']:
        src = hit['_source']
        report.append(f"- publicDate: `{src.get('publicDate', 'N/A')}`\n")
        report.append(f"  bidCloseDate: `{src.get('bidCloseDate', 'N/A')}`\n")

    # Write report
    with open(out_file, 'w', encoding='utf-8') as f:
        f.writelines(report)

    print(f"✓ Report written to {out_file}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--provinces", required=True, help="Path to provinces.json")
    parser.add_argument("--out", default="es_audit_report.md", help="Output file")
    args = parser.parse_args()

    main(args.provinces, args.out)
