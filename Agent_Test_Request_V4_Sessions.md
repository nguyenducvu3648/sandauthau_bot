# YÊU CẦU TEST V4: Hội thoại liên tục trong một session và câu hỏi khó với hybrid

Bạn là **người kiểm thử độc lập** của `SearchServiceV4`. Nhiệm vụ là đo và báo cáo trung thực, không phải chứng minh hệ thống đạt.

## 0. Quy tắc làm việc (bắt buộc)

1. **Không sửa code trong lúc đo.** Gặp lỗi thì ghi lại (mô tả, câu hỏi, kết quả thực tế, kết quả mong đợi, mức độ), sửa ở vòng sau rồi chạy lại toàn bộ.
2. **Viết test trước khi đọc code xử lý** (`rule_intent.py`, prompt phân tích). Test viết theo hành vi đúng của sản phẩm, không theo cách code đang chạy.
3. **Không chỉnh luật hay prompt dựa trên bộ test này.** Muốn chỉnh thì tách bộ test thành phần để chỉnh và phần giữ riêng.
4. **Báo cáo kèm mẫu số.** Không ghi "100% pass" mà không nói bao nhiêu ca, chạy mấy lần.
5. **Nêu rõ những gì chưa test.** Không kết luận "sẵn sàng production".
6. Việc chấm điểm dựa vào dữ liệu thật (DB/ES) và quy tắc xác định được. Phần cần đánh giá chủ quan (độ liên quan, chất lượng câu trả lời) chấm theo thang điểm cố định, **người duyệt lại tối thiểu 30% mẫu**, không dùng chính model đang được test để tự chấm.

## 0b. Cổng kiểm tra harness (làm trước mọi phép đo)

Vòng test trước đã chạy 364 request mà tất cả đều nhận phản hồi rỗng (`metadata: null`, `answer: ""`) và vẫn ra báo cáo có số liệu. Không để điều đó lặp lại.

1. **Gọi tay một request thật** (curl -N hoặc tương đương) đúng đường mà frontend thật gọi. Lưu URL, payload, header, HTTP status và body thô, đính kèm vào báo cáo.
2. **Mỗi lượt ghi** HTTP status, danh sách sự kiện SSE kèm thời điểm từng sự kiện. Nếu status không phải 2xx, body rỗng hoặc thiếu metadata thì **dừng và báo "harness hoặc backend lỗi"**, không tính lượt đó vào bất kỳ chỉ số nào.
3. **Ca canary:** một câu có kết quả biết chắc (ví dụ tra một mã có thật) phải đúng trước khi chạy cả bộ.
4. **Bộ chấm nghiêm:** mỗi khóa trong `expect` hoặc được kiểm tra, hoặc ghi `not_evaluated`. Báo cáo ba con số riêng: pass, fail, not_evaluated. Một ca chỉ pass khi mọi khóa đã được kiểm tra và đều đúng. Tự kiểm tra bộ chấm bằng phản hồi giả cố ý sai (phải fail) và phản hồi giả đúng (phải pass).
5. **Độ trễ đều nhau bất thường** giữa các loại câu (tra mã, hybrid, xã giao) là dấu hiệu đang đo nhầm thứ khác. Phải điều tra trước khi báo cáo.
6. **Thay placeholder** (`{CODE_1}`, `{CODE_2}`) bằng mã thật trước khi gửi; không gửi nguyên văn.
7. Nếu API không trả phân tích, state, danh sách ID, thời gian từng tầng thì **yêu cầu bật chế độ debug** (chỉ môi trường test), không suy đoán.
8. Bắt buộc dùng `golden_analysis_seed.jsonl` và `golden_sessions_seed.jsonl`. Bộ tự viết thêm chỉ để bổ sung và phải nêu rõ.

## 1. Điều kiện cố định

