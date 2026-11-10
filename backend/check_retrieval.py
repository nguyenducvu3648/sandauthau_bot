"""Đo độ chính xác docs tìm được: gọi qua HTTP /search/v4 của server đang chạy."""
import json
import urllib.request

API = "http://localhost:8000/search/v4"

CASES = [
    ("thiết bị y tế ở Hà Nội",
     lambda d: "hà nội" in _loc(d).lower(), "địa điểm = Hà Nội"),
    ("gói thầu xây dựng trên 10 tỷ",
     lambda d: (d.get("bid_price") or 0) > 10_000_000_000, "giá > 10 tỷ"),
    ("gói thầu tư vấn giám sát ở Hải Phòng dưới 1 tỷ",
     lambda d: "hải phòng" in _loc(d).lower() and 0 < (d.get("bid_price") or 0) < 1_000_000_000,
     "Hải Phòng + giá < 1 tỷ"),
    ("mua sắm máy tính năm 2024",
     lambda d: "2024" in str(d.get("bid_open_date") or ""), "năm 2024"),
]


def _loc(d):
    locs = d.get("locations") or []
    if isinstance(locs, str):
        return locs
    out = []
    for l in locs:
        if isinstance(l, dict):
            out.append(f"{l.get('provName') or ''} {l.get('districtName') or ''}")
        else:
            out.append(str(l))
    return " ".join(out)


def search(query):
    body = json.dumps({"query": query, "top_k": 10, "session_id": "eval"}).encode()
    req = urllib.request.Request(API, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


if __name__ == "__main__":
    for query, ok, criteria in CASES:
        res = search(query)
        docs = res["results"][:10]
        hits = [ok(d) for d in docs]

        print("=" * 78)
        print(f"Q: {query}")
        print(f"   total={res['total']}  trả về={len(docs)}  {res['took_ms']:.0f}ms")
        print(f"   ĐÚNG '{criteria}': {sum(hits)}/{len(docs)}")
        for i, (d, good) in enumerate(zip(docs, hits), 1):
            p = d.get("bid_price")
            ps = f"{p/1e9:.2f}ty" if p else "N/A"
            print(f"     {'OK ' if good else 'SAI'} [{i}] {(d.get('bid_name') or '')[:50]:<50} | {ps:>9} | {_loc(d)[:28]}")
        print()
