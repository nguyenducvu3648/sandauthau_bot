# Test Failures - Analysis Tests

**Test date:** 2026-11-09  
**Test suite:** golden_analysis_seed.jsonl (51 cases)  
**Pass rate:** 7.8% (4/51)

---

## F1: Backend metadata thiếu required fields

**Mức độ:** CRITICAL - Blocking majority of tests

**Mô tả:**  
Backend `/search/v4/answer` không trả đủ metadata fields mà test spec yêu cầu (Agent_Test_Request_V4_Sessions.md mục 3.3).

**Fields backend trả về:**
- `type`, `took_ms`, `total_docs`, `method`, `docs`, `degraded`, `unapplied`, `intent_source`, `filters_applied`

**Fields spec yêu cầu nhưng thiếu:**
- `output_mode` - Required để validate list vs aggregate vs compare
- `scope` - Required để validate new vs continuation
- `topic` - Required để validate chủ đề được trích đúng
- `filters` (structured) - Backend chỉ trả `filters_applied` dạng string array
- `fast_path` - Required để validate tra mã, xã giao
- `focus_rank` - Required cho reference queries
- `sort` - Required cho sorted queries

**Impact:**
- Topic detection: 0/28 fail (100%)
- Scope detection: 0/4 fail (100%)
- Output mode: 0/3 fail (100%)
- Filters: 16/20 fail (80%) - Chỉ pass khi rỗng

**Ví dụ case fail:**

Case 1: "gói thầu xây dựng ở Hà Nội dưới 5 tỷ"
```
Expected: {output_mode: "list", scope: "new", topic: "xây dựng", filters: {location: {include: ["101"]}, price_max: 5000000000}}
Actual:   {output_mode: None, scope: None, topic: None, filters: {}}
```

Backend trả `filters_applied: ["địa điểm: Hà Nội"]` nhưng không có structured filters object.

**Cách tái hiện:**
```bash
python run_analysis_tests.py
# Xem raw_analysis_turns.jsonl dòng 1
head -1 raw_analysis_turns.jsonl | python -m json.tool | grep -E "output_mode|scope|topic|filters"
```

**Nguyên nhân khả năng:**
1. Backend chưa implement đủ fields trong metadata event
2. Cần bật debug/verbose mode để lấy analysis details
3. Fields này nằm ở event khác (không phải metadata event)

**Khuyến nghị:**
- Theo spec mục 0b.7: "Nếu API không trả phân tích... thì yêu cầu bật chế độ debug (chỉ môi trường test)"
- Cần config backend trả đủ analysis metadata hoặc
- Cần điều chỉnh spec để match với backend thực tế

---

## F2: Latency vượt ngưỡng

**Mức độ:** HIGH

**Ngưỡng spec (mục 3.1):**
- TTFB p50 ≤ 3s
- TTFB p95 ≤ 6s
- Total p95 ≤ 10s

**Thực tế:**
- TTFB p50: 4672ms (vượt 55%)
- TTFB p95: 5450ms (đạt)
- Total p50: 8017ms
- Total p95: 10507ms (vượt 5%)
- Total p99: 12806ms

**Impact:**
- 25/51 cases (49%) có total_ms > 8000ms
- Chậm nhất: 12806ms

**Nguyên nhân khả năng:**
- LLM provider chậm (cuzem3/gemini-3.8-flash-low qua xah.io proxy)
- Đang chạy đường LLM thay vì rule-first
- Chưa có cache warm-up
- Network latency

**Chưa đo:**
- Latency theo loại query (tra mã vs hybrid vs xã giao) - spec yêu cầu tách riêng
- Rule path vs LLM path latency
- Cache-on vs cache-off

---

## F3: Filters not parsed

**Mức độ:** HIGH

**Cases fail:** 16/20 (80%)

**Pattern:**
- Location filters: Fail (e.g., "Hà Nội" → expected `{location: {include: ["101"]}}`, got `{}`)
- Price filters: Fail (e.g., "dưới 5 tỷ" → expected `{price_max: 5000000000}`, got `{}`)
- Year filters: Fail (e.g., "năm 2024" → expected `{year: 2024}`, got `{}`)

**Backend có trả `filters_applied`:**
```json
"filters_applied": ["địa điểm: Hà Nội"]
```

Nhưng validator đang tìm structured object:
```json
"filters": {"location": {"include": ["101"]}, "price_max": 5000000000}
```

**Khuyến nghị:**
- Nếu backend chỉ trả `filters_applied` string array, cần parse ngược
- Hoặc yêu cầu backend trả thêm structured `filters` object

---

## F4: Method detection partially working

**Mức độ:** MEDIUM

**Pass rate:** 5/7 (71.4%)

**Failed cases:**
- Case 8: "thêm 5 gói nữa" → Expected `pagination`, got `hybrid`
- Case 9: "gói đó đóng thầu khi nào" → Expected `reference`, got `filter_sorted`

**Root cause:**
- Continuation/pagination queries không được nhận diện đúng
- Reference queries bị xử lý như search mới

---

## Summary

**Blocker:**
- F1: Thiếu metadata fields → 80% cases fail

**Cần làm trước khi chạy lại:**
1. Bật debug mode hoặc yêu cầu backend trả đủ fields
2. Xác nhận field names chính xác (có thể khác tên)
3. Parse `filters_applied` nếu không có structured `filters`

**Đã đúng:**
- Harness hoạt động đúng (HTTP status, SSE capture, strict validation)
- Backend trả response thành công (HTTP 200)
- Raw data đầy đủ và có thể audit