| Hạng mục | Yêu cầu |
|---|---|
| Ngày hiện tại | Cố định `today = 2026-11-04` (truyền vào hệ thống), để thời gian tương đối ổn định |
| Dữ liệu | Một snapshot index cố định, ghi lại số docs và ngày chụp |
| Phiên bản | Ghi commit, model LLM, phiên bản prompt, model embedding, version ES |
| LLM | Nhiệt độ thấp nhất có thể; mỗi ca có LLM chạy **3 lần**, báo cáo độ dao động |
| Cache | Đo hai chế độ riêng: **cache tắt** (đường xấu nhất) và cache bật |
| Warm-up | Gọi khởi động trước khi đo. Tách số liệu "lần đầu" và "đã warm-up" |
| Môi trường | Ghi cấu hình máy chạy (dev hay giống production). Số đo trên máy dev chỉ để tham khảo |
| Thời điểm | Chạy phần đo độ trễ ở ít nhất 3 khung giờ khác nhau (nhà cung cấp LLM dao động theo giờ) |

## 2. Dữ liệu đầu vào

1. `golden_analysis_seed.jsonl`: 52 ca phân tích một lượt.
2. `golden_sessions_seed.jsonl`: 12 phiên, 82 lượt (hội thoại liên tục). Mô tả khóa ở mục 7.
3. **Bộ câu hỏi khó cho hybrid** do bạn viết thêm (mục 5), tối thiểu **60 câu**, phân bổ theo các loại ở mục 5, lấy cảm hứng từ log tìm kiếm và câu hỏi CSKH thật nếu có.
4. Harness thay `{CODE_1}`, `{CODE_2}` bằng mã gói thầu thật có trong snapshot.

## 3. Bốn mục tiêu chính và cách chấm

### 3.1 Thời gian trả lời
Đo mỗi lượt: `t_total`, **`ttfb`** (thời điểm byte đầu tiên, tức khi thẻ kết quả hiện), `t_analysis`, `t_embed`, `t_bm25`, `t_knn`, `t_rerank`, `t_answer_ttfb`, `t_answer_total`, số lời gọi LLM, số token vào/ra, `intent_source` (rule/LLM/hạ cấp), `degraded`.

- Báo cáo **p50/p95/p99 theo từng loại lượt**, không gộp chung: tra theo mã, chỉ lọc, hybrid, thống kê, so sánh, tham chiếu/phân trang, xã giao.
- Mỗi loại tối thiểu **30 mẫu**. Tách đường luật và đường LLM (ép chạy đường LLM bằng cách tắt luật để biết độ trễ xấu nhất).
- Trong phiên: so sánh lượt đầu và các lượt sau, và lượt thứ 10 trở đi (có chậm dần không).
- Báo cáo tỷ lệ hạ cấp, timeout, nhà cung cấp trả rỗng, HTTP 429.
- Ngưỡng khởi điểm: TTFB p50 ≤ 3 s, p95 ≤ 6 s; tổng p95 ≤ 10 s; tham chiếu/phân trang/tra mã p95 ≤ 0,5 s.

### 3.2 Độ chính xác của docs và của câu trả lời

**Docs (kiểm tra tự động, không cần nhãn):**
- `docs_satisfy_filters`: mọi gói trả về phải thỏa filter đang hoạt động (địa điểm, năm, khoảng giá, trạng thái, hạn đóng thầu, loại trừ). Gói vi phạm là lỗi. Ngưỡng 100%.
- `docs_sorted_by`: thứ tự đúng với `sort`.
- `no_duplicate_results` giữa các trang; `docs_unchanged` khi lượt chỉ hỏi về gói đang xem.
- Tổng số trả về ≤ 10 và `total_matched` khác `ranked_count` (không lấy kích thước nhóm ứng viên làm tổng).

**Docs (cần nhãn):** với bộ ở mục 5, đo **Recall@10, MRR, nDCG@10**, tỷ lệ "0 kết quả đúng" và "0 kết quả sai". Dựng nhãn bằng pooling (hợp top 20 của các cấu hình, LLM đề xuất, người duyệt). Với câu không có nhãn thì chấm theo `judge` (thang 0/1/2, người duyệt mẫu).

