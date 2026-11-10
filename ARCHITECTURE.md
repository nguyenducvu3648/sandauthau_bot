# Kiến trúc hệ thống RAG tra cứu đấu thầu

Cập nhật: 2026-11-05. Tài liệu này mô tả trạng thái code thực tế để agent/dev khác
kiểm chứng, không phải spec mong muốn.

## 1. Tổng quan luồng

```
Browser (frontend/index.html + app.js)
   │ POST /search/v4/answer  (SSE)
   ▼
FastAPI (backend/app/main.py)
   └─ routers/search.py :: search_v4_with_answer()
        ├─ SessionStore.get_history(session_id)      # lịch sử hội thoại
        ├─ SearchServiceV4.search(...)               # pipeline 8 bước
        │    ├─ STEP 1 FastPath: mã gói thầu / casual
        │    ├─ STEP 2  Pagination từ session
        │    ├─ STEP 2b Tham chiếu ("gói đó", "gói thứ 2") → mget từ session, KHÔNG search
        │    ├─ STEP 3 Intent: luật trước (rule_intent) → LLM chỉ khi luật bí
        │    ├─ STEP 4 merge session + chọn method
        │    ├─ STEP 5 hybrid search (BM25 + kNN) + RRF + rerank
        │    │          hoặc filter_sorted khi câu có sort tường minh
        │    ├─ STEP 6 auto-relax filter khi 0 kết quả
        │    └─ STEP 7/8 aggregation + lưu session (ranked_ids, focus_id)
        ├─ nếu method == "casual"    → RAGService.generate_casual_response()
        ├─ nếu tham chiếu + hỏi 1 thuộc tính → RAGService.answer_attribute() (template, 0 LLM)
        └─ ngược lại                 → RAGService.generate_answer(query, docs, history)
   ▼
SSE events: metadata → chunk* → citations → done   (hoặc error)
```

Backend: FastAPI + uvicorn, port 8000. Frontend: static HTML/JS, `python -m http.server 3001`.
Mỗi request gọi Elasticsearch trực tiếp, không có cache tầng giữa cho `/v4`
(`CacheService` chỉ dùng ở endpoint `/search/auto` và `/search/answer` cũ).

## 2. Prompt nằm ở đâu

Tất cả prompt đều **hardcode trong code Python**, không có file prompt riêng,
không có template engine.

| Prompt | Vị trí | Dùng khi |
|---|---|---|
| `CASUAL_SYSTEM_PROMPT` | `app/services/rag_service.py` (đầu file) | câu xã giao / kiến thức chung |
| `ANSWER_SYSTEM_PROMPT` | `app/services/rag_service.py` (đầu file) | trả lời dựa trên docs tìm được |
| `_now_context()` | `rag_service.py` | chèn ngày/giờ hiện tại vào system message |
| Intent analysis prompt | `search_service_v4.py :: IntentAnalyzer._build_prompt()` | bóc intent/filter/method từ câu hỏi |
| `IntentAnalyzer.SCHEMA` | `search_service_v4.py` (class attr) | JSON schema LLM phải trả |
| Prompt v2 (legacy) | `app/services/intent_analyzer_v2.py` | chỉ endpoint `/search/auto`, `/search/answer` cũ |

Muốn đổi giọng điệu bot: sửa `ANSWER_SYSTEM_PROMPT` / `CASUAL_SYSTEM_PROMPT`.
Muốn đổi cách bóc filter: sửa luật trong `rule_intent.py` trước, `_build_prompt()` sau.

`_build_prompt()` đã rút từ ~2000 token xuống ~250: bỏ dump schema, bỏ dump danh
mục tỉnh. LLM trả **tên tỉnh**, code map sang mã (`LocationService`). Đừng nhồi
catalogue vào prompt lại — đó là nguyên nhân chính của 7-15s trước đây.

## 3. Bộ nhớ hội thoại

Hiện tại: **`SessionStore` — dict in-memory trong process Python**
(`app/services/session_store.py`). Không có Redis, không DB, không framework
memory (không LangChain/LlamaIndex).

```python
_sessions: Dict[str, Dict[str, Any]] = {}   # class attribute
```

Mỗi session lưu: `filters`, `topic`, `ranked_ids`, `focus_id`, `offset`,
`total_matched`, `history`. `SearchServiceV4` ghi **thẳng vào dict** (STEP 2b/7/8),
không qua setter — `SessionStore` chỉ còn `get` / `clear` / `add_turn` /
`get_history`. Các setter cũ (`save_results`, `next_page`, `save_plan`,
`mark_clarification`) đã xoá: không chỗ nào gọi, và chúng dùng bộ tên khác
(`last_result_ids`, `last_offset`) nên đọc code dễ tưởng có 2 nguồn sự thật.

