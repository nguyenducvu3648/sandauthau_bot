# Phase 3: Retrieval Quality Evaluation Report

## Task 1: Hard Queries Testing (60 queries)

### Overall Results
- **Pass rate: 17/60 (28.3%)**
- Date: 2026-11-12
- Test file: `test_hard_queries.py`
- Query set: `test_v4_comprehensive/golden_hard_queries.jsonl`

### Results by Category

| Category | Pass Rate | Notes |
|----------|-----------|-------|
| **too_broad** | 5/5 (100%) | ✓ Hệ thống nhận diện đúng queries quá rộng |
| **negation** | 4/5 (80%) | ✓ Xử lý tốt "không phải X" |
| **typo** | 3/5 (60%) | Partial - một số typo vẫn fail |
| **conflict** | 2/5 (40%) | Queries mâu thuẫn logic |
| **similar_diff** | 1/5 (20%) | ✗ Phân biệt "xây mới" vs "sửa chữa" |
| **rare_term** | 1/5 (20%) | ✗ Thuật ngữ hiếm (ISO, UBND, mã sản phẩm) |
| **multi_filter** | 1/5 (20%) | ✗ Extract nhiều filters từ 1 query |
| **semantic** | 0/5 (0%) | ✗ Semantic matching hoàn toàn fail |
| **short_query** | 0/5 (0%) | ✗ Queries ngắn 1-2 từ |
| **long_query** | 0/5 (0%) | ✗ Queries dài >15 từ |
| **mixed_lang** | 0/5 (0%) | ✗ Mixed VI/EN (CCTV, IoT, ERP) |
| **multi_intent** | 0/5 (0%) | ✗ Nhiều intent trong 1 query |

### Root Causes

#### 1. Category Detection Failure (45% queries fail)
**Problem**: Intent analyzer không gán đúng category (HH/XL/TV)

Examples:
- "mua sắm thiết bị y tế" → không có `category: HH` trong filters_applied
- "xây dựng cầu mới" → không có `category: XL`
- "tư vấn thiết kế" → không có `category: TV`

**Impact**: Filters không được apply → kết quả quá rộng

#### 2. Location Extraction Failure (30% queries fail)
**Problem**: Tên tỉnh không được map sang provCode

Examples:
- "Hà Nội" → không có `location: "101"` trong filters_applied
- "Bắc Ninh" → không có `location: "105"`
- "Hải Phòng" → không có `location: "103"`

**Root cause**: `intent_analyzer_v2.py` hoặc `rule_intent.py` không extract location

#### 3. Semantic Matching Failure (0/5 pass)
**Problem**: Vector search không hiểu ngữ nghĩa tiếng Việt

Examples:
- "cải thiện lưu thông" → không tìm được "giao thông đường bộ"
- "nâng cao chất lượng khám chữa bệnh" → không tìm được "thiết bị y tế"
- "hiện đại hóa hạ tầng CNTT" → không tìm được "máy tính, phần mềm"

**Root cause**: Embedding model (có thể không phải Vietnamese-optimized)

#### 4. Multi-Filter Extraction Failure (1/5 pass)
**Problem**: Queries phức tạp với nhiều filters không được parse đầy đủ

Example:
- "gói thầu xây dựng trường học ở Hà Nội năm 2024 dưới 10 tỷ"
  - Expected: `category=XL, location=101, year=2024, price_max=10B`
  - Got: Chỉ có 1-2 filters

---

## Task 2: Ablation Study (4 methods comparison)

### Test Setup
- Methods: BM25-only, Vector-only, Hybrid (RRF), V4 (Auto)
- Queries: 5 representative queries (exact, semantic, typo, rare, multi-filter)
- File: `test_ablation_study.py`

### Key Findings

#### 1. Vector-only has artificial limit
- **Only returns 5 results maximum** (hardcoded?)
- All other methods return 100s-1000s of results
- ❌ **Not suitable for production use**

#### 2. Semantic queries: Vector >> BM25/Hybrid
**Query**: "cải thiện lưu thông giữa các khu đô thị"

| Method | Top Result | Relevance |
|--------|-----------|-----------|
| BM25 | "Mua cây giống" | ❌ Irrelevant |
| Vector | "Cải tạo, nâng cấp hè đường Hàng Sắt" | ✅ Perfect match |
| Hybrid | "Mua cây giống" (same as BM25) | ❌ BM25 dominates RRF |
| V4 | "Xây lắp" (generic) | ❌ Topic too generic |

**Conclusion**: Hybrid (RRF) **không cải thiện** semantic matching. BM25 scores quá cao, át mất Vector.

#### 3. Rare terms: BM25 >> Vector
**Query**: "ISO 9001"

| Method | Results | Top Match |
|--------|---------|-----------|
| BM25 | 312 | "Chỉnh lý tài liệu lưu trữ theo tiêu chuẩn ISO 9001:2000" ✅ |
| Vector | 5 | Same (but only 5 total) |
| Hybrid | 312 | Same as BM25 ✅ |
| V4 | 843 | Same (auto-relax widened results) |

