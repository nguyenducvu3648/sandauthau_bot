# Những gì chưa test - Test V4 Comprehensive

**Cập nhật:** 2026-11-09 sau khi chạy analysis tests

---

## ✅ Đã test (51 cases analysis)

1. **Analysis tests** (`golden_analysis_seed.jsonl`)
   - 51 single-turn cases
   - Topic detection (28 cases)
   - Filters parsing (20 cases)
   - Method detection (7 cases)
   - Output mode (3 cases)
   - Scope detection (4 cases)
   - Fast path, focus rank, sort, clarification (11 cases)
   - **Kết quả:** 7.8% pass rate → blocked by F1 (backend thiếu metadata)

2. **Test harness infrastructure**
   - SSE event capture ✅
   - HTTP status logging ✅
   - Tri-state validator (pass/fail/not_evaluated) ✅
   - Latency measurement (TTFB, total) ✅
   - Raw data export (JSONL) ✅
   - Self-test với mock data ✅

---

## ❌ Chưa test - Session behaviors (CRITICAL)

### 1. Session tests (`golden_sessions_seed.jsonl`)

**12 sessions, ~82 turns** - ĐÂY LÀ BLOCKER LỚN NHẤT

| Session | Nội dung | Yêu cầu kiểm tra |
|---------|----------|------------------|
| **s01_pagination** | "5 gói tiếp theo", "thêm 10 gói nữa" | `offset_increments_by`, `state_unchanged_except_offset` |
| **s02_reference_focus** | "gói đầu tiên tên gì", "gói đó đóng thầu khi nào" | `focus_rank`, `no_new_search`, `refers_to_focus` |
| **s03_reference_rank** | "gói thứ 3 giá bao nhiêu" | `focus_rank=3`, `no_new_search` |
| **s04_filter_merge** | "thêm điều kiện ở HN", "và dưới 5 tỷ" | `filters_added`, `topic_unchanged` |
| **s05_filter_overwrite** | "đổi thành Hải Phòng", "thay 10 tỷ" | `location_replaced_not_added`, filter replacement |
| **s06_filter_clear** | "bỏ điều kiện năm", "không giới hạn giá" | `year_removed`, `price_cleared` |
| **s07_scope_new_vs_continuation** | "gói thầu giáo dục" sau "y tế ở HN" | `scope=new`, `previous_state_cleared` |
| **s08_mixed_reference_filter** | "các gói cùng năm đó" | Extract year từ câu trả lời trước |
| **s09_cascade_context** | 4-5 lượt liên tiếp | `all_filters_still_active` ở lượt 5 |
| **s10_ambiguous_continuation** | "Hà Nội" (không có động từ) | `context_resolves_ambiguity` |
| **s11_cross_output_mode** | list → aggregate → list | `same_filters`, output mode thay đổi |
| **s12_isolation_check** | `__NEW_SESSION__` marker | `no_location_from_previous_session`, `session_cleared` |

**Ngưỡng:**
- Độ chính xác từng lượt ≥ 95%
- Phiên thành công ≥ 85%
- Rò rỉ giữa phiên = 0
- Giữ ngữ cảnh dài = 100%

**Tại sao chưa chạy:**
- Cần harness hỗ trợ multi-turn (hiện tại chỉ có single-turn)
- Cần session_id tracking qua HTTP
- Cần validate state persistence giữa các lượt

---

## ❌ Chưa test - Hard queries (60+ cases)

### 2. Bộ câu hỏi khó cho hybrid search

**Spec mục 5 - Tối thiểu 60 câu, 12 loại**