Hai field then chốt cho câu follow-up:
- `ranked_ids` — ID theo thứ tự đã rerank của lượt trước → "gói thứ 2" = `ranked_ids[1]`.
- `focus_id` — gói đang bàn tới, set khi kết quả chỉ có 1 doc (tra mã, tham
  chiếu) → "gói đó" trỏ vào đây. Nhiều gói mà không có focus thì **hỏi lại**,
  không đoán.

Chiến lược nhớ: **sliding window** — giữ `MAX_HISTORY_TURNS = 10` lượt gần nhất
(`add_turn()` cắt bớt đầu danh sách). Lịch sử được chèn nguyên văn vào
`messages` giữa system prompt và câu hỏi mới.

Hạn chế đã biết:
- Mất hết khi restart process. Không chia sẻ được giữa nhiều worker uvicorn.
- Không có TTL → session cũ tích tụ, rò rỉ bộ nhớ nếu chạy lâu.
- Quá 10 lượt là quên hẳn, không tóm tắt lại.
- `history` lưu nguyên câu trả lời dài (có thể >1000 token/lượt) → prompt phình nhanh.

Hướng nâng cấp (theo mức công sức tăng dần):
1. **Redis** thay dict: sống sót restart, chạy được nhiều worker, có TTL sẵn.
   Đổi `SessionStore` sang Redis hash là đủ, không đụng chỗ gọi.
2. **Summarization buffer**: khi history vượt N token, gọi LLM tóm tắt các lượt
   cũ thành 1 message `system`, giữ nguyên 2-3 lượt gần nhất. Giải quyết cả
   "quên sau 10 lượt" và "prompt phình".
3. **Tóm tắt trước khi lưu**: chỉ lưu bản rút gọn câu trả lời của bot vào
   history (ví dụ 200 token), thay vì toàn văn.
4. **Vector memory** (chỉ khi thật cần): embed từng lượt, retrieve lượt liên
   quan theo semantic. Phù hợp hội thoại rất dài; với 10-20 lượt thì over-engineer.

Thư viện tham khảo: Redis + `redis-py`; `langchain` có
`ConversationSummaryBufferMemory` và `RedisChatMessageHistory` nếu muốn khỏi tự
viết; `mem0` / `zep` là service memory chuyên dụng. Tự viết (2) chỉ ~50 dòng,
không cần thêm dependency.

## 4. Dữ liệu và Elasticsearch

ES 9.x, index `dauthaus_prod_526k_v2`: **452.000 docs, 1.23 GB**, 28 fields.

Mọi thứ nằm trong ES, **không có MongoDB trong luồng request**, không có vector
store riêng:
- Dữ liệu gốc (bidName, bidPrice, locations, ngày tháng...) → `_source` của ES
- `search_text` (text) → BM25
- `embedding` (`dense_vector`, **384 dims**, cosine, indexed) → kNN

**Không có chunking.** Mỗi gói thầu = 1 document = 1 embedding. Docs ngắn (tên
gói + bên mời thầu + metadata) nên không cần cắt đoạn.

Embedding sinh tại request time cho query (`app/services/embedding.py`,
sentence-transformers 384 dims, warm-up lúc khởi động service).

Field quan trọng cần biết:
- `bidPrice` (long) — giá gói thầu. **`bidValue` KHÔNG tồn tại** trong index.
- `bidNo` (text + sub-field `.keyword`) — mã gói. `term` query **phải** dùng
  `bidNo.keyword`, vì `term` trên field `text` không khớp.
- `bidCloseDate` / `bidOpenDate` / `publicDate` (date) — đều có đủ 452k docs.
  `deadline` rỗng hoàn toàn (0 docs), đừng filter theo nó.
- `locations` (object) — là **list of dict**
  `{provCode, provName, districtCode, districtName, wardCode, wardName}`,
  không phải list string. Filter theo `locations.provCode` (keyword).

## 5. Search: hybrid + RRF + rerank

`SearchExecutor.search_hybrid()` (`search_service_v4.py`):
1. BM25 `multi_match` trên `search_text^3`, `bidName^2`, `procuringEntityName`,
   `fuzziness=AUTO`, `prefix_length=2`
2. kNN trên `embedding`, `k=40`, `num_candidates=max(k*10, 100)`
3. Hai query chạy song song qua `ThreadPoolExecutor(max_workers=2)`
4. Gộp bằng RRF (`k=60`), trả tối đa 50 ranked IDs
5. Rerank: boost theo deadline gần (≤30 ngày) + giá trị gói, rồi cắt những doc
   có score < 30% max

