# Phase 3 - Phân tích chi tiết vấn đề theo từng bước

## Kiến trúc V4 Search Flow

```
Query → [STEP 1-3: IntentAnalyzer] → [STEP 4-8: SearchService] → ES → Results
```

### STEP 1-3: IntentAnalyzer - Phân tích Intent
**File:** `backend/app/services/search_service_v4.py` (line 224-290)

**Input:** Query string từ user  
**Output:** `IntentAnalysis` object với:
- `filters`: Dict chứa category, location, year, price_min/max, status
- `topic`: Phần còn lại sau khi bỏ filters
- `source`: "rule" hoặc "llm" hoặc "rule_degraded"

**3 con đường phân tích:**

#### Con đường 1: Rule-based (nhanh, không gọi LLM)
**File:** `backend/app/services/rule_intent.py`

**Logic:**
1. Regex extract filters: year, price range, status (open/closed), sort
2. Match category bằng exact phrase: "hàng hóa" → "HH", "xây lắp" → "XL", "tư vấn" → "TV"
3. Fallback keywords nếu exact match fail (line 40-53):
   ```python
   _CATEGORY_KEYWORDS = {
       "HH": ["mua sắm", "thiết bị", "máy móc", "vật tư", ...],
       "XL": ["xây dựng", "thi công", "cầu", "đường", ...],
       "TV": ["tư vấn", "thiết kế", "giám sát", ...]
   }
   ```
4. Match province từ `LocationService._load_provinces()` lookup table (line 219-223)

**Khi nào dùng:** Query đơn giản, không có negation/comparison/relative time

**Vấn đề phát hiện:**

##### 1.1. Category detection miss khi paraphrase
- ❌ "thiết bị y tế" không match "hàng hóa" → miss category
- ✅ Fix: Thêm "y tế" vào keywords HH → detect được
- **Status:** ĐÃ FIX (55% pass rate)

##### 1.2. Location với prefix "tỉnh"
- ❌ "tỉnh Bắc Ninh" không match "Bắc Ninh" trong lookup
- ❌ "UBND tỉnh Bắc Ninh" không match
- **Root cause:** Regex trong `rule_intent.py` line 244-283 chỉ match exact tên tỉnh
- **Status:** CHƯA FIX (3 queries vẫn fail location)

##### 1.3. Mixed language keywords
- ❌ "CCTV", "IoT", "ERP", "LED" không có trong keywords
- ✅ Fix: Thêm vào `_CATEGORY_KEYWORDS["HH"]` → 80% mixed_lang pass
- **Status:** ĐÃ FIX PHẦN LỚN

#### Con đường 2: LLM-based (chậm, 2-4s)
**File:** `backend/app/services/search_service_v4.py` (line 292-430)

**Khi nào trigger:**
- Query có negation: "không phải", "ngoài", "trừ"
- Query có comparison: "so sánh X và Y"
- Query có relative time: "sắp", "gần đây", "tháng này"
- **HOẶC** query có residual nhưng rule không detect được category (line 366-372 `intent_analyzer_v2.py`)

**LLM prompt:**
- System prompt: 450 dòng instructions với category mapping, province list, bid forms
- User prompt: Original query + regex extracted filters
- Response format: JSON với filters dict

**Vấn đề phát hiện:**

##### 2.1. LLM không được gọi khi nên gọi
- Query "thiết bị y tế" có residual nhưng rule không detect category
- **Lý do:** `_needs_llm()` chỉ check negation/comparison/relative_time
- ✅ Fix: Thêm check "has residual + no category" (line 366-372) → trigger LLM
- **Status:** ĐÃ FIX

##### 2.2. LLM timeout (4000ms)
- Một số query phức tạp LLM mất >4s → timeout → fallback rule
- **Impact:** Multi-filter queries fail
- **Status:** CHƯA FIX (cần tăng timeout hoặc optimize prompt)

##### 2.3. LLM override rule category
- Rule detect đúng "HH", nhưng LLM refine lại thành None
- **Root cause:** Prompt instruction "CHỈ thêm filters mới mà regex bỏ sót" không rõ ràng
- **Status:** CẦN KIỂM TRA (có thể ảnh hưởng negation regression)

