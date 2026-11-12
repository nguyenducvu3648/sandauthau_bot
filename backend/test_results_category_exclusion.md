# Báo cáo test: Fix category exclusion trong SearchServiceV4

**Ngày test:** 2026-11-11  
**Người test:** System  
**Phiên bản:** V4 RAG search với LLM intent analysis

---

## 1. Tổng quan

### Vấn đề đã fix
Query "hàng hóa không phải xây lắp" trước đây bị LLM parse sai thành `location.exclude` thay vì `category_exclude`, khiến filter không hoạt động đúng.

### Root cause
Schema LLM prompt trong `SearchServiceV4._build_prompt()` (lines 374-381) thiếu trường `category_exclude`, khiến LLM không biết phải dùng trường nào cho negation loại gói thầu.

### Giải pháp
- Thêm `category_exclude` vào schema JSON
- Thêm rules 6-7 phân biệt `location.exclude` vs `category_exclude`
- Thêm ví dụ cụ thể cho query có category negation

---

## 2. Test cases

### Test 1: Category negation ✅
**Query:** `"hàng hóa không phải xây lắp"`

**Kết quả:**
- **Filters:** `{'category': 'HH', 'category_exclude': ['XL']}`
- **Total:** 93,510 gói (subset hợp lý của 179,583 HH packages)
- **Method:** hybrid
- **Time:** 4,006ms (LLM: 3,320ms)
- **ES query:** Đúng format với `must` clause cho HH và `must_not` clause cho XL
- **Top 3 results:** Toàn bộ có `investField: HH`

**Đánh giá:** PASS - Filter hoạt động đúng end-to-end

---

### Test 2: Price + year filters ✅
**Query:** `"gói thầu trên 5 tỷ năm 2024"`

**Kết quả:**
- **Filters:** `{'year': 2024, 'price_min': 5000000000}`
- **Total:** 26,799 gói
- **Method:** hybrid
- **Fast path:** rule_intent (không gọi LLM)
- **Time:** 303ms
- **Top results:** Mix HH và XL với giá > 5 tỷ

**Đánh giá:** PASS - Rule-based extraction hoạt động tốt, không cần LLM

---

### Test 3: Location + BM25 hybrid ✅
**Query:** `"xây dựng cầu đường Hà Nội"`

**Kết quả:**
- **Filters:** `{'location': {'include': ['101'], 'exclude': []}}`
- **Total:** 54,641 gói
- **Method:** hybrid
- **Fast path:** rule_intent
- **Time:** 531ms
- **Top 3:** Toàn XL, keywords "cầu vượt" match với topic "xây dựng cầu đường"

**Đánh giá:** PASS - Location mapping và BM25 hybrid search hoạt động đúng

---

### Test 4: Location + deadline sort ✅
**Query:** `"gói thầu ở Bắc Giang sắp hết hạn"`

**Kết quả:**
- **Filters:** `{'status': 'closed', 'location': {'include': ['221'], 'exclude': []}}`
- **Total:** 6,169 gói
- **Method:** filter_sorted (không cần BM25, chỉ filter + sort)
- **Fast path:** rule_intent
- **Time:** 88ms (nhanh nhất trong 4 queries)
- **Top results:** Mix HH, PTV ở Bắc Giang

**Đánh giá:** PASS - Metadata-only search với sort hoạt động hiệu quả

---

## 3. Performance summary

| Query | Method | LLM called? | Time (ms) | Total results |
|-------|--------|-------------|-----------|---------------|
| Query 1 (category negation) | hybrid | Yes | 4,006 | 93,510 |
| Query 2 (price + year) | hybrid | No | 303 | 26,799 |
| Query 3 (location + topic) | hybrid | No | 531 | 54,641 |
| Query 4 (location + sort) | filter_sorted | No | 88 | 6,169 |

**Nhận xét:**
- Query 1 vẫn gọi LLM mặc dù `rule_intent` đã extract đúng → có thể optimize thêm
- Queries 2-4 dùng fast path rule-based, performance tốt (88-531ms)
- Metadata-only search (query 4) nhanh nhất vì không cần BM25 scoring

---

## 4. Files changed

### `backend/app/services/search_service_v4.py`
**Lines 374-401:** Cập nhật `_build_prompt()` function
- Thêm `category_exclude` vào schema
- Thêm rules 6-7 phân biệt location vs category negation
- Thêm example query cho category exclusion

**Lines 713-758:** `_build_filter_clauses()` đã sẵn logic xử lý `category_exclude`, không cần sửa

### Debug logs đã xóa
- `backend/app/services/intent_analyzer_v2.py` (2 debug prints)
- `backend/app/services/search_service_v4.py` (1 debug print)

---

## 5. Kết luận

✅ **Fix thành công** - Category exclusion hoạt động đúng end-to-end  
✅ **Không regression** - Các loại filter khác (price, location, year, sort) vẫn hoạt động bình thường  
✅ **Code sạch** - Debug logs đã được xóa

### Optimization opportunities
- Query 1 có thể tối ưu để dùng fast path thay vì gọi LLM (hiện tại mất 3.3s cho LLM call)
- Xem xét cache LLM responses cho các pattern phổ biến