Filter được áp dụng vào **cả** BM25 (`bool.filter`) và kNN (`knn.filter`), nên
filter đúng là điều kiện tiên quyết để docs chính xác.

ES thật là **9.5.5 / Lucene 10.5.1**. kNN ở bản này đã là HNSW approximate sẵn,
không cần đổi sang `knn` query hay thêm `rescore` — đã kiểm, không sửa gì.

### Các method `SearchResult.method` có thể trả về

| method | Khi nào | Chi phí |
|---|---|---|
| `casual` | câu xã giao, không query ES | 1 LLM (trả lời) |
| `fastpath` | câu có mã gói thầu | 0 LLM phân tích |
| `reference` | "gói đó", "gói thứ 2" → mget từ `ranked_ids`/`focus_id` | **0 LLM** nếu hỏi 1 thuộc tính |
| `pagination` | "tiếp", "thêm nữa" → cắt tiếp `ranked_ids` | 0 LLM phân tích |
| `hybrid` | mặc định: BM25 + kNN + RRF + rerank | 0-1 LLM phân tích |
| `filter_sorted` | câu có sort tường minh ("đắt nhất", "mới nhất") | 0-1 LLM phân tích |
| `filter_only` | chỉ có filter, không có topic | 0-1 LLM phân tích |

`filter_sorted` tồn tại vì rerank theo relevance **ghi đè ý user**: hỏi "gói đắt
nhất" mà xếp theo điểm BM25 thì gói đắt nhất không lên đầu. Có `analysis.sort`
thì đi thẳng ES sort (`SORT_FIELDS`), bỏ rerank.

## 5b. Bóc intent: luật trước, LLM sau

`app/services/rule_intent.py` — regex thuần, 0ms, dùng ở 2 chỗ:

1. **Đường tắt**: câu không có tín hiệu khó → trả luôn, **không gọi LLM**.
2. **Hạ cấp**: LLM chết/timeout → luật đỡ, `source="rule_degraded"`.

Luật bóc được: giá (`từ X đến Y`, `dưới`, `trên`), năm, tỉnh (tất cả tỉnh trong
câu, khớp alias dài nhất trước), trạng thái (`đang mở thầu` / `đã đóng`), sort
(`đắt nhất` / `rẻ nhất` / `mới nhất` / `sắp hết hạn`).

Luật **tự nhận là bí** → `needs_llm=True` → gọi LLM: phủ định (`không phải`,
`ngoài`, `trừ`), so sánh, thống kê (`có bao nhiêu`, `tổng`, `top N`), thời gian
tương đối (`tháng này`, `3 ngày tới`).

Đo trên golden set 100 câu: **87 câu dùng luật, 13 câu gọi LLM**.

### Hạ cấp trung thực

`SearchResult` có 3 field để user thấy đúng chuyện gì xảy ra:

- `intent_source` — `llm` | `rule` | `rule_degraded`
- `degraded` — LLM chết, đang chạy bằng luật
- `unapplied` — danh sách ý **KHÔNG áp dụng được** (vd `["loại trừ"]`)

Router trả thêm `filters_applied` (dạng chữ: `["địa điểm: Hà Nội", "giá ≤ 1 tỷ"]`)
trong event `metadata`, và khi `degraded` thì chèn thẳng vào câu trả lời:
`⚠️ Chưa áp dụng được: loại trừ...`. Nguyên tắc: **không được im lặng bỏ điều
kiện** — user không biết thì tưởng kết quả đúng.

## 6. Chất lượng retrieval — đo được bao nhiêu

### 6.1 Precision@10 (`backend/check_retrieval.py`, cần backend chạy)

Kết quả 2026-11-05, sau khi chuyển sang luật-trước + provider mới:

| Query | total matched | Precision@10 | Latency (trước → sau) |
|---|---|---|---|
| thiết bị y tế ở Hà Nội | 57.706 | 10/10 | 5.731ms → **2.982ms** |
| gói thầu xây dựng trên 10 tỷ | 30.620 | 10/10 | 15.929ms → **1.844ms** |
| gói thầu tư vấn giám sát ở Hải Phòng dưới 1 tỷ | 2.061 | 10/10 | 15.280ms → **2.344ms** |
| mua sắm máy tính năm 2024 | 133.971 | 10/10 | 15.903ms → **2.414ms** |

40/40 giữ nguyên, latency giảm 2-8 lần. `total` của query 2 và 3 giảm
(45.973→30.620, 5.464→2.061) vì luật bóc filter chặt và nhất quán hơn LLM —
không phải mất kết quả, mà là bớt kết quả lọt.