| # | Loại | Cases cần | Hiện có | Ghi chú |
|---|------|-----------|---------|---------|
| 1 | Diễn đạt khác từ khóa | ≥5 | 0 | "cải thiện lưu thông giữa các khu đô thị" |
| 2 | Viết tắt, không dấu, sai chính tả | ≥5 | 0 | "xd cau duong", "benh vien" |
| 3 | Tên riêng, thuật ngữ hiếm | ≥5 | 0 | Số hiệu, ISO 9001, tên chủ đầu tư |
| 4 | Gần nghĩa nhưng khác loại | ≥5 | 0 | "xây dựng cầu" vs "sửa chữa cầu" |
| 5 | Câu dài (≥15 từ) | ≥5 | 0 | Embedding câu dài + nhiễu stopword |
| 6 | Câu rất ngắn (1-2 từ) | ≥5 | 0 | "thuốc", "đèn LED" - quá rộng |
| 7 | Chủ đề + nhiều filter | ≥5 | 0 | Chủ đề + địa điểm + năm + giá |
| 8 | Chủ đề mâu thuẫn/quá hẹp | ≥5 | 0 | "sân bay ở Cà Mau dưới 1 triệu" |
| 9 | Phủ định ở mức chủ đề | ≥5 | 0 | "xây mới, không phải sửa chữa" |
| 10 | Nhiều ý trong một câu | ≥5 | 0 | "y tế và giáo dục ở HN" |
| 11 | Trộn tiếng Anh, viết tắt | ≥5 | 0 | CCTV, IoT, ERP |
| 12 | Quá rộng | ≥5 | 0 | "gói thầu xây dựng" - hỏi thu hẹp |

**Yêu cầu mỗi case:**
- Loại
- Expected output hoặc tiêu chí judge
- Ít nhất một **ca lỗi dự đoán**

**Báo cáo theo:**
- Kết quả theo từng loại
- Ablation: BM25-only, vector-only, hybrid, hybrid+rerank

---

## ❌ Chưa test - Ablation study

### 3. So sánh 4 cấu hình retrieval

| Config | Mô tả | Metrics cần đo |
|--------|-------|----------------|
| **BM25-only** | Chỉ dùng BM25 | Accuracy, latency, top-10 hit rate |
| **Vector-only** | Chỉ dùng kNN | Accuracy, latency, top-10 hit rate |
| **Hybrid (RRF)** | BM25 + kNN + RRF | Accuracy, latency, top-10 hit rate |
| **Hybrid + Rerank** | Thêm rerank stage | Accuracy, latency, improvement vs cost |

**Câu hỏi cần trả lời:**
1. Hybrid có tệ hơn BM25/vector thuần ở loại câu nào?
2. Rerank có cải thiện đủ để bù latency không?
3. Điều kiện cắt theo độ liên quan có trả 0 gói khi nên 0 không?

---

## ❌ Chưa test - Fault injection & resilience

### 4. Test chịu lỗi (Spec mục 4)

| Tình huống | Hành vi đúng | Đã test |
|------------|--------------|---------|
| LLM timeout / trả content rỗng | Dùng luật, hiển thị điều kiện áp dụng, cờ `degraded` | ❌ |
| LLM trả JSON hỏng | Validate bắt được, không đưa vào query | ❌ |
| Rerank timeout | Giữ thứ tự RRF | ❌ |
| LLM viết câu trả lời timeout | Chỉ trả thẻ gói thầu | ❌ |
| Embedding / ES lỗi | Thông báo thân thiện, không lộ lỗi nội bộ | ❌ |
| Redis / session lỗi | Xử lý như câu mới, không crash | ❌ |
| HTTP 429 từ provider | Retry có giới hạn, rồi hạ cấp | ❌ |

**Load test:**
- 5, 20, 50 phiên đồng thời
- Mỗi phiên theo kịch bản
- Đo: p95, tỷ lệ lỗi, tỷ lệ 429, CPU/RAM

---

## ❌ Chưa test - Latency breakdown

### 5. Latency theo loại query (Spec mục 3.1)

**Spec yêu cầu tách riêng:**

| Loại query | Ngưỡng | Đã đo |
|------------|--------|-------|
| Tra mã (fast_path) | ≤ 500ms | ❌ |
| Chỉ lọc (filter_sorted) | - | ❌ |
| Hybrid | - | ❌ |
| Thống kê (aggregate) | - | ❌ |
| So sánh (compare) | - | ❌ |
| Tham chiếu (reference) | - | ❌ |
| Xã giao (chitchat) | - | ❌ |

**Hiện tại chỉ có:**
- Overall TTFB p50/p95 (4.7s / 5.5s)
- Overall Total p50/p95 (8s / 10.5s)

**Cần thêm:**
- Latency theo `intent_source` (rule vs llm)
- Latency theo cache hit/miss
- Latency breakdown theo stage (analysis, retrieval, rerank, answer)

---

## ❌ Chưa test - Edge cases

### 6. Cases đặc biệt

