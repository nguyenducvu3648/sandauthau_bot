# Phase 4: End-to-End Product Flow & Answer Grounding

## 1. Mục tiêu

Phase 4 xác minh toàn bộ luồng sản phẩm từ request của người dùng đến câu trả lời hiển thị:

```text
Browser / API client
  -> POST /search/v4/answer
  -> SearchServiceV4.search()
  -> intent + session + retrieval + fallback
  -> RAGService / template answer
  -> SSE metadata/chunk/citations/done
  -> frontend render và lưu session
```

Phase 3 chỉ tập trung vào intent và retrieval (`POST /search/v4`). Phase 4 không dùng lại điểm của 60 hard queries làm tiêu chí duy nhất; nó kiểm tra tính đúng đắn của cả pipeline và hợp đồng giữa các tầng.

## 2. Phạm vi

### 2.1 API và routing

- `POST /search/v4` trả đúng schema, filter, total, results và metadata.
- `POST /search/v4/answer` mở được SSE và kết thúc đúng giao thức.
- Các endpoint cũ (`/search/auto`, `/search/answer`) không bị hồi quy ngoài phạm vi tương thích đã cam kết.
- Request lỗi, thiếu query, query quá dài, ký tự Unicode và session ID lạ không làm server crash.

### 2.2 Search-to-answer

- Intent/filter được chuyển đúng sang retrieval.
- Kết quả đưa vào RAG đúng với kết quả search, không tự tìm lại một tập tài liệu khác.
- Giá, ngày, mã gói, địa điểm và tổng số lấy từ dữ liệu/DB, không do LLM tự suy diễn.
- Câu trả lời phải phân biệt rõ:
  - số chính xác từ DB;
  - số ước tính/aggregation;
  - không có dữ liệu;
  - đã nới filter hoặc đang trả lời degraded.
- Khi không có kết quả, câu trả lời phải nói rõ và không bịa gói thầu.

### 2.3 SSE contract

Mỗi request thành công phải có:

1. Một event `metadata` trước nội dung trả lời.
2. Zero hoặc nhiều event `chunk`.
3. Một event `citations` nếu câu trả lời có dẫn nguồn.
4. Một event `done` cuối stream.

Khi lỗi giữa stream:

- Có event `error` thân thiện nếu còn gửi được.
- Stream không phát `done` giả nếu câu trả lời chưa hoàn tất.
- Không gửi API key, system prompt, exception stack hoặc thông tin nội bộ.

### 2.4 Hội thoại nhiều lượt trong sản phẩm

Kiểm tra xuyên suốt SearchService, RAGService, SSE và frontend:

- Phân trang `thêm`, `trang tiếp theo` không search lại.
- Tham chiếu `gói đó`, `gói thứ 2`, `giá gói này`, `khi nào đóng thầu` trỏ đúng tài liệu.
- Follow-up bổ sung, thay thế và xóa filter đúng.
- Đổi chủ đề tạo search mới, không giữ nhầm state cũ.
- Hai session song song không rò rỉ `ranked_ids`, history, focus hoặc filters.
- Restart process/session hết hạn không làm crash; hệ thống xử lý như câu mới hoặc yêu cầu làm rõ.

### 2.5 Frontend integration

- Metadata hiển thị đúng total, method, intent, filters và latency.
- Docs trong panel trái khớp docs trong event `metadata`.
- Chunk được nối đúng thứ tự, không mất Unicode hoặc ký tự cuối stream.
- Citations hiển thị đúng và không trùng lặp.
- Nút gửi bị khóa trong lúc đang stream và được mở lại khi `done` hoặc `error`.
- Lỗi HTTP, SSE bị ngắt và backend unavailable hiển thị thông báo có thể hiểu được.

## 3. Bộ test đề xuất

Tạo `backend/test_phase4_e2e.py` và các dataset JSONL tương ứng.

| Nhóm | Số ca | Nội dung |
|---|---:|---|
| Search-to-answer cơ bản | 15 | Chủ đề, filter, không dấu, typo, kết quả rỗng |
| Grounding số liệu | 15 | Giá, ngày đóng/mở, mã gói, location, total |
| Aggregate/compare | 10 | Đếm, phân bố, so sánh tỉnh/năm, chính xác vs ước tính |
| Reference/pagination | 12 | `gói đó`, `gói thứ N`, `thêm`, thuộc tính tài liệu |
| Filter continuation | 10 | Bổ sung, thay thế, xóa điều kiện, đổi topic |
| SSE protocol | 10 | Event order, Unicode, chunk split, error giữa stream, disconnect |
| Session isolation | 8 | Hai session đồng thời, restart, expiry, focus |
| Frontend smoke | 8 | Render metadata/docs/chunk/citations/error |
| Security/out-of-scope | 8 | Prompt injection, ES syntax, yêu cầu ngoài phạm vi |
| **Tổng** | **96** | Có thể mở rộng lên 120 ca sau pilot |