Trước khi sửa các bug ở 6.4, cùng bộ test này ra **5/10, 3/10, 0/10, 2/10** và
`total` luôn ~350-430k (gần bằng cả index) — dấu hiệu filter không áp dụng.

### 6.2 Golden set 100 câu (`backend/eval_golden.py`, không cần server)

```
Golden set: 100 câu, 27 điều kiện chấm được
Bóc đúng: 27/27 = 100.0%
Nguồn phân tích: {'rule': 87, 'llm': 13}
Latency phân tích: p50=0ms p95=2132ms max=2683ms
```

p50=0ms vì 87% câu không gọi LLM. Chỉ 27/100 câu trong `config/eval_100.json` có
`expected_filters` chấm máy được; còn lại chỉ có câu hỏi.

**`config/eval_100.json` ghi sai mã tỉnh ở vài câu** — đã đối chiếu trực tiếp với
ES: `403` là **Nghệ An** chứ không phải Quảng Ninh; `31`/`22`/`124`/`27`/`106`/`24`
đều ra **0 docs**; câu "Thầu ở Bắc Giang, Bắc Ninh" golden ghi `56` (= Khánh Hoà).
Mã đúng: `103`=Hải Phòng, `225`=Quảng Ninh, `221`=Bắc Giang, `223`=Bắc Ninh.
`eval_golden.py` vì vậy chấm location theo **tên tỉnh**, và khi golden lệch thì
lấy tỉnh nêu trong câu hỏi làm chuẩn (in ra riêng, không tính là sai).
File golden nên được sửa lại — chưa sửa vì đó là dữ liệu đánh giá của bạn.

### 6.3 Benchmark provider (`backend/bench_models.py`)

5 model × 7 case × 3 vòng, cùng prompt phân tích intent:

| model | p50 | p95 | fail | đúng |
|---|---|---|---|---|
| **cuzem3/gemini-3.8-flash-low** ← đang dùng | **2.116ms** | **2.328ms** | 0 | **100%** |
| tranhieu13102003/claude-haiku-5-5 | 11.367ms | 23.263ms | 0 | 100% |
| gemini-3.8-flash | 6.165ms | 34.278ms | 2 | 90% |
| glm-5.3-flash | 697ms | 2.820ms | 20 | 5% |
| deepseek-v4-flash (cũ) | 3.356ms | 6.147ms | 8 | 62% |

`glm-5.3-flash` nhanh nhất nhưng chỉ đúng 5% → vô dụng. Chọn theo số đo, không
theo cảm giác.

### 6.4 Bug đã sửa

1. **Model reasoning phá `max_tokens`** (nguyên nhân "proxy trả content rỗng")
   `deepseek-v4-flash` đốt 166-200 token vào `reasoning_content` trước khi viết
   `content`. Với `max_tokens=200` → `finish_reason="length"`, `content=""`,
   26/30 lời gọi rỗng. Không phải lỗi mạng. Sửa: đổi model + `DEEPSEEK_MAX_TOKENS`
   500 → 1200.

2. **Prompt phân tích quá to** — dump cả schema + danh mục tỉnh, ~2000 token.
   Rút còn ~250 token, LLM trả tên tỉnh, code map sang mã.

3. **Timeout 15s** — giữ timeout cao chỉ kéo dài câu trả lời sai. Hạ xuống **4s**
   rồi hạ cấp sang luật (`rule_degraded`) và **nói cho user biết**.

4. **Fallback xoá hết filter** → thay bằng `rule_intent.parse()`
   (test: `test_rule_intent.py`). `_regex_fallback()` cũ đã xoá.

5. **Filter giá trỏ field không tồn tại** (`_build_filter_clauses()`)
   Dùng `bidValue`, index chỉ có `bidPrice`. Đo trên ES: `range bidValue >= 10 tỷ`
   → 0 docs; `bidPrice >= 10 tỷ` → 47.623 docs. Sửa 4 chỗ: filter, sort
   `price_desc`, agg `price_stats`, rerank `value_boost`.

6. **Tra mã gói thầu luôn 0 kết quả** — `term` trên field `text` không khớp,
   đổi sang `bidNo.keyword`.

7. **`ValueError: too many values to unpack`** (STEP 6 auto-relax)
   `search_hybrid()` trả 3 giá trị, code relax unpack 2. Bị che vì timeout khiến
   `total` không bao giờ bằng 0 nên nhánh relax không chạy.

8. **Câu follow-up search lại từ đầu** — "gói đó đóng thầu khi nào?" chạy hybrid
   mới, panel hiện 10 gói không liên quan. Thêm STEP 2b + `focus_id` +
   template trả lời: **12ms, 0 lời gọi LLM**.