#### Con đường 3: Degraded (LLM fail → fallback rule)
**Khi nào:** LLM timeout/error → trả về rule result + `source="rule_degraded"`

**Vấn đề:** Queries cần LLM (negation/comparison) sẽ trả kết quả sai

---

### STEP 4-8: SearchService - Query Elasticsearch

**File:** `backend/app/services/search_service_v4.py` (line 500-800)

#### STEP 4: Convert filters → ES query
**Line 421-427:** Convert location name → provCode
```python
if "location" in filters and "include" in filters["location"]:
    codes = []
    for name in filters["location"]["include"]:
        prov_codes = self.location.get_province_codes(name)
        if prov_codes:
            codes.extend(prov_codes)
    filters["location"]["include"] = codes
```

**Vấn đề phát hiện:**

##### 4.1. Location name không convert được
- Input: `filters["location"]["include"] = ["Bắc Ninh"]`
- Expected: Convert sang `["105"]`
- Actual: `get_province_codes("Bắc Ninh")` trả `[]` hoặc `["223"]` (sai code)

**Root cause chi tiết:**
1. `rule_intent.py` line 219-223 gọi `_match_provinces(query, province_lookup)`
2. Lookup table từ `LocationService._load_provinces()` load từ `config/provinces.json`
3. `provinces.json` có entry:
   ```json
   "Bắc Ninh": {"codes": ["105"], "aliases": ["bac ninh", "bacninh"]}
   ```
4. Nhưng query "tỉnh Bắc Ninh" không match vì:
   - `_find_alias()` (line 92-101) chỉ search exact "bắc ninh"
   - "tỉnh bắc ninh" không có trong aliases

**Fix cần làm:**
- Thêm regex trong `_match_provinces()` để strip "tỉnh"/"thành phố" prefix
- Hoặc thêm vào aliases list: "tỉnh bắc ninh", "tinh bac ninh"

**Status:** CHƯA FIX TRIỆT ĐỂ

#### STEP 5-6: Build ES query + Execute
**Line 727-730:** Apply location filter
```python
if "location" in filters and "include" in filters["location"]:
    codes = filters["location"]["include"]
    if codes:
        must.append({"terms": {"locations.provCode": codes}})
```

**Vấn đề:** Nếu `codes = []` (convert fail ở Step 4) → filter không được apply → kết quả quá rộng

#### STEP 7: Hybrid search (BM25 + Vector)
**Line 650-700:** RRF fusion

**Vấn đề phát hiện:**

##### 7.1. Semantic matching fail hoàn toàn (0/5 semantic queries pass)
- Query: "cải thiện lưu thông giữa các khu đô thị"
- Expected: Tìm được "xây dựng cầu đường", "giao thông đô thị"
- Actual: Trả về "mua cây giống", "vật tư xây dựng" (irrelevant)

**Root cause:**
1. Vector embedding model không hiểu paraphrase tiếng Việt
2. "cải thiện lưu thông" embedding xa "giao thông đường bộ" embedding
3. BM25 score cao (lexical match "lưu thông") át mất vector score trong RRF

**Evidence từ ablation study:**
- BM25-only: "Mua cây giống" (score cao vì có "lưu")
- Vector-only: "Cải tạo đường Hàng Sắt" ✓ (đúng semantic)
- Hybrid (RRF): "Mua cây giống" (BM25 dominate)

**Fix cần làm:**
1. Thay embedding model → Vietnamese-optimized (VIE-BERT, PhoBERT)
2. Tune RRF weights: giảm weight BM25, tăng weight Vector
3. Query expansion: "cải thiện lưu thông" → add synonyms "giao thông", "đường bộ"

**Status:** KHÔNG THỂ FIX NHANH (cần retrain/replace model)

---

## Tổng kết vấn đề theo category

### ✅ ĐÃ FIX (28.3% → 55%)
| Category | Pass Rate | Vấn đề | Fix |
|----------|-----------|---------|-----|
| negation | 100% | Category exclude không work | Đã có sẵn trong rule |
| similar_diff | 100% | "sửa chữa" vs "xây mới" | Expand keywords |
| too_broad | 100% | Queries rộng cần clarification | Threshold total > 50k |
| mixed_lang | 80% | CCTV, IoT không detect | Thêm vào keywords |
| short_query | 60% | "đèn LED", "máy tính" | Thêm keywords |
| typo | 60% | "mua sam", "benh vien" | BM25 + deaccent |

