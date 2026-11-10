# Test V4 Comprehensive - Kiểm thử độc lập SearchServiceV4

Bộ test độc lập tuân thủ **Rule 0**: Không sửa code trong lúc đo. Test viết theo hành vi đúng của sản phẩm, không theo code đang chạy.

## Cấu trúc

```
test_v4_comprehensive/
├── test_config.json              # Snapshot môi trường test
├── golden_analysis_seed.jsonl    # 52 cases phân tích intent đơn lẻ
├── golden_sessions_seed.jsonl    # 12 sessions (82 turns) test context
├── hard_hybrid_queries.jsonl     # 60 câu khó với hybrid search
├── run_test.py                   # Test harness chính
├── generate_report.py            # Sinh report.md từ raw results
├── raw_analysis.jsonl            # Kết quả analysis tests (generated)
├── raw_sessions.jsonl            # Kết quả session tests (generated)
├── raw_hard.jsonl                # Kết quả hard queries (generated)
├── report.md                     # Báo cáo tổng hợp (generated)
├── failures.md                   # Chi tiết lỗi (generated)
└── not_tested.md                 # Phạm vi chưa test (generated)
```

## Chạy test

1. **Khởi động backend**
```bash
cd backend
python -m uvicorn app.main:app --reload
```

2. **Chạy test suite**
```bash
cd backend/test_v4_comprehensive
python run_test.py
```

3. **Sinh báo cáo**
```bash
python generate_report.py
```

## Ngưỡng đánh giá

### 1. Latency
- TTFB: p50 ≤3s, p95 ≤6s
- Reference/pagination: p95 ≤0.5s

### 2. Intent Understanding
- Output mode accuracy: ≥95%
- Scope detection: ≥95%
- Filter extraction error: ≤3%

### 3. Session Context
- Turn accuracy: ≥95%
- Session success: ≥85%
- Cross-session leak: 0%

### 4. Doc/Answer Accuracy
- 100% docs satisfy filters
- Recall@10, MRR, nDCG (cần human labels)

## Test data

**golden_analysis_seed.jsonl**: 52 cases
- Output modes: list, aggregate, compare
- Filters: location, price, year, status, negation
- Edge cases: bid_code, casual, clarification
- Categories: 12 loại câu khó (acronym, typo, negation, etc.)

**golden_sessions_seed.jsonl**: 12 sessions, 82 turns
- s01: pagination
- s02-s03: reference (focus, rank)
- s04-s06: filter merge/overwrite/clear
- s07: scope new vs continuation
- s08-s09: mixed reference + filter
- s10-s11: ambiguous continuation, cross output mode
- s12: isolation check

**hard_hybrid_queries.jsonl**: 60 queries
- 12 categories: no_diacritics, acronym, negation, rare_terms, multi_intent, etc.
- Mỗi query chạy 3 lần để đo variance
- Cần human labels cho Recall@10/MRR/nDCG

## Fixed today

Tất cả test dùng `fixed_today="2026-11-04"` để đảm bảo reproducible.

Data snapshot: 2023 (452k docs), nên query "đang mở thầu" trả về ít kết quả là đúng.

## Fault tolerance (TODO)

- LLM timeout/empty → rule fallback
- JSON parse error → degraded mode
- Rerank timeout → skip rerank
- Concurrent sessions → no cross-leak