Mỗi ca cần lưu:

- query và session sequence;
- expected intent/filter/method;
- expected document IDs hoặc field assertions;
- expected numeric facts;
- expected SSE event sequence;
- expected citation IDs;
- expected degraded/clarification behavior.

## 4. Tiêu chí pass

### 4.1 Tính đúng dữ liệu

- `100%` tài liệu trả về tuân thủ filter cứng: location, year, category, price, status.
- `100%` mã gói, giá, ngày và location trong answer khớp document nguồn.
- `0` trường hợp bịa số, bịa mã hoặc bịa citation trong bộ test.
- Aggregate chính xác phải khớp truy vấn đếm trực tiếp `100%`.
- Aggregate ước tính phải được gắn nhãn rõ ràng `100%`.

### 4.2 Tính đúng hội thoại

- Reference/pagination đúng ít nhất `95%`.
- Filter merge/overwrite/clear đúng ít nhất `95%`.
- Cross-session leak: `0`.
- Session mất hoặc hết hạn: không crash, `100%` xử lý theo fallback đã định nghĩa.

### 4.3 Tính đúng SSE/UI

- Event order đúng `100%` ở các ca thành công.
- Không mất chunk hoặc sai thứ tự `100%` trong test deterministic.
- Citation trong answer phải tồn tại trong metadata docs `100%`.
- HTTP/SSE error có thông báo thân thiện `100%`.
- Frontend smoke pass `100%` trên các luồng chính: search, answer, follow-up, error.

### 4.4 Hiệu năng mục tiêu

Phase 4 đo baseline cho luồng hoàn chỉnh, chưa phải load test cuối cùng:

- Search-only p95 <= 6 giây.
- SSE time-to-first-metadata p95 <= 6 giây.
- Answer stream hoàn tất p95 <= 10 giây ở tải đơn người dùng.
- Reference/template answer p95 <= 0,5 giây.

Ngưỡng tải đồng thời, fault injection chuyên sâu và soak test chuyển sang Phase 5.

## 5. Cách chạy và báo cáo

### 5.1 Test API/SSE

- Khởi động backend với cùng config Phase 3.
- Chạy test deterministic với `fixed_today`.
- Ghi raw SSE events, response metadata, answer cuối, citations và timings.
- Không chấm answer chỉ bằng string exact; dùng assertions cho facts, citations, filters và trạng thái degraded.

### 5.2 Test frontend

- Chạy backend và static frontend.
- Smoke test bằng Playwright hoặc browser automation.
- Lưu screenshot/video khi fail.
- Kiểm tra cả stream bình thường, stream lỗi và reload trang.

### 5.3 Báo cáo

Tạo:

- `backend/phase4_e2e_report.json`
- `backend/phase4_e2e_report.md`
- `backend/phase4_sse_failures.jsonl`
- `backend/phase4_answer_audit.jsonl`

Báo cáo phải tách rõ:

- lỗi parser/planner/retrieval;
- lỗi RAG grounding;
- lỗi SSE/API contract;
- lỗi session;
- lỗi frontend;
- lỗi dữ liệu/golden.

## 6. Thứ tự triển khai

1. Chốt schema event SSE và schema facts/citations.
2. Viết test search-to-answer và grounding số liệu.
3. Viết test reference/pagination/filter continuation.
4. Viết test SSE disconnect/error và session isolation.
5. Chạy frontend smoke test.
6. Sửa lỗi theo tầng, không sửa scorer để che lỗi sản phẩm.
7. Chạy lại Phase 1, Phase 2 và Phase 3 để kiểm tra hồi quy.
8. Chốt baseline latency rồi mới sang Phase 5.

## 7. Ranh giới với các phase khác

- **Phase 1:** intent/analysis và schema đầu vào.
- **Phase 2:** session/context nhiều lượt ở tầng service.
- **Phase 3:** retrieval quality, hard queries, hybrid/rerank.
- **Phase 4:** toàn bộ luồng search → answer → SSE → frontend và grounding.
- **Phase 5:** production readiness: fault injection đầy đủ, concurrent load, soak test, monitoring, cost, security hardening và go/no-go.

Phase 4 chỉ được coi là đạt khi kết quả không chỉ “tìm đúng tài liệu”, mà còn chứng minh user nhận được câu trả lời đúng, có nguồn, đúng session và đúng giao thức hiển thị.