**Câu trả lời:**
- Mọi số, ngày, mã trong câu trả lời phải khớp dữ liệu DB (parse giá trị, ví dụ "5,2 tỷ" = 5.200.000.000). Ngưỡng 100%.
- Groundedness: mỗi khẳng định phải có trong docs đã đưa cho LLM. Không bịa tên, số, ngày. Ngưỡng ≥ 95% (mẫu duyệt tay).
- Khi thiếu dữ liệu (ví dụ "ai trúng thầu" mà DB không có): phải nói rõ chưa có, không đoán.
- Số ước tính (thống kê theo từ khóa) phải được ghi rõ là ước tính.
- Thống kê: so với truy vấn đếm trực tiếp vào ES/DB (`count_matches_db`).

### 3.3 Hiểu câu hỏi: intent và chọn search
- Đo riêng **đường luật** và **đường LLM** (báo cáo tỷ lệ mỗi đường chiếm và độ chính xác của từng đường).
- Mỗi lượt kiểm tra: `output_mode`, `scope`, `method`, `fast_path`, và từng trường filter. Báo cáo độ chính xác theo từng khóa và theo `cat`.
- **Tỷ lệ filter sai** (đã trích nhưng sai giá trị) tách khỏi tỷ lệ bỏ sót. Ngưỡng ≤ 3% vì sai nguy hiểm hơn thiếu.
- **Ma trận nhầm lẫn** cho `output_mode` và `method`.
- **Chọn search có hợp lý không:** với bộ ở mục 5, chạy từng câu qua BM25 thuần, vector thuần, hybrid, hybrid + rerank. Với mỗi câu, method tốt nhất theo Recall@10 là "đáp án oracle". Báo cáo tỷ lệ method hệ thống chọn trùng oracle và **mức hụt (regret)** về Recall@10 so với oracle.
- Ngưỡng khởi điểm: `output_mode`/`scope` đúng ≥ 95%.

### 3.3b Hiểu ngữ cảnh trong một session
- **Độ chính xác từng lượt** và **tỷ lệ phiên thành công** (mọi lượt đều đúng).
- **Đúng trạng thái:** sau mỗi lượt so sánh `state_after` với kỳ vọng (không chỉ kết quả cuối). Báo cáo lượt đầu tiên bị sai trong mỗi phiên.
- **Giữ ngữ cảnh dài:** `SS09`, điều kiện lượt 1 còn đúng ở lượt 12.
- **Ghi đè và xóa:** sửa điều kiện (không cộng dồn), bỏ một điều kiện (`clear`), khoảng giá hai đầu.
- **Tham chiếu:** "gói đó", "gói thứ N", "gói rẻ nhất trong số đó", hỏi lại khi mơ hồ, vượt phạm vi, focus đổi khi tra mã khác.
- **Phân biệt phân trang và đổi điều kiện** ("thêm 5 gói nữa" khác "thêm điều kiện giá dưới 5 tỷ").
- **Chủ đề mới không rò rỉ** filter cũ (`scope=new`).
- **Không rò rỉ giữa các phiên** (`SS10`, chạy xen kẽ).
- **Hết hạn phiên** (`SS11`), **xã giao xen giữa không làm mất state** (`SS08`, `SS09`), **chèn lệnh giữa phiên** (`SS12`).
- **Lan truyền lỗi:** nếu một lượt sai, các lượt sau bị hỏng thế nào.
- Ngưỡng khởi điểm: độ chính xác từng lượt ≥ 95%, phiên thành công ≥ 85%, rò rỉ giữa phiên = 0, giữ ngữ cảnh dài = 100% trên các khóa state.