9. **Sort tường minh bị rerank ghi đè** — "gói đắt nhất" xếp theo BM25.
   Thêm method `filter_sorted` + `price_asc` vào `SORT_FIELDS`.

10. **Alias tỉnh khớp trong lòng từ khác** — "hp" khớp "thiết bị hpc".
    Alias ≤4 ký tự phải khớp nguyên từ (`_find_alias`).

11. **Chỉ bóc được 1 tỉnh mỗi câu** — "Hải Phòng và Quảng Ninh" mất 1 tỉnh.
    `_match_provinces()` bóc tất cả, ưu tiên alias dài nhất, loại trùng và chồng span.

### 6.5 Việc còn lại

- **Data chủ yếu là 2023**: cả index chỉ có **15 docs** `bidCloseDate >= 2026-11-05`.
  Nên câu "đang mở thầu" ra rất ít kết quả — đúng dữ liệu, không phải bug.
- **Chưa làm** (theo thứ tự đáng làm): template cho câu tra mã gói (giờ vẫn gọi
  LLM ~3s); cache kết quả phân tích theo query đã normalize + ngày; so sánh 2 gói
  cụ thể bằng diff field trong code (không cần LLM); hedging sang provider thứ 2
  sau ~2.5s.
- Precision@10 chỉ đo trên 4 query. 73/100 câu golden không có `expected_filters`
  nên không chấm máy được.
- `pytest` còn 13 test chưa chạy — thiếu `asyncio_mode=auto` trong config.

## 7. Chạy và kiểm thử

```powershell
cd D:\ProjectPython\sandauthaubot
.\START.bat          # backend 8000 + frontend 3001
```

Lưu ý môi trường: `START.bat` gọi thẳng `C:\Python312\python.exe`. Hai venv
trong repo đều **không chạy được** app này — `backend/.venv` thiếu `uvicorn` và
`openai`, `mongo_sample_export/.venv` thiếu `uvicorn`. File `.bat` phải giữ
line-ending CRLF, `sed -i` trên Git Bash sẽ phá nó.

| Script | Kiểm gì | Cần server? |
|---|---|---|
| `backend/test_rule_intent.py` | ~35 assert: filter/status/sort/tỉnh/tham chiếu | không |
| `app/services/session_store.py` (chạy trực tiếp) | sliding window 10 lượt, `clear` | không |
| `backend/eval_golden.py` | bóc filter trên `config/eval_100.json` | không |
| `backend/check_retrieval.py` | Precision@10 trên 4 query verify được | có |
| `backend/test_chat_flow.py` | 6 case SSE: casual, tra mã, tham chiếu, status, sort, phủ định | có |
| `backend/test_sse_stream.py` | đếm SSE event + time-to-first-chunk | có |
| `backend/bench_models.py` | p50/p95 + độ đúng của nhiều model | không |
| `backend/bench_llm.py` | p50/p95 của 1 lời gọi intent | không |

Chạy: `PYTHONIOENCODING=utf-8 C:\Python312\python.exe <script>`
(cần `PYTHONIOENCODING` vì console Windows cp1252 crash trên text tiếng Việt).

Bẫy khi tự viết script đo: **tạo `httpx.Client` mới cho mỗi request tốn ~2s trên
Windows**, đủ để đo sai hoàn toàn. Dùng 1 client chung, và tin `took_ms` từ
server hơn là wall-clock của client.

## 8. Cấu hình

`backend/app/config.py` — **chứa credential ES dạng plaintext**, không commit
thêm chỗ nào khác và không copy vào log. `backend/.env` chứa `DEEPSEEK_API_KEY`,
phải che khi in ra.

- `LLM_PROVIDER = "deepseek"` → `AsyncOpenAI` trỏ vào `DEEPSEEK_ENDPOINT`
  (`https://api.xah.io/v1`), model `cuzem3/gemini-3.8-flash-low` (`.env`).
- `DEEPSEEK_MAX_TOKENS = 1200`. **Đừng hạ xuống dưới ~400**: nếu đổi sang model
  reasoning thì phần `reasoning_content` ăn hết quota và `content` về rỗng.
- Timeout phân tích intent: **4s** (`IntentAnalyzer.analyze`), hết thì hạ cấp
  sang luật. Nâng timeout không phải cách sửa.
- Nhánh `anthropic` tồn tại nhưng không active; `import anthropic` đã chuyển
  vào trong nhánh nên không cần cài package.
- `ELASTICSEARCH_INDEX = "dauthaus_prod_526k_v2"` (tên có "526k" nhưng index
  thật chứa 452k docs).