### ❌ CHƯA FIX - BƯỚC 1-3 (Intent Analysis)

#### 1. Location extraction fail (3/60 queries)
**Queries:**
- "gói thầu UBND tỉnh Bắc Ninh"
- "bệnh viện tỉnh Bắc Ninh năm 2024"
- "thiết bị y tế ở Bắc Ninh"

**Vấn đề:** `rule_intent.py` line 244-283 không match "tỉnh Bắc Ninh"

**Fix cần:**
```python
# Trong _match_provinces():
def _find_alias_with_prefix(haystack: str, alias: str) -> int:
    # Match "tỉnh Bắc Ninh" hoặc "Bắc Ninh"
    pattern = rf'(?:tỉnh|thành phố|tp\.?\s+)?{re.escape(alias)}'
    m = re.search(pattern, haystack)
    return m.start() if m else -1
```

**Impact:** Multi-filter queries fail vì thiếu location filter

#### 2. Long query category miss (2/5 queries)
**Queries:**
- "gói thầu tư vấn lập báo cáo nghiên cứu khả thi và thiết kế bản vẽ..."
- "mua sắm hệ thống máy tính phần cứng phần mềm và thiết bị mạng..."

**Vấn đề:** Query dài + nhiều keywords → rule keywords match nhưng LLM không được trigger

**Fix cần:** Thêm keywords: "báo cáo", "nghiên cứu", "hệ thống"

**Impact:** Thấp (chỉ 2 queries)

### ❌ CHƯA FIX - BƯỚC 7 (Search)

#### 3. Semantic matching fail hoàn toàn (0/5 queries)
**Root cause:** Embedding model + RRF fusion

**Queries:**
- "cải thiện lưu thông" → không tìm được "giao thông"
- "nâng cao chất lượng khám chữa bệnh" → không tìm được "thiết bị y tế"
- "hiện đại hóa hạ tầng CNTT" → không tìm được "máy tính"

**Fix cần:**
1. Check ES index mapping: vector field có đúng không?
2. Check embedding model ID trong ES config
3. Thay model hoặc fine-tune trên tender data
4. Tune RRF: giảm k_bm25, tăng k_vector

**Impact:** Cao (5/60 queries, 8.3%)

### ❌ KHÔNG FIX ĐƯỢC - ARCHITECTURE

#### 4. Multi-intent fail (0/5 queries)
**Queries:**
- "y tế và giáo dục ở Hà Nội" (2 topics)
- "tư vấn thiết kế và xây lắp trường học" (TV + XL)

**Root cause:** System design chỉ handle 1 intent/query

**Fix cần:** Refactor IntentAnalyzer để trả list of intents → query ES nhiều lần

**Impact:** Cao nhưng cần architecture change (5/60 queries)

---

## Recommendation

### Immediate (1-2 ngày)
1. **Fix location với prefix** (line 244-283 `rule_intent.py`)
   - Impact: +3 queries (+5%)
   - Effort: 30 phút

2. **Expand keywords cho long queries**
   - Thêm: "báo cáo", "nghiên cứu", "hệ thống"
   - Impact: +2 queries (+3%)
   - Effort: 15 phút

**Target: 60% pass rate**

### Medium (1 tuần)
3. **Debug semantic search**
   - Check ES mapping
   - Test embedding model quality
   - Tune RRF weights
   - Impact: +5 queries (+8%) nếu thành công
   - Effort: 2-3 ngày

**Target: 68% pass rate**

### Long-term (2-4 tuần)
4. **Replace embedding model**
   - VIE-BERT hoặc PhoBERT
   - Fine-tune trên tender corpus
   - Impact: Semantic 0% → 80%+
   - Effort: 1-2 tuần

5. **Multi-intent support**
   - Refactor architecture
   - Impact: +5 queries
   - Effort: 1 tuần

**Target: 80%+ pass rate (production ready)**
