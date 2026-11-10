# Test Result Summary - Session 2026-11-10

## Kết quả tổng thể
- **Accuracy**: 47.1% (24/51 pass) - tăng từ 43.1%
- **Latency**: p50=2387ms, p95=5571ms

## Chi tiết theo field

| Field | Accuracy | Pass/Total | Ghi chú |
|-------|----------|------------|---------|
| **scope** | ✅ 100% | 4/4 | Fix regex `_REF_WORDS` thành công |
| **output_mode** | ✅ 100% | 3/3 | Hoạt động tốt |
| **topic** | ✅ 82.1% | 23/28 | Prompt mới cải thiện đáng kể |
| **method** | 66.7% | 4/6 | Còn lỗi ở reference/pagination |
| **filters** | ⚠️ 35% | 7/20 | Cải thiện từ 33.3%, vẫn còn nhiều vấn đề |
| **sort** | ❌ 0% | 0/1 | Chưa hoạt động |
| **fast_path** | ❌ 0% | 0/2 | Chưa hoạt động đúng |
| **needs_clarification** | ❌ 0% | 0/1 | Chưa implement |
| **compare_entities** | ❌ 0% | 0/1 | Chưa implement |
| **no_new_search** | ❌ 0% | 0/2 | Chưa implement |
| **focus_rank** | ❌ 0% | 0/1 | Chưa implement |
| **clarification_question** | ❌ 0% | 0/1 | Chưa implement |
| **no_silent_relaxation** | ❌ 0% | 0/1 | Chưa implement |
| **total** | ❌ 0% | 0/1 | Aggregate logic chưa đúng |

## 3 fix đã thực hiện

### 1. Cải thiện LLM prompt (search_service_v4.py:372-389)
**Vấn đề**: Prompt cũ quá ngắn (~250 tokens), thiếu chi tiết và ví dụ cụ thể
**Giải pháp**: 
- Thêm quy tắc chi tiết cho từng field (10 quy tắc)
- Thêm ví dụ cụ thể với input/output
- Làm rõ khi nào dùng scope="continuation" vs "new"
- Hướng dẫn xử lý location, price, year, sort
**Kết quả**: 
- Topic accuracy: 82.1% ✅
- Latency giảm 3x: 7268ms → 2387ms ✅

### 2. Fix location code expansion (rule_intent.py:212)
**Vấn đề**: `codes_out.extend(codes)` gây ra lỗi mở rộng mã tỉnh
- VD: "Hà Nội" trả về ["101","01","213","15"] thay vì ["101"]
- Case 1 fail: expected ["101"], got ["101","01","213","15"]
- Case 4 fail: expected ["221","223"], got ["221","223","24"]

**Giải pháp**: Đổi sang `codes_out.append(codes[0])` - chỉ lấy mã chính
**Kết quả**: Filters accuracy tăng từ 33.3% → 35% ✅

### 3. Fix LLM provider config (config.py:51)
**Vấn đề**: `LLM_PROVIDER: str = "anthropic"` không khớp với endpoint thực tế
- User dùng Gemini qua xah.io proxy với DeepSeek-compatible endpoint
- Backend log: "LLM ANALYSIS FAILED: TimeoutError"
- Nhiều case trả về metadata=null

**Giải pháp**: Đổi sang `LLM_PROVIDER: str = "deepseek"`
**Kết quả**: 
- Accuracy tăng từ 43.1% → 47.1% ✅
- Scope detection hoạt động (0% → 100%) ✅
- Không còn timeout errors ✅

## Vấn đề còn lại cần fix

### A. Filters (35% accuracy - 13/20 fail)

#### A1. Category exclude không hoạt động
**Case 5**: "xây lắp không phải tư vấn"
- Expected: `category_exclude: ["tư vấn"]`
- Actual: `filters: {}`
- LLM output: `topic: "xây lắp không phải tư vấn"` (không tách filters)
- **Root cause**: Prompt chưa hướng dẫn extract `category_exclude`
- **Fix**: Thêm rule về negation pattern vào prompt

#### A2. Location alias ambiguity
**Case 4**: "Bắc Giang Bắc Ninh"
- Expected: `["221","223"]`
- Actual: `["221","223","24"]` (thêm "24" = Bắc Kạn)
- **Root cause**: "Bắc" match alias của Bắc Kạn
- **Fix**: Cải thiện `_match_provinces` để ưu tiên exact match

