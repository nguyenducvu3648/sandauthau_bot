# Báo cáo Test V4 - Analysis & Sessions

**Ngày:** 2026-11-09  
**Người thực hiện:** Test harness v2  
**Backend:** SearchServiceV4 @ localhost:8000

---

## 1. Tổng quan

| Chỉ số | Analysis Tests | Session Tests |
|--------|----------------|---------------|
| **Tổng cases** | 51 | Chưa chạy |
| **Pass** | 4 (7.8%) | - |
| **Fail** | 46 (90.2%) | - |
| **Not evaluated** | 1 (2.0%) | - |
| **Ngưỡng yêu cầu** | ≥ 95% | ≥ 85% phiên thành công |

**Kết luận:** ❌ KHÔNG ĐẠT - Analysis accuracy 7.8% << 95%

**Blocker chính:** Backend thiếu metadata fields (output_mode, scope, topic, structured filters) → 80% cases fail validation.

---

## 2. Độ chính xác từng field

| Field | Pass | Total | Accuracy | Yêu cầu |
|-------|------|-------|----------|---------|
| **method** | 5 | 7 | **71.4%** | - |
| **filters** | 4 | 20 | **20.0%** | ≥95% |
| **topic** | 0 | 28 | **0.0%** | ≥95% |
| **output_mode** | 0 | 3 | **0.0%** | ≥95% |
| **scope** | 0 | 4 | **0.0%** | ≥95% |
| **sort** | 0 | 2 | **0.0%** | - |
| **focus_rank** | 0 | 1 | **0.0%** | - |
| **fast_path** | 0 | 2 | **0.0%** | - |
| **needs_clarification** | 0 | 1 | **0.0%** | - |
| **no_new_search** | 0 | 2 | **0.0%** | - |

**Nhận xét:**
- `method` detection tương đối tốt (71%) - backend trả field này
- Tất cả fields khác 0% vì backend **không trả** hoặc trả sai cấu trúc
- `filters` 20% pass chỉ khi rỗng (không có điều kiện)

---

## 3. Latency

### 3.1 Thống kê chung

| Metric | Giá trị | Ngưỡng | Đánh giá |
|--------|---------|--------|----------|
| **TTFB p50** | 4672 ms | ≤ 3000 ms | ❌ Vượt 55% |
| **TTFB p95** | 5450 ms | ≤ 6000 ms | ✅ Đạt |
| **Total p50** | 8017 ms | - | - |
| **Total p95** | 10507 ms | ≤ 10000 ms | ❌ Vượt 5% |
| **Total p99** | 12806 ms | - | - |
| **Min** | 2073 ms | - | - |
| **Max** | 12806 ms | - | - |

**Cases chậm (>8s):** 25/51 (49%)

### 3.2 Latency theo loại query

❌ **Chưa đo** - Spec yêu cầu tách riêng:
- Tra mã (fast_path)
- Chỉ lọc (filter_sorted)
- Hybrid
- Thống kê (aggregate)
- So sánh (compare)
- Tham chiếu (reference)
- Xã giao (chitchat)

### 3.3 Latency theo đường xử lý

❌ **Chưa đo** - Cần so sánh:
- Rule path (intent_source=rule)
- LLM path (intent_source=llm)
- Cache on vs cache off

---

## 4. Chi tiết lỗi - CRITICAL

### F1: Backend metadata thiếu required fields

**Mức độ:** 🔴 CRITICAL - Blocking 80% tests

**Backend trả về (9 fields):**
```
type, took_ms, total_docs, method, docs, degraded, unapplied, intent_source, filters_applied
```

**Spec yêu cầu (16+ fields):**
```
✅ type, took_ms, total_docs, method, degraded, unapplied, intent_source
❌ output_mode, scope, topic, filters (structured), fast_path, focus_rank, sort
```

**Impact:**
- Topic detection: 0/28 (100% fail)
- Scope detection: 0/4 (100% fail)
- Output mode: 0/3 (100% fail)
- Filters: 16/20 (80% fail) - chỉ pass khi rỗng

