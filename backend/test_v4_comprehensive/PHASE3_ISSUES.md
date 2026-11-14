# Phase 3 Test Issues - Search Service V4

**Test Date:** 2026-11-13  
**Test Suite:** `test_v4_comprehensive/run_analysis_tests.py`  
**Total Cases:** 51

---

## 📊 OVERALL RESULTS

```
Pass:         26/51 (51.0%)
Fail:         24/51 (47.1%)
Not evaluated: 1/51 (2.0%)
```

**Spec Requirements:**
- ✅ Pass rate: ≥45% → **PASS (51%)**
- ❌ p50 latency: ≤3s → **FAIL (32.7s, vượt 10x)**
- ❌ p95 latency: ≤6s → **FAIL (91.5s, vượt 15x)**

---

## 🔴 CRITICAL ISSUE: LATENCY

### Measured Latency
```
p50:  32,683ms  (spec: ≤3,000ms)   → vượt 10x
p95:  91,544ms  (spec: ≤6,000ms)   → vượt 15x
min:   2,024ms
max: 122,711ms
```

### Timing Breakdown by Component

| Component      | Avg    | p50   | p95    | Max     | Status |
|----------------|--------|-------|--------|---------|--------|
| fastpath       | 1ms    | 0ms   | 1ms    | 18ms    | ✅ OK  |
| **llm_analysis** | **1,392ms** | **1ms** | **4,019ms** | **4,030ms** | ⚠️ **SLOW** |
| search         | 174ms  | 121ms | 503ms  | 1,275ms | ✅ OK  |
| rerank         | 19ms   | 15ms  | 72ms   | 76ms    | ✅ OK  |
| fetch_final    | 18ms   | 14ms  | 46ms   | 154ms   | ✅ OK  |

### Root Causes

#### 1. LLM Call chiếm ~4s cho intent analysis

**Impact:** 20/51 cases (39%) phải gọi LLM để phân tích intent

```python
# search_service_v4.py:983-986
t3 = time.time()
analysis = await self.analyzer.analyze(query, session, today, timeout_ms=4000)
timings["llm_analysis"] = (time.time() - t3) * 1000
```

**LLM Config:**
- Model: `claude-3-5-sonnet-20241022`
- Max tokens: 1024
- Timeout: 4000ms
- Có hedge mechanism (gọi dự phòng)

**Cases bị ảnh hưởng (examples):**
- Case #25: "có bao nhiêu gói thầu xây dựng" → llm=4030ms (aggregate query)
- Case #40: "mua sắm máy tính không phải laptop" → llm=4018ms (negation)
- Case #42: "thiết bị PCCC" → llm=4015ms
- Case #23: "không phải Hà Nội" → llm=4010ms (negation)
- Case #44: "cung cấp trang thiết bị cho bệnh viện" → llm=4020ms
- Case #47: "sửa chữa cầu" → llm=4009ms
- Case #49: "vật liệu xây dựng xi măng" → llm=4014ms

**Phân bố:**
- 31 cases: ~0-1ms (rule-based, không gọi LLM)
- 20 cases: ~4000ms (gọi Claude API)

#### 2. Extreme Timeout Cases (90-120s)

**3 cases có latency cực cao** mặc dù không gọi LLM:

```
Case #41: 122,711ms (122s!) - llm=0ms, search=261ms
Case #4:  114,960ms (115s!) - llm=0ms, search=257ms  
Case #15:  91,544ms (91s!)  - llm=0ms, search=21ms
```

**Queries:**
- Case #41: "xây dựng và sửa chữa đường"
- Case #4: "thiết bị y tế Bắc Giang Bắc Ninh"
- Case #15: "từ 2 tỷ đến 10 tỷ"

**Possible causes:**
- Retry/fallback loop không thoát đúng cách
- ES query timeout
- Deadlock trong hybrid search
- Connection pool exhausted

**Cần investigation:** Đọc log chi tiết của 3 cases này

---

## ⚠️ ACCURACY ISSUES

### Per-Field Accuracy

| Field                    | Pass | Total | Accuracy | Status |
|--------------------------|------|-------|----------|--------|
| fast_path                | 2    | 2     | 100.0%   | ✅ GOOD |
| focus_rank               | 0    | 1     | 0.0%     | ❌ FAIL |
| topic                    | 20   | 28    | 71.4%    | ⚠️ OK  |
| filters                  | 13   | 20    | 65.0%    | ⚠️ OK  |
| sort                     | 1    | 2     | 50.0%    | ⚠️ LOW |
| output_mode              | 1    | 3     | 33.3%    | ❌ FAIL |
| method                   | 2    | 7     | 28.6%    | ❌ FAIL |
| scope                    | 1    | 4     | 25.0%    | ❌ FAIL |
| needs_clarification      | 0    | 1     | 0.0%     | ❌ FAIL |
| no_new_search            | 0    | 2     | 0.0%     | ❌ FAIL |
| clarification_question   | 0    | 1     | 0.0%     | 🔵 N/A |
| compare_entities         | 0    | 1     | 0.0%     | 🔵 N/A |

