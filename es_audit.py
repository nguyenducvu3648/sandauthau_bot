#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""es_audit.py - Kiểm tra index Elasticsearch phục vụ chatbot đấu thầu. CHỈ ĐỌC.

Chạy (PowerShell), không dán mật khẩu vào chat hay báo cáo:
  $env:ES_URL   = "https://localhost:9200"
  $env:ES_USER  = "<user>"            # hoặc dùng $env:ES_API_KEY = "<api key base64>"
  $env:ES_PASS  = "<mật khẩu>"
  $env:ES_INDEX = "dauthaus_prod_526k_v2"
  $env:ES_VERIFY = "0"                # chỉ khi chứng chỉ tự ký ở môi trường local
  python es_audit.py --provinces path\\to\\provinces.json --out es_audit_report.md

Tên trường mặc định có thể đổi bằng tham số (xem --help). Báo cáo ghi UTF-8.
"""
import argparse
import json
import os
import sys
import unicodedata

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("Cần cài thư viện requests:  pip install requests")

OUT = []


def emit(s=""):
    OUT.append(str(s))
    print(s)


def es(method, path, body=None):
    """Gọi ES. Trả về (status, json, headers). Có thể thay thế khi chạy thử."""
    base = os.environ.get("ES_URL", "https://localhost:9200").rstrip("/")
    headers = {}
    auth = None
    if os.environ.get("ES_API_KEY"):
        headers["Authorization"] = "ApiKey " + os.environ["ES_API_KEY"]
    elif os.environ.get("ES_USER"):
        auth = (os.environ["ES_USER"], os.environ.get("ES_PASS", ""))
    verify = os.environ.get("ES_VERIFY", "1") != "0"
    if not verify:
        requests.packages.urllib3.disable_warnings()
    r = requests.request(method, base + path, json=body, auth=auth,
                         headers=headers, verify=verify, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {"_raw": r.text[:500]}
    return r.status_code, data, dict(r.headers)


# ---------- tiện ích ----------
def norm(s):
    s = str(s).lower().replace("đ", "d")
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def core_name(s):
    t = norm(s)
    for p in ("tinh ", "thanh pho ", "tp. ", "tp "):
        if t.startswith(p):
            t = t[len(p):]
    return t.strip()


def prop(props, dotted):
    cur = {"properties": props}
    for part in dotted.split("."):
        nxt = cur.get("properties", {}).get(part) or cur.get("fields", {}).get(part)
        if nxt is None:
            return None
        cur = nxt
    return cur


def kw(props, name):
    """Tên trường dùng được cho terms/sort (keyword)."""
    p = prop(props, name)
    if p and p.get("type") == "keyword":
        return name
    if p and "keyword" in p.get("fields", {}):
        return name + ".keyword"
    return name


def err_reason(d):
    e = d.get("error")
    if isinstance(e, dict):
        rc = e.get("root_cause") or [{}]
        return rc[0].get("reason") or e.get("reason") or str(e)[:300]
    return str(e)[:300] if e else ""


def count(index, query=None):
    body = {"query": query} if query else None
    st, d, _ = es("POST", f"/{index}/_count", body)
    if st == 200:
        return d.get("count")
    return None


# ---------- các bước kiểm tra ----------
def step_info():
    st, d, _ = es("GET", "/")
    emit("## 1. Phiên bản và kết nối")
    if st != 200:
        emit(f"- Lỗi kết nối: HTTP {st} - {err_reason(d) or d}")
        emit("- Gợi ý: kiểm tra https/http, tài khoản (ES_USER/ES_PASS hoặc ES_API_KEY), ES_VERIFY.")
        return False
    v = d.get("version", {})
    emit(f"- Cluster: {d.get('cluster_name')} | Elasticsearch {v.get('number')} "
         f"(lucene {v.get('lucene_version')})")
    return True


def step_mapping(index, args):
    emit("\n## 2. Mapping các trường chính")
    st, data, _ = es("GET", f"/{index}/_mapping")
    if st != 200:
        emit(f"- Không đọc được mapping: HTTP {st} - {err_reason(data)}")
        return None
    m = next(iter(data.values()))
    props = m.get("mappings", {}).get("properties", {})
    names = [args.date_field, args.close_field, args.code_field, args.price_field,
             args.invest_field, args.vector_field, args.text_field, "locations"]
    for n in names:
        p = prop(props, n)
        if p is None:
            emit(f"- `{n}`: KHÔNG có trong mapping")
            continue
        extra = ""
        if p.get("type") == "dense_vector":
            extra = (f" dims={p.get('dims')} index={p.get('index')} "
                     f"similarity={p.get('similarity')}")
        if p.get("type") in ("date",):
            extra = f" format={p.get('format')}"
        sub = ""
        if "fields" in p:
            sub = " fields=" + ",".join(p["fields"].keys())
        emit(f"- `{n}`: type={p.get('type', 'object')}{extra}{sub}")
    loc = prop(props, "locations")
    if loc:
        emit(f"  - locations.type = {loc.get('type', 'object')} "
             f"(nested = filter/aggregation phải dùng nested)")
        for k, v in (loc.get("properties") or {}).items():
            emit(f"  - locations.{k}: {v.get('type')}")
    return props


def step_coverage(index, props, args):
    emit("\n## 3. Độ phủ trường (số gói thiếu từng trường)")
    total = count(index)
    emit(f"- Tổng số gói (_count): {total}")
    if total is None:
        emit("- Không đếm được")
        return total
    checks = [args.code_field, args.date_field, args.close_field, args.price_field,
              args.invest_field, args.text_field, args.vector_field]
    for f in checks:
        c = count(index, {"exists": {"field": f}})
        if c is None:
            emit(f"- `{f}`: không đếm được (kiểu trường có thể không hỗ trợ exists)")
        else:
            miss = total - c
            emit(f"- `{f}`: có {c} | thiếu {miss} ({miss / total:.1%})")
    loc = prop(props, "locations")
    if loc and loc.get("type") == "nested":
        q = {"nested": {"path": "locations",
                        "query": {"exists": {"field": "locations.provCode"}}}}
        c = count(index, q)
    elif loc:
        c = count(index, {"exists": {"field": "locations.provCode"}})
    else:
        c = count(index, {"exists": {"field": "provCode"}})
    if c is not None:
        miss = total - c
        emit(f"- mã tỉnh (provCode): có {c} | thiếu {miss} ({miss / total:.1%}) "
             f"-> gói thiếu mã tỉnh không bao giờ xuất hiện khi lọc địa điểm")
    emit("- Lưu ý: gói thiếu embedding không tìm được bằng vector search.")
    return total


def step_invest(index, props, args, total):
    emit("\n## 4. Loại gói thầu (investField)")
    f = kw(props, args.invest_field)
    body = {"size": 0, "aggs": {
        "v": {"terms": {"field": f, "size": 30}},
        "miss": {"missing": {"field": f}}}}
    st, d, _ = es("POST", f"/{index}/_search", body)
    if st != 200:
        emit(f"- Lỗi: HTTP {st} - {err_reason(d)}")
        return
    s = 0
    for b in d["aggregations"]["v"]["buckets"]:
        emit(f"- {b['key']}: {b['doc_count']}")
        s += b["doc_count"]
    miss = d["aggregations"]["miss"]["doc_count"]
    emit(f"- (thiếu trường): {miss}")
    emit(f"- Tổng các nhóm + thiếu = {s + miss}" +
         (f" | tổng index = {total}" if total is not None else ""))


def step_provinces(index, props, args):
    emit("\n## 5. Bảng mã tỉnh trong ES")
    loc = prop(props, "locations")
    nested = bool(loc and loc.get("type") == "nested")
    if nested:
        code_f = kw(props, "locations.provCode")
        name_f = kw(props, "locations.provName")
        body = {"size": 0, "aggs": {"n": {"nested": {"path": "locations"}, "aggs": {
            "codes": {"terms": {"field": code_f, "size": 300}, "aggs": {
                "names": {"terms": {"field": name_f, "size": 3}},
                "docs": {"reverse_nested": {}}}}}}}}
    else:
        top = prop(props, "provCode") is not None
        code_f = kw(props, "provCode" if top else "locations.provCode")
        name_f = kw(props, "provName" if top else "locations.provName")
        body = {"size": 0, "aggs": {"codes": {"terms": {"field": code_f, "size": 300},
                                               "aggs": {"names": {"terms": {"field": name_f, "size": 3}}}}}}
    st, d, _ = es("POST", f"/{index}/_search", body)
    if st != 200:
        emit(f"- Lỗi: HTTP {st} - {err_reason(d)}")
        return {}
    aggs = d["aggregations"]
    buckets = (aggs["n"]["codes"]["buckets"] if nested else aggs["codes"]["buckets"])
    table = {}
    for b in buckets:
        docs = b["docs"]["doc_count"] if nested else b["doc_count"]
        names = [(x["key"], x["doc_count"]) for x in b["names"]["buckets"]]
        table[str(b["key"])] = {"docs": docs, "names": names}
    emit(f"- Số mã tỉnh khác nhau: {len(table)}")
    emit("\n| mã | số gói | tên trong ES (top) |\n|---|---|---|")
    for code, v in sorted(table.items(), key=lambda kv: -kv[1]["docs"]):
        nm = "; ".join(f"{n} ({c})" for n, c in v["names"])
        emit(f"| {code} | {v['docs']} | {nm} |")
    return table


def load_provinces(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and isinstance(data.get("provinces"), (dict, list)):
        data = data["provinces"]
    entries = []

    def codes_of(e):
        if e.get("codes"):
            return [str(c) for c in e["codes"]]
        if e.get("code"):
            return [str(e["code"])]
        return []

    if isinstance(data, dict):
        for name, e in data.items():
            if isinstance(e, dict):
                entries.append((name, codes_of(e)))
    elif isinstance(data, list):
        for e in data:
            if isinstance(e, dict):
                entries.append((e.get("name") or e.get("provName") or "", codes_of(e)))
    return entries


def step_compare(table, path, total):
    emit("\n## 6. So sánh provinces.json với ES")
    try:
        entries = load_provinces(path)
    except Exception as ex:  # noqa: BLE001
        emit(f"- Không đọc được {path}: {ex}")
        return
    emit(f"- Số mục trong file: {len(entries)} | số mã trong ES: {len(table)}")
    file_codes = {}
    for name, codes in entries:
        for c in codes:
            file_codes.setdefault(c, []).append(name)

    emit("\n**Mã có gói trong ES nhưng KHÔNG thuộc mục nào trong file** "
         "(các gói này không tìm được theo địa điểm):")
    unmapped = {c: v for c, v in table.items() if c not in file_codes and v["docs"] > 0}
    if not unmapped:
        emit("- (không có)")
    tot_unmapped = 0
    for c, v in sorted(unmapped.items(), key=lambda kv: -kv[1]["docs"]):
        nm = "; ".join(f"{n} ({k})" for n, k in v["names"])
        emit(f"- {c}: {v['docs']} gói | tên ES: {nm}")
        tot_unmapped += v["docs"]
    if total:
        emit(f"- Tổng gói thuộc mã chưa có chủ: {tot_unmapped} ({tot_unmapped / total:.2%} index; "
             f"gói nhiều địa điểm có thể đếm trùng)")

    emit("\n**Mục trong file không có mã nào, hoặc mã đầu không có gói trong ES:**")
    bad = 0
    for name, codes in entries:
        if not codes:
            emit(f"- {name}: không có mã")
            bad += 1
        elif codes[0] not in table or table[codes[0]]["docs"] == 0:
            emit(f"- {name}: mã đầu {codes[0]} có 0 gói trong ES")
            bad += 1
    if bad == 0:
        emit("- (không có)")

    emit("\n**Tên tỉnh trong file khác tên trong ES (cùng mã đầu):**")
    mism = 0
    for name, codes in entries:
        if codes and codes[0] in table and table[codes[0]]["names"]:
            es_name = table[codes[0]]["names"][0][0]
            a, b = core_name(name), core_name(es_name)
            if a != b and a not in b and b not in a:
                emit(f"- {name} (mã {codes[0]}) <-> ES: {es_name}")
                mism += 1
    if mism == 0:
        emit("- (không có)")

    dups = {c: n for c, n in file_codes.items() if len(n) > 1}
    emit("\n**Mã bị dùng cho nhiều mục trong file:**")
    if not dups:
        emit("- (không có)")
    for c, n in dups.items():
        emit(f"- {c}: {', '.join(n)}")


def step_bidcode(index, props, args, total):
    emit("\n## 7. Tính duy nhất của mã gói thầu")
    f = kw(props, args.code_field)
    body = {"size": 0, "aggs": {"u": {"cardinality": {"field": f, "precision_threshold": 40000}}}}
    st, d, _ = es("POST", f"/{index}/_search", body)
    if st != 200:
        emit(f"- Lỗi: HTTP {st} - {err_reason(d)}")
        return
    u = d["aggregations"]["u"]["value"]
    emit(f"- Số mã khác nhau (xấp xỉ khi lớn hơn 40.000): {u} | tổng gói: {total}")
    emit("- Nếu số mã < số gói thì có mã trùng giữa các thông báo; "
         "đừng dùng bidCode làm khóa duy nhất cho RRF hoặc sort phụ khi chưa xử lý trùng.")


def step_sort(index, props, args):
    emit("\n## 8. Thử các kiểu sort (kiểm tra có lỗi 400 hay cảnh báo không)")
    code_kw = kw(props, args.code_field)
    d_f = args.date_field
    tests = [
        ("sort ngày có time_zone + _id (cách đang dùng)",
         [{d_f: {"order": "desc", "time_zone": "+07:00"}}, {"_id": "asc"}]),
        ("sort ngày + _id",
         [{d_f: {"order": "desc"}}, {"_id": "asc"}]),
        ("sort ngày (missing last) + khóa phụ mã gói thầu",
         [{d_f: {"order": "desc", "missing": "_last"}}, {code_kw: {"order": "asc"}}]),
    ]
    for label, sort in tests:
        body = {"size": 3, "_source": [args.code_field, d_f], "sort": sort}
        st, d, h = es("POST", f"/{index}/_search", body)
        warn = h.get("Warning") or h.get("warning") or ""
        if st != 200:
            emit(f"- [{label}] -> HTTP {st}: {err_reason(d)}")
        else:
            vals = [x.get("_source", {}).get(d_f) for x in d["hits"]["hits"]]
            emit(f"- [{label}] -> OK, 3 gói đầu có {d_f} = {vals}" +
                 (f" | CẢNH BÁO: {warn[:200]}" if warn else ""))


def step_samples(index, args):
    emit("\n## 9. Mẫu giá trị ngày thực tế (kiểm tra có offset múi giờ không)")
    body = {"size": 3, "_source": [args.code_field, args.date_field, args.close_field]}
    st, d, _ = es("POST", f"/{index}/_search", body)
    if st != 200:
        emit(f"- Lỗi: HTTP {st} - {err_reason(d)}")
        return
    for h in d["hits"]["hits"]:
        emit(f"- {h.get('_source')}")
    emit("- Giá trị không có offset (không có 'Z' hoặc '+07:00') sẽ bị ES coi là UTC. "
         "Đối chiếu một gói với trang gốc để biết đó là giờ Việt Nam hay UTC.")


def run(args):
    index = args.index or os.environ.get("ES_INDEX")
    if not index:
        sys.exit("Thiếu tên index: đặt ES_INDEX hoặc dùng --index")
    emit("# Báo cáo kiểm tra Elasticsearch")
    emit(f"- Index: `{index}`")
    if not step_info():
        return
    props = step_mapping(index, args)
    if props is None:
        return
    total = step_coverage(index, props, args)
    step_invest(index, props, args, total)
    table = step_provinces(index, props, args)
    if args.provinces and table:
        step_compare(table, args.provinces, total)
    step_bidcode(index, props, args, total)
    step_sort(index, props, args)
    step_samples(index, args)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write("\n".join(OUT) + "\n")
        print(f"\nĐã ghi báo cáo: {args.out}")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Kiểm tra index ES (chỉ đọc)")
    ap.add_argument("--index")
    ap.add_argument("--provinces", help="đường dẫn provinces.json để so sánh")
    ap.add_argument("--out", help="ghi báo cáo ra file UTF-8")
    ap.add_argument("--date-field", default="publicDate")
    ap.add_argument("--close-field", default="bidCloseDate")
    ap.add_argument("--code-field", default="bidCode")
    ap.add_argument("--price-field", default="bidPrice")
    ap.add_argument("--invest-field", default="investField")
    ap.add_argument("--vector-field", default="embedding")
    ap.add_argument("--text-field", default="search_text")
    run(ap.parse_args())


if __name__ == "__main__":
    main()