**Ví dụ case 1:**
```
Query: "gói thầu xây dựng ở Hà Nội dưới 5 tỷ"
Expected: {output_mode: "list", scope: "new", topic: "xây dựng", 
           filters: {location: {include: ["101"]}, price_max: 5000000000}}
Actual:   {output_mode: None, scope: None, topic: None, filters: {}}
```

Backend có trả: `"filters_applied": ["địa điểm: Hà Nội", "giá ≤ 5 tỷ"]` (string array)  
Nhưng spec yêu cầu: `filters: {location: {include: ["101"]}, price_max: 5000000000}` (structured object)

**Khuyến nghị:**
1. **Ưu tiên cao:** Theo spec mục 0b.7 - Bật debug mode backend để trả đủ fields
2. Hoặc: Parse ngược `filters_applied` → structured object (workaround)
3. Hoặc: Điều chỉnh spec để match backend hiện tại

---

### F2: Filters không parse được

**Mức độ:** 🟠 HIGH

**Cases fail:** 16/20 (80%)

**Pattern lỗi:**
- Location: "Hà Nội" → Expected `{location: {include: ["101"]}}`, got `{}`
- Price: "dưới 5 tỷ" → Expected `{price_max: 5000000000}`, got `{}`
- Year: "năm 2024" → Expected `{year: 2024}`, got `{}`

**Root cause:**
- Backend trả `filters_applied: ["địa điểm: Hà Nội"]` (human-readable string)
- Validator tìm `filters: {location: {include: ["101"]}}` (structured object)
- Không có mapping giữa hai cấu trúc

**Khuyến nghị:**
- Viết parser: `filters_applied` → structured `filters`
- Hoặc yêu cầu backend trả thêm structured object

---

### F3: Method detection 71%

**Mức độ:** 🟡 MEDIUM

**Pass:** 5/7 (71.4%)

**Failed cases:**
1. Case 8: "thêm 5 gói nữa" → Expected `pagination`, got `hybrid`
2. Case 9: "gói đó đóng thầu khi nào" → Expected `reference`, got `filter_sorted`

**Root cause:**
- Continuation/pagination queries không nhận diện đúng
- Reference queries bị xử lý như search mới

**Impact:** Queries tham chiếu bị search lại → latency cao, state mất

---

### F4: Latency vượt ngưỡng p50

**Mức độ:** 🟠 HIGH

**TTFB p50:** 4672ms (ngưỡng ≤3000ms, vượt 55%)  
**Total p95:** 10507ms (ngưỡng ≤10000ms, vượt 5%)

**Nguyên nhân khả năng:**
- LLM provider chậm (cuzem3/gemini-3.8-flash-low qua xah.io proxy)
- Đang chạy LLM path thay vì rule-first
- Chưa warm-up cache
- Network latency

**Chưa phân tích:**
- Latency theo loại query (tra mã phải ≤500ms)
- Latency rule vs LLM path
- Cache hit ratio

---

## 5. Test chưa làm

### 5.1 Session tests (12 sessions, ~82 turns)

❌ **Chưa chạy** - `golden_sessions_seed.jsonl`

**Cần test:**
- Pagination (offset increment)
- Reference queries (focus_rank, no_new_search)
- Filter merge/overwrite/clear
- Scope (new vs continuation)
- Mixed reference + filter
- Cascade context (4 lượt liên tiếp)
- Cross output mode (list → aggregate → list)
- Session isolation (không rò rỉ giữa phiên)
- State persistence (sau xã giao, sau chèn lệnh)

**Ngưỡng:**
- Độ chính xác từng lượt ≥ 95%
- Phiên thành công ≥ 85%
- Rò rỉ giữa phiên = 0
- Giữ ngữ cảnh dài = 100%

### 5.2 Hard queries (60+ cases)

❌ **Chưa viết** - Spec mục 5