#### A3. Price parsing
Một số case price_min/price_max không parse đúng
- **Fix**: Kiểm tra regex `_RANGE`, `_MAX`, `_MIN` trong rule_intent.py

### B. Sort (0% accuracy - 1/1 fail)
**Cần kiểm tra**:
- LLM có sinh ra sort field không?
- rule_intent.py có override sort không?
- Backend có apply sort vào Elasticsearch query không?

### C. Method detection (66.7% - 2/6 fail)

#### C1. Reference detection
**Case 9**: "gói đó đóng thầu khi nào"
- Expected: `method: "reference", no_new_search: true`
- Actual: `method: "hybrid"` và đã search mới
- **Root cause**: Backend không detect được đây là câu hỏi thuộc tính (close_date)
- **Fix**: Cải thiện `detect_attribute()` trong rule_intent.py

#### C2. Pagination detection
**Case 8**: "thêm 5 gói nữa"
- Expected: `method: "pagination"`
- Actual: `method: "hybrid"` và search query "thêm 5 gói nữa"
- **Root cause**: Backend không có logic phát hiện pagination request
- **Fix**: Thêm pagination pattern detection

### D. Fast path (0% - 2/2 fail)

**Case 6**: "BP2300411804" (bid_code)
- Expected: `fast_path: "bid_code", method: "fastpath"`
- Actual: `method: "fastpath"` nhưng `fast_path` field không có
- **Fix**: Backend cần return fast_path field trong metadata

**Case 7**: "hôm nay ngày mấy" (casual)
- Expected: `fast_path: "casual", method: "casual"`
- Actual: `method: "casual"` nhưng `fast_path` field không có
- **Fix**: Backend cần return fast_path field trong metadata

### E. Chưa implement (0% accuracy)
Các field này chưa có logic xử lý:
- `needs_clarification` - phát hiện câu hỏi mơ hồ (case 3: "y tế và giáo dục")
- `compare_entities` - so sánh 2+ thực thể
- `no_new_search` - không search mới khi là reference query
- `focus_rank` - chọn gói thứ N từ danh sách trước
- `clarification_question` - sinh câu hỏi làm rõ
- `no_silent_relaxation` - không tự động nới lỏng filter
- `total` - aggregate sum/count

## Test cases gây lỗi cụ thể

### Case 1: Location expansion
```json
Query: "gói thầu xây dựng ở Hà Nội dưới 5 tỷ"
Expected: filters.location.include = ["101"]
Actual: ["101","01","213","15"]
Status: ✅ FIXED (rule_intent.py:212)
```

### Case 2: Continuation detection
```json
Query: "thêm điều kiện năm 2024"
Expected: scope = "continuation"
Actual: scope = "continuation"
Status: ✅ FIXED (regex + LLM provider)
```

### Case 3: Ambiguity detection
```json
Query: "gói thầu y tế và giáo dục"
Expected: needs_clarification = true
Actual: needs_clarification field không có
Status: ❌ NOT IMPLEMENTED
```

### Case 5: Category exclude
```json
Query: "xây lắp không phải tư vấn"
Expected: category_exclude = ["tư vấn"]
Actual: filters = {}
Status: ❌ FAILED - LLM không extract negation
```

## Action items cho agent tiếp theo

### Priority 1 (blocking nhiều case)
1. **Fix category_exclude** - thêm vào prompt rule về negation
2. **Fix sort** - debug tại sao sort=null trong tất cả case
3. **Fix fast_path field** - backend cần return trong metadata

### Priority 2 (quality improvement)
4. **Fix location alias** - Bắc Giang/Bắc Ninh không nên match Bắc Kạn
5. **Fix reference detection** - "gói đó đóng thầu khi nào" nên dùng cached result
6. **Fix pagination** - "thêm 5 gói nữa" không nên search lại

### Priority 3 (new features)
7. **Implement needs_clarification** - phát hiện câu hỏi mơ hồ
8. **Implement compare_entities** - so sánh logic
9. **Implement aggregate** - sum/count/avg logic

## Files cần check