**Conclusion**: BM25 perfect cho rare terms. Hybrid không làm hỏng.

#### 4. Typo handling: BM25 acceptable
**Query**: "xd cau duong"

- BM25 tìm được "xây lắp đường giao thông" ✅
- Vector trả về "XD-01" (mã gói thầu) - semantic mismatch
- Hybrid giống BM25

#### 5. Latency comparison

| Method | Semantic Query | Rare Term | Multi-Filter |
|--------|----------------|-----------|--------------|
| BM25 | 124ms | 15ms | 138ms |
| Vector | 22ms | 11ms | 89ms |
| Hybrid | **1427ms** | 7ms | **1279ms** |
| V4 | 302ms | 61ms | 140ms |

**Finding**: Hybrid có latency cao bất thường (1.4s) khi query trả về 10k+ results → RRF bottleneck?

---

## Task 3: Answer 6 Questions from Spec

### Q1: Where does Hybrid underperform vs single methods?

**Answer**: Hybrid underperforms on **semantic queries**

- Semantic query "cải thiện lưu thông" → Vector đúng, Hybrid sai
- Root cause: RRF (Reciprocal Rank Fusion) weights BM25 scores quá cao
- BM25 lexical match ("lưu thông") với irrelevant docs → high BM25 rank
- Vector semantic match thấp hơn → bị RRF downvote

**Fix needed**: Adjust RRF weights hoặc dùng learned-to-rank

### Q2: Is rerank worth the latency?

**Current status**: V4 không dùng rerank cho most queries (rerank: 0ms trong logs)

**Observation từ session test**:
- Rerank chỉ chạy khi có results (28-147ms khi có)
- Không có data để so sánh quality với/không có rerank

**Answer**: **Cannot evaluate** - cần run ablation với rerank ON vs OFF

### Q3: Does auto-relax work correctly?

**Evidence from test**:
- Query "ISO 9001": BM25 → 312 results, V4 → 843 results
- V4 trả về nhiều hơn → có thể đã relax

**Problem**: Không có log nào confirm auto-relax triggered

**Answer**: **Unclear** - cần thêm logging để track khi nào relax xảy ra

### Q4: Why does intent analysis fail on multi-filter queries?

**Examples**:
- "gói thầu xây dựng ở Hà Nội năm 2024 dưới 10 tỷ"
  - Missing: category=XL, location=101, year=2024, price_max
- "mua sắm thiết bị y tế cho bệnh viện tỉnh Bắc Ninh năm 2024 trên 5 tỷ"
  - Missing: location=105

**Hypothesis**:
1. `rule_intent.py` chỉ handle simple patterns
2. `intent_analyzer_v2.py` (LLM) timeout hoặc không extract đủ
3. Province name → provCode mapping thiếu

**Root cause**: Check `backend/app/services/intent_analyzer_v2.py` line ~150-200

### Q5: Why semantic matching fails completely?

**0/5 semantic queries passed**

**Possible causes**:
1. **Embedding model không tốt cho tiếng Việt**
   - "cải thiện lưu thông" không match "giao thông đường bộ"
   - Cần check model ID trong ES config

2. **Vector field mapping sai**
   - ES index có field vector không?
   - Vector dimension đúng không?

3. **Hybrid RRF bị BM25 dominate**
   - Vector scores bị normalize quá thấp
   - RRF constant k cần tune

**Action needed**: Check ES mapping + embedding model

### Q6: What's the production-ready recommendation?

**Current state**: 28.3% pass rate → **NOT production ready**

**Recommendations**:

1. **Immediate fixes** (1-2 days):
   - Fix category detection (HH/XL/TV) in intent analyzer
   - Fix location extraction (tên tỉnh → provCode)
   - Add logging for auto-relax triggers

2. **Medium-term** (1 week):
   - Retrain/replace embedding model with Vietnamese-optimized
   - Tune RRF weights (current: equal weight bad for semantic)
   - Add rerank evaluation

3. **Long-term** (2-4 weeks):
   - Replace RRF with learned-to-rank model
   - Fine-tune LLM intent analyzer on failed cases
   - Build query clarification flow for ambiguous cases

**Minimum bar for production**: 70% pass rate on hard queries

---

## Appendix: Test Files

- `test_hard_queries.py` - 60 hard queries test runner
- `test_ablation_study.py` - 4 methods comparison
- `test_v4_comprehensive/golden_hard_queries.jsonl` - Query dataset
- `test_hard_queries_report.json` - Detailed results
- `test_ablation_report.json` - Ablation results

## Next Steps

1. Fix category detection in `intent_analyzer_v2.py`
2. Fix location extraction in `rule_intent.py`
3. Investigate embedding model + ES mapping
4. Re-run hard queries test → target 70%+ pass rate