**12 loại cần cover:**
1. Diễn đạt khác từ khóa (semantic match)
2. Viết tắt, không dấu, sai chính tả
3. Tên riêng, thuật ngữ hiếm, số hiệu
4. Gần nghĩa nhưng khác loại (semantic drift)
5. Câu dài (≥15 từ)
6. Câu ngắn (1-2 từ, quá rộng)
7. Chủ đề + nhiều filter
8. Chủ đề mâu thuẫn/quá hẹp
9. Phủ định ở mức chủ đề
10. Nhiều ý trong một câu
11. Trộn tiếng Anh, tên viết tắt
12. Quá rộng (cần hỏi thu hẹp)

**Mỗi case ghi:** loại, expected output/tiêu chí judge, ca lỗi dự đoán

### 5.3 Ablation study

❌ **Chưa chạy**

**Cần so sánh 4 config:**
1. BM25-only
2. Vector-only
3. Hybrid (BM25 + kNN + RRF)
4. Hybrid + Rerank

**Metrics:** Accuracy, latency, top-10 hit rate

### 5.4 Test chịu lỗi

❌ **Chưa chạy** - Spec mục 4

**Cần test:**
- LLM timeout → dùng luật, trả `degraded=true`
- LLM trả JSON hỏng → validate bắt được
- Rerank timeout → giữ thứ tự RRF
- Redis/session lỗi → xử lý như câu mới
- HTTP 429 → retry có giới hạn

**Load test:** 5, 20, 50 phiên đồng thời

---

## 6. Câu hỏi cần trả lời (Spec mục 6)

1. ❌ Hybrid có tệ hơn BM25/vector thuần ở loại câu nào?
2. ❌ Điều kiện cắt theo độ liên quan có trả 0 gói khi nên 0 không?
3. ❌ Đường luật có tỷ lệ filter sai bao nhiêu so với đường LLM?
4. ❌ Lượt đầu tiên bị sai trong phiên rơi vào loại câu nào?
5. ✅ Độ trễ xấu nhất: Total p99 = 12806ms (chưa biết loại câu)
6. ✅ Rò rỉ giữa phiên: Chưa test (session tests chưa chạy)

---

## 7. Go/No-go

| Tiêu chí | Ngưỡng | Hiện tại | Đạt |
|----------|--------|----------|-----|
| Analysis accuracy | ≥ 95% | 7.8% | ❌ |
| Session success rate | ≥ 85% | - | ❌ |
| TTFB p50 | ≤ 3s | 4.67s | ❌ |
| TTFB p95 | ≤ 6s | 5.45s | ✅ |
| Total p95 | ≤ 10s | 10.5s | ❌ |
| Cross-session leak | 0 | - | ❌ |

**Verdict:** 🔴 **NO-GO** - 1/6 tiêu chí đạt

**Blocker để unblock:**
1. Fix F1: Backend trả đủ metadata fields
2. Run session tests
3. Fix latency p50/p95

---

## 8. Files bàn giao

✅ **Đã có:**
1. `raw_analysis_turns.jsonl` (392KB, 51 dòng) - Raw data từng lượt
2. `analysis_report.txt` - Summary stats
3. `failures.md` - Chi tiết 4 lỗi chính
4. `validator_test.txt` - Self-test của validator
5. `report.md` (file này)

❌ **Chưa có:**
- `raw_turns.jsonl` cho session tests
- `not_tested.md` update (đã có baseline, chưa update findings mới)
- `hard_hybrid_queries.jsonl` (60+ cases)
- Ablation results
- Load test results

---

## 9. Next steps

**Immediate (blocker):**
1. Xác định backend có debug mode không (spec mục 0b.7)
2. Nếu không: viết parser `filters_applied` → structured
3. Re-run analysis tests với metadata đầy đủ

**Phase 2:**
4. Run session tests (12 sessions)
5. Fix method detection (pagination, reference)
6. Optimize latency (rule-first, cache warm-up)

**Phase 3:**
7. Viết 60+ hard queries
8. Run ablation study
9. Load test + fault injection

---

**Audit trail:**
- Test harness: `backend/test_v4_comprehensive/harness_v2.py`
- Validator self-test passed (3/3)
- HTTP status logged for all requests
- SSE events captured with timestamps
- Strict tri-state validation (pass/fail/not_evaluated)