### Critical Failures

#### 1. `method` detection: 28.6% (2/7 pass, 5 fail)
**Vấn đề:** Không detect đúng loại query (hybrid/filter_only/aggregate)

**Impact:** Method sai → execution path sai → kết quả không đúng ý user

#### 2. `output_mode` detection: 33.3% (1/3 pass, 2 fail)
**Vấn đề:** Không phân biệt list/aggregate/compare

**Impact:** User hỏi "bao nhiêu" nhưng trả list thay vì count

#### 3. `scope` detection: 25% (1/4 pass, 3 fail)
**Vấn đề:** Không phân biệt new search vs continuation

**Impact:** Session context không được apply đúng

#### 4. `no_new_search` detection: 0% (0/2 pass, 2 fail)
**Vấn đề:** Không detect pagination/reference queries

**Impact:** Query "tiếp" hoặc "gói đầu tiên" bị search lại thay vì dùng cache

#### 5. `focus_rank` detection: 0% (0/1 pass, 1 fail)
**Vấn đề:** Không parse "gói thứ N"

**Impact:** User hỏi về 1 gói cụ thể trong kết quả nhưng không focus được

---

## 🔍 VALIDATOR ISSUE

**Vấn đề phụ:** Validator không ghi nhận failures vào `validations` field

```
Total failures recorded in validations: 0
Actual failures from analysis_report.txt: 24
```

**Location:** `test_v4_comprehensive/validator_test.txt` pass self-test nhưng không ghi fail vào raw output

**Impact:** Không thể phân tích chi tiết từng case fail

---

## 💡 PROPOSED FIXES

### Priority 1: Fix Latency (Critical)

#### A. Reduce LLM call time (4s → <1s)

**Options:**
1. **Switch to faster model:** Claude Haiku 3.5 (~300-500ms)
2. **Reduce max_tokens:** 1024 → 512 (intent analysis không cần nhiều)
3. **Optimize prompt:** Ngắn gọn hơn, ít examples
4. **Improve rule coverage:** Tăng % cases không cần LLM (31/51 → 40/51)

**Recommendation:** 
- Dùng Haiku cho intent analysis (giảm 3.5s)
- Giữ Sonnet cho generate answer (nếu có)

#### B. Debug 3 extreme timeout cases

**Action items:**
1. Add detailed logging trong retry/fallback loops
2. Check ES query timeout config
3. Add circuit breaker cho hung queries
4. Test 3 queries cụ thể với profiling

### Priority 2: Improve Accuracy

#### A. Fix `method` detection (28.6% → >70%)

**Root cause:** LLM hoặc rule không classify đúng query type

**Fix:**
1. Review LLM prompt examples cho method classification
2. Add rule-based hints (có "bao nhiêu" → aggregate)

#### B. Fix `output_mode` detection (33.3% → >70%)

**Root cause:** Không parse ý aggregate/compare

**Fix:**
1. Add explicit keywords: "bao nhiêu" → aggregate, "so sánh" → compare
2. Improve LLM prompt với more examples

#### C. Fix `scope` detection (25% → >70%)

**Root cause:** Không detect continuation queries

**Fix:**
1. Check session context logic
2. Add keywords: "tiếp", "thêm", "nữa" → continuation

#### D. Fix `no_new_search` (0% → 100%)

**Fix:**
1. Add explicit detection cho pagination ("tiếp", "trang sau")
2. Add detection cho reference ("gói đầu tiên", "cái thứ 3")

#### E. Fix `focus_rank` (0% → 100%)

**Fix:**
1. Add regex parse "gói thứ N", "cái đầu tiên", "kết quả số 5"

### Priority 3: Fix Validator

**Fix:** Ensure validator writes `verdict: 'fail'` vào validations field của mỗi case

---

## 📋 NEXT STEPS

1. **Immediate:** Switch LLM model Haiku cho intent analysis
2. **Debug:** Profile 3 extreme timeout cases
3. **Accuracy:** Fix method, output_mode, scope detection
4. **Validate:** Re-run phase 3 tests
5. **Target:** p50 <3s, p95 <6s, accuracy >70% across all fields

---

## 📁 RELATED FILES

- Test suite: `backend/test_v4_comprehensive/run_analysis_tests.py`
- Service: `backend/app/services/search_service_v4.py:183-333` (IntentAnalyzer)
- LLM call: `search_service_v4.py:323-333` (_call_llm)
- Timing: `search_service_v4.py:983-986`
- Results: `backend/test_v4_comprehensive/analysis_report.txt`
- Raw data: `backend/test_v4_comprehensive/raw_analysis_turns.jsonl`