### Backend
- `backend/app/services/search_service_v4.py` - LLM prompt (lines 372-389)
- `backend/app/services/rule_intent.py` - Rule parsing logic
  - Line 212: location code fix ✅
  - Line 37-42: continuation regex fix ✅
  - Line 30: negation pattern (cần cải thiện cho category_exclude)
  - Line 49-55: attribute patterns (cần thêm cho reference query)
- `backend/app/services/rag_service.py` - Search execution & sort
- `backend/app/config.py` - Line 51: LLM_PROVIDER ✅

### Test
- `backend/test_v4_comprehensive/run_test.py` - Test runner
- `backend/test_v4_comprehensive/cases.jsonl` - 51 test cases
- `backend/test_v4_comprehensive/analysis_report.txt` - Latest results
- `backend/test_v4_comprehensive/raw_analysis_turns.jsonl` - Full test data

## So sánh 2 bộ test

### Test 1: test_v4_comprehensive (51 cases) ✅
- **File**: `backend/test_v4_comprehensive/`
- **Kết quả**: 47.1% (24/51 pass)
- **Scope**: Kiểm tra metadata fields của V4 API (scope, filters, topic, output_mode, sort, method, fast_path, etc.)
- **Đã chạy**: ✅ Với 3 fix mới nhất

### Test 2: eval_golden.py (100 cases) ❌
- **File**: `backend/eval_golden.py` + `backend/config/eval_100.json`
- **Kết quả**: Chưa chạy được (UnicodeEncodeError khi print tiếng Việt trên Windows console)
- **Scope**: Chỉ chấm filter accuracy (location, year, price_min, price_max) - không kiểm tra các field khác
- **Lý do chưa chạy**: 
  ```
  File "eval_golden.py", line 97
  print(f"Golden set: {len(cases)} câu, {total} điều kiện chấm được")
  UnicodeEncodeError: 'charmap' codec can't encode character 'đ'
  ```
- **Fix cần thiết**: Sửa encoding hoặc redirect output sang file

### So sánh khác biệt

| Aspect | test_v4_comprehensive | eval_golden.py |
|--------|----------------------|----------------|
| Cases | 51 | 100 |
| Fields kiểm tra | 13 fields (scope, filters, topic, output_mode, sort, method, etc.) | 4 fields (location, year, price_min, price_max) |
| Test framework | Custom test runner | Async direct call to IntentAnalyzer |
| Output | analysis_report.txt + raw_analysis_turns.jsonl | Console print |
| Status | ✅ Đang hoạt động | ❌ Lỗi encoding |
| Latency tracking | ✅ p50/p95 | ✅ p50/p95/max |
| Source tracking | ❌ | ✅ (llm vs rule) |

### Khuyến nghị
1. **Ưu tiên test_v4_comprehensive** - kiểm tra đầy đủ hơn và đang hoạt động
2. **Fix eval_golden.py** - thêm `import sys; import io; sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')` vào đầu file
3. **Sau khi fix xong các vấn đề priority 1-2**, chạy cả 2 bộ test để so sánh:
   - eval_golden focus vào filter accuracy với 100 cases
   - test_v4_comprehensive focus vào đầy đủ metadata fields với 51 cases

## Ghi chú về các fix

### Tại sao scope accuracy nhảy từ 0% → 100%?
Trước khi fix LLM_PROVIDER, nhiều case timeout → metadata=null → không đánh giá được scope. Sau khi fix:
- Case 2 ("thêm điều kiện năm 2024"): scope="continuation" ✅
- Case 3 ("gói thầu y tế và giáo dục"): scope="continuation" (LLM output, đúng vì "và" không phải reference)
- Regex fix (`|\bthêm\b|\bcòn\b|\bnữa\b`) hoạt động đúng

### Tại sao filters chỉ tăng từ 33.3% → 35%?
Fix location code chỉ giải quyết 1 vấn đề (expansion), còn lại:
- Category exclude chưa hoạt động (case 5)
- Location alias ambiguity (case 4)
- Price parsing có thể còn lỗi
- Year parsing có thể còn lỗi

### Latency cải thiện như thế nào?
Prompt dài hơn (250 → 500 tokens) nhưng latency giảm 3x do:
- Gemini endpoint nhanh hơn (xah.io proxy)
- Prompt có cấu trúc rõ ràng → LLM sinh nhanh hơn
- Không còn timeout retry