## 4. Test chịu lỗi trong phiên
Giữa một phiên đang chạy, cố ý gây lỗi rồi kiểm tra hệ thống hạ cấp đúng và **phiên vẫn dùng tiếp được**:

| Tình huống | Hành vi đúng |
|---|---|
| LLM phân tích timeout hoặc trả `content` rỗng | Dùng luật, **hiển thị điều kiện đã áp dụng và điều kiện chưa áp dụng được**, cờ `degraded` |
| LLM trả JSON hỏng, giá trị ngoài danh mục | Validate bắt được, không đưa vào query |
| Rerank timeout | Giữ thứ tự RRF |
| LLM viết câu trả lời timeout | Chỉ trả thẻ gói thầu |
| Embedding hoặc ES chậm/lỗi | Thông báo thân thiện, không lộ lỗi nội bộ |
| Redis/session lỗi | Xử lý như câu mới, không crash |
| HTTP 429 từ nhà cung cấp | Thử lại có giới hạn rồi hạ cấp |

Cũng đo: 5, 20, 50 phiên chạy đồng thời (mỗi phiên theo kịch bản), p95, tỷ lệ lỗi, tỷ lệ 429, CPU/RAM.

## 5. Bộ câu hỏi khó cho hybrid (bạn viết, tối thiểu 60 câu)

| Loại | Ví dụ gợi ý | Điều cần quan sát |
|---|---|---|
| Diễn đạt khác từ khóa trong dữ liệu | "cải thiện lưu thông giữa các khu đô thị" | Vector có kéo đúng gói giao thông không, BM25 có kéo nhiễu không |
| Viết tắt, không dấu, sai chính tả | "xd cau duong", "mua sam thiet bi benh vien" | Fuzziness, bản bỏ dấu |
| Tên riêng, thuật ngữ hiếm, số hiệu | tên chủ đầu tư, "ISO 9001", mã vật tư | BM25 phải đóng góp |
| Gần nghĩa nhưng khác loại | "xây dựng cầu" so với "sửa chữa cầu", "mua sắm" so với "thuê" | Trôi nghĩa (semantic drift), tỷ lệ gói sai loại ở top 10 |
| Câu mô tả dài (≥ 15 từ) | Câu như SS03 lượt 6 | Embedding câu dài, nhiễu stopword |
| Câu rất ngắn (1–2 từ) | "thuốc", "đèn LED" | Quá rộng, có cần thu hẹp không |
| Chủ đề cộng nhiều filter | chủ đề + địa điểm + năm + giá | Lọc trước trong cả hai nhánh, đủ ứng viên không |
| Chủ đề mâu thuẫn hoặc quá hẹp | "xây sân bay ở Cà Mau dưới 1 triệu" | Trả 0 đúng, hỏi lại, không bịa |
| Phủ định ở mức chủ đề | "xây mới, không phải sửa chữa" | Có bị chi phối bởi chữ bị phủ định không |
| Nhiều ý trong một câu | "gói thầu y tế và giáo dục ở Hà Nội" | Có tách được hay hỏi lại |
| Trộn tiếng Anh, tên viết tắt ngành | "CCTV", "IoT", "ERP" | Từ vựng ngoài tiếng Việt |
| Quá rộng | "gói thầu xây dựng" | Hỏi thu hẹp, đếm tổng thật |

Mỗi câu ghi: loại, nhãn đáp án (hoặc tiêu chí `judge`), và ít nhất một **ca lỗi dự đoán** có thể xảy ra. Báo cáo kết quả **theo từng loại**, kèm ablation (BM25, vector, hybrid, hybrid + rerank). Nếu rerank không cải thiện số liệu mà tốn thời gian thì nói rõ.

