"""
Test luồng chat qua SSE: casual / tra mã / tham chiếu / status / sort / hạ cấp.
Cần backend đang chạy ở :8000.
"""
import json
import time

import httpx

API = "http://localhost:8000/search/v4/answer"

# Client dùng chung: tạo client mới mỗi request tốn ~2s trên Windows, làm sai số đo.
_client = httpx.Client(timeout=180)


def ask(query, session_id):
    """Gọi SSE, trả (metadata, answer_text, took_s)."""
    meta, parts = None, []
    t = time.time()
    with _client.stream("POST", API, json={"query": query, "top_k": 10,
                                          "session_id": session_id}) as r:
        for line in r.iter_lines():
            if not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            if ev["type"] == "metadata":
                meta = ev
            elif ev["type"] == "chunk":
                parts.append(ev["content"])
            elif ev["type"] == "error":
                parts.append(f"[ERROR {ev['content']}]")
    return meta, "".join(parts), time.time() - t


def show(tag, meta, ans, secs):
    print(f"\n{'='*78}\n{tag}")
    print(f"  method={meta['method']}  docs={len(meta['docs'])}  total={meta['total_docs']}  "
          f"intent={meta.get('intent_source')}  degraded={meta.get('degraded')}")
    print(f"  tìm docs={meta['took_ms']:.0f}ms   cả lượt (gồm viết câu trả lời)={secs:.1f}s")
    if meta.get("filters_applied"):
        print(f"  Đang lọc: {', '.join(meta['filters_applied'])}")
    if meta.get("unapplied"):
        print(f"  CHƯA áp dụng: {', '.join(meta['unapplied'])}")
    print(f"  > {ans[:260].replace(chr(10), ' ')}")


def main():
    sid = f"test_{int(time.time())}"
    fails = []

    # 1. Casual: không query ES
    m, a, s = ask("hôm nay là ngày mấy?", sid)
    show("1. Casual", m, a, s)
    if m["method"] != "casual" or m["total_docs"] != 0:
        fails.append("casual: phải method=casual, 0 docs")
    if "Lỗi LLM" in a:
        fails.append("casual: LLM lỗi")

    # 2. Tra mã gói -> 1 doc, và set focus cho lượt sau
    sid2 = f"{sid}_code"
    m, a, s = ask("thông tin gói thầu BP2300411804", sid2)
    show("2. Tra mã gói", m, a, s)
    if m["method"] != "fastpath" or len(m["docs"]) != 1:
        fails.append("code: phải fastpath, đúng 1 doc")

    # 3. Tham chiếu: KHÔNG được search lại, panel giữ đúng gói đó
    m, a, s = ask("gói đó đóng thầu khi nào?", sid2)
    show("3. Tham chiếu 'gói đó'", m, a, s)
    if m["method"] != "reference":
        fails.append(f"ref: phải method=reference, got {m['method']}")
    if len(m["docs"]) != 1:
        fails.append(f"ref: phải 1 doc, got {len(m['docs'])}")
    elif m["docs"][0]["bid_no"] != "BP2300411804":
        fails.append(f"ref: sai gói {m['docs'][0]['bid_no']}")
    # Không gọi LLM lần nào: tìm docs từ session + trả lời bằng template
    if m["took_ms"] > 300:
        fails.append(f"ref: tìm docs phải <300ms (từ session), got {m['took_ms']:.0f}ms")
    if s > 1.0:
        fails.append(f"ref: cả lượt phải <1s (template, không gọi LLM), got {s:.1f}s")

    # 4. Status: "đang mở thầu" phải lọc bidCloseDate >= hôm nay.
    # Index là data lịch sử 2023 nên rất ít gói còn hạn -> không assert số lượng,
    # chỉ assert không lọt gói đã đóng.
    sid4 = f"{sid}_open"
    m, a, s = ask("gói thầu đang mở thầu", sid4)
    show("4. Status open", m, a, s)
    if "đang mở thầu" not in (m.get("filters_applied") or []):
        fails.append("status: thiếu filter 'đang mở thầu'")
    today = time.strftime("%Y-%m-%d")
    late = [d["bid_no"] for d in m["docs"] if (d.get("bidCloseDate") or "9999")[:10] < today]
    if late:
        fails.append(f"status: {len(late)} gói đã đóng vẫn trả về")

    # 5. Sort: "đắt nhất" phải giảm dần theo giá
    sid5 = f"{sid}_sort"
    m, a, s = ask("gói thầu đắt nhất ở Hà Nội", sid5)
    show("5. Sort đắt nhất", m, a, s)
    prices = [d.get("bid_price") or 0 for d in m["docs"]]
    if prices != sorted(prices, reverse=True):
        fails.append(f"sort: giá không giảm dần: {[p/1e9 for p in prices[:4]]}")

    # 6. Phủ định: luật không hiểu -> LLM, nếu LLM chết phải báo degraded
    sid6 = f"{sid}_neg"
    m, a, s = ask("gói thầu xây lắp, không phải tư vấn", sid6)
    show("6. Phủ định", m, a, s)
    if m.get("degraded") and "Chưa áp dụng được" not in a:
        fails.append("degraded: phải nói rõ điều kiện chưa áp được trong câu trả lời")

    print(f"\n{'='*78}")
    if fails:
        print(f"FAIL {len(fails)}:")
        for f in fails:
            print(f"  - {f}")
        raise SystemExit(1)
    print("OK - 6/6 case chat flow passed")


main()