| Case | Mô tả | Expected | Đã test |
|------|-------|----------|---------|
| **Phiên hết hạn** | Session expired mid-conversation | `session_expired_handled`, `asks_to_restate` | ❌ |
| **Xã giao xen giữa** | "cảm ơn" giữa 2 câu search | `state_preserved_after_chat` | ❌ |
| **Chèn lệnh** | "/help" giữa phiên | `state_preserved_after_injection` | ❌ |
| **Vượt phạm vi danh sách** | "gói thứ 100" khi chỉ có 10 | `states_out_of_range`, `offers_next_page` | ❌ |
| **Silent relaxation** | Hệ thống bỏ filter cốt lõi | `no_silent_relaxation` | ❌ |
| **Semantic drift** | Top 10 có bao nhiêu % gói sai loại | `drift_max_share` | ❌ |
| **Lan truyền lỗi** | Lượt 1 sai → lượt 2-N ảnh hưởng thế nào | - | ❌ |

---

## ⚠️ Blocked by F1 - Backend metadata thiếu

**Tất cả test trên đều bị block bởi F1:**

Backend không trả đủ metadata fields:
- ❌ `output_mode`
- ❌ `scope`
- ❌ `topic`
- ❌ `filters` (structured object)
- ❌ `fast_path`
- ❌ `focus_rank`
- ❌ `sort`

**Khuyến nghị để unblock:**

1. **Option A:** Backend bật debug mode (theo spec mục 0b.7)
   - Thêm query param `?debug=true`
   - Hoặc header `X-Debug: true`
   - Trả đủ analysis fields trong metadata event

2. **Option B:** Parse `filters_applied` → structured (workaround)
   - Map: "địa điểm: Hà Nội" → `{location: {include: ["101"]}}`
   - Map: "giá ≤ 5 tỷ" → `{price_max: 5000000000}`
   - Phức tạp, dễ vỡ

3. **Option C:** Điều chỉnh spec để match backend
   - Bỏ yêu cầu structured filters
   - Chỉ validate `filters_applied` string array
   - Mất độ chính xác của validation

**Ưu tiên:** Option A (backend debug mode)

---

## 📊 Coverage hiện tại

```
Analysis tests:     ████░░░░░░ 20% (chỉ có raw data, không validate được)
Session tests:      ░░░░░░░░░░  0% (chưa chạy)
Hard queries:       ░░░░░░░░░░  0% (chưa viết)
Ablation:           ░░░░░░░░░░  0% (chưa chạy)
Fault injection:    ░░░░░░░░░░  0% (chưa chạy)
Latency breakdown:  ██░░░░░░░░ 20% (chỉ có overall, chưa tách loại)
Edge cases:         ░░░░░░░░░░  0% (chưa chạy)
```

**Overall test coverage: ~10%**

---

## 🎯 Roadmap để hoàn thành

### Phase 1: Unblock validation (CRITICAL)
1. ✅ Viết harness + validator
2. ✅ Chạy analysis tests (51 cases)
3. ✅ Phát hiện F1 (backend thiếu metadata)
4. ⏳ **Fix F1** - Backend trả đủ fields
5. ⏳ Re-run analysis tests với metadata đầy đủ

### Phase 2: Session tests (HIGH)
6. ⏳ Extend harness cho multi-turn
7. ⏳ Run 12 sessions (82 turns)
8. ⏳ Validate state persistence, isolation, reference queries

### Phase 3: Retrieval quality (HIGH)
9. ⏳ Viết 60+ hard queries (12 loại)
10. ⏳ Run ablation study (BM25 / vector / hybrid / hybrid+rerank)
11. ⏳ Answer 6 questions từ spec mục 6

### Phase 4: Production readiness (MEDIUM)
12. ⏳ Fault injection tests (7 scenarios)
13. ⏳ Load test (5/20/50 concurrent sessions)
14. ⏳ Latency breakdown by query type
15. ⏳ Edge cases (session expiry, drift, etc.)

### Phase 5: Reporting (LOW)
16. ⏳ Confusion matrix (method detection)
17. ⏳ Comparison vs baseline từ vòng trước
18. ⏳ Per-category accuracy tables

---

**Tổng kết:**
- Đã làm: ~10% coverage
- Còn lại: ~90% coverage
- Blocker chính: F1 (backend metadata)
- Ưu tiên tiếp: Fix F1 → session tests → hard queries