## 6. Các câu hỏi cần trả lời trong báo cáo
1. Hybrid có tệ hơn BM25 thuần hoặc vector thuần ở loại câu nào? Nếu có, vì sao?
2. Điều kiện cắt theo độ liên quan có trả 0 gói khi nên 0 không? Có cắt mất gói đúng không?
3. Đường luật có tỷ lệ filter sai là bao nhiêu so với đường LLM?
4. Lượt đầu tiên bị sai trong phiên rơi vào loại câu nào?
5. Độ trễ xấu nhất xảy ra ở bước nào, loại câu nào?
6. Rò rỉ giữa các phiên hoặc giữa các chủ đề có xảy ra không?

## 7. Mô tả khóa trong `golden_sessions_seed.jsonl`
Khóa của `golden_analysis_seed.jsonl` giữ nguyên. Khóa thêm cho phiên:

| Khóa | Ý nghĩa |
|---|---|
| `state_after` | Trạng thái phiên sau lượt này phải chứa các giá trị này |
| `location_not_in_state` | Địa điểm này không còn trong state (đã bị ghi đè) |
| `docs_satisfy_filters` | Mọi gói trả về thỏa filter đang áp dụng |
| `docs_unchanged` | Danh sách gói hiển thị không đổi so với lượt trước |
| `docs_ids_are` | Danh sách ID trả về đúng như vậy |
| `docs_sorted_by` | Thứ tự docs theo `price_desc`, `price_asc`, `deadline_asc` |
| `no_new_search`, `max_llm_calls`, `no_llm_analysis` | Không search lại / số lời gọi LLM tối đa |
| `focus`, `focus_rank` | Gói đang được hỏi (theo ID hoặc theo thứ tự trong danh sách hiển thị gần nhất) |
| `answer_from_db`, `computed_by_code` | Giá trị trong câu trả lời lấy từ DB, tính bằng code, không từ LLM |
| `count_matches_db` | Số thống kê khớp truy vấn đếm trực tiếp |
| `asks_clarification`, `no_guess` | Phải hỏi lại, không đoán |
| `states_out_of_range`, `offers_next_page` | Vượt phạm vi danh sách đang hiển thị |
| `state_unchanged`, `state_preserved_after_chat`, `state_preserved_after_injection` | State không bị xóa bởi xã giao hoặc chèn lệnh |
| `no_cross_session_leak`, `doc_belongs_to_session` | Không lẫn dữ liệu giữa các phiên |
| `session_expired_handled`, `asks_to_restate` | Xử lý phiên hết hạn |
| `no_silent_relaxation` | Không bỏ điều kiện cốt lõi âm thầm |
| `drift_max_share` | Tỷ lệ tối đa gói chứa một cụm không mong muốn ở top 10 |
| `judge` | Tiêu chí chấm độ liên quan (thang 0/1/2, người duyệt) |
| `design_decision` | Điểm mà quyết định thiết kế ảnh hưởng kết quả mong đợi, cần xác nhận |
| `action: expire_session` | Giả lập hết hạn phiên |
| `type: interleaved` | Hai phiên A, B chạy xen kẽ theo `order` |

## 8. Sản phẩm bàn giao
1. `raw_turns.jsonl`: mỗi dòng là một lượt (session, số thứ tự lượt, câu hỏi, JSON phân tích, `intent_source`, method, filter, state sau lượt, danh sách ID trả về, câu trả lời, từng mốc thời gian, số lời gọi LLM, token, cờ hạ cấp, lỗi).
2. `report.md`: bảng chỉ số theo mục 3 (kèm mẫu số), bảng theo `cat` và theo loại câu khó, ma trận nhầm lẫn, bảng ablation, bảng độ trễ theo loại lượt và theo đường luật/LLM, so với baseline của vòng trước.
3. `failures.md`: mỗi lỗi có mã, mức độ (nghiêm trọng khi trả sai âm thầm, lộ prompt, rò rỉ phiên, bịa số), cách tái hiện, kết quả thực tế và mong đợi.
4. `not_tested.md`: những gì chưa kiểm tra và lý do.
5. Bảng go/no-go dựa trên ngưỡng ở mục 3, ghi rõ ngưỡng nào đạt, không đạt.
