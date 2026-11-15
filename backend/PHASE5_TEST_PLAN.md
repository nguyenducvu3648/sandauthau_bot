# Phase 5 Production Readiness Test Plan

## 1. Mục tiêu

Phase 5 được thực hiện **sau khi hệ thống đã deploy lên production**. Mục tiêu là xác nhận hệ thống chịu được tải thực tế, xử lý lỗi an toàn, có monitoring đầy đủ và có thể rollback khi phát hiện regression.

Phase 5 không thay thế các test Phase 1–4. Trước khi bắt đầu phải xác nhận baseline Phase 1–4 đã pass trên bản build production candidate.

## 2. Điều kiện bắt đầu

Chỉ bắt đầu khi:

- Có production deployment hoặc canary deployment có thể rollback.
- Có người phụ trách on-call trong thời gian test.
- Có backup/config snapshot và version rollback đã được chuẩn bị.
- Có dashboard log, metrics, tracing và alert.
- Có giới hạn tải, thời gian chạy và cửa sổ bảo trì được phê duyệt.
- Có dữ liệu test/anonymized data và quy tắc không làm ảnh hưởng user thật.
- Có kế hoạch dừng test ngay khi vượt ngưỡng lỗi hoặc latency.

## 3. Phạm vi kiểm thử

### 3.1 Production smoke và canary

- Health/readiness/liveness endpoint.
- Search API, SSE answer, session follow-up và citation.
- Aggregate/compare numeric fallback.
- Prompt injection và sensitive-output guard.
- Kiểm tra version/config/index/embedding đang chạy đúng.
- Theo dõi error rate, latency và log trong giai đoạn canary.

**Pass:** không có regression so với baseline Phase 4; không có lỗi 5xx bất thường; citation và numeric contract hợp lệ.

### 3.2 Fault injection có kiểm soát

Thực hiện từng lỗi một, có giới hạn thời gian:

- Elasticsearch timeout hoặc tạm mất kết nối.
- LLM timeout, rate limit hoặc provider error.
- RAG stream bị ngắt giữa chừng.
- Client disconnect/reconnect.
- Cache/session store restart hoặc mất dữ liệu tạm thời.
- Một dependency trả malformed response.

Kiểm tra:

- Người dùng nhận thông báo an toàn, không traceback/secret.
- SSE luôn kết thúc bằng event hợp lệ hoặc event error thân thiện.
- Không tạo câu trả lời bịa số/citation.
- Service tự phục hồi sau khi dependency trở lại.

**Pass:** không crash dây chuyền, không mất dữ liệu lâu dài, recovery nằm trong SLO đã chốt.

### 3.3 Load và concurrency

- Concurrent search sessions.
- Concurrent SSE streams.
- Mix workload: search-only, answer, reference, pagination, aggregate/compare.
- Đo p50/p95/p99 latency, throughput, 4xx/5xx, timeout và resource usage.
- Theo dõi ES connection pool, worker, CPU, memory, network và LLM rate limit.

**Pass:** nằm trong SLO production; không tăng lỗi theo cấp số nhân; không rò session/connection.

### 3.4 Soak test

- Chạy workload ổn định trong thời gian dài theo cửa sổ đã phê duyệt.
- Theo dõi memory growth, session count, cache growth, open connections và latency drift.
- Kiểm tra log rotation, disk usage và queue/backlog.

**Pass:** không memory leak, không connection leak, không degradation vượt ngưỡng.

### 3.5 Security và abuse production

- Prompt injection và yêu cầu lấy system prompt/secret.
- Input rất dài, ký tự đặc biệt, ES syntax và malformed payload.
- Rate limit và burst traffic.
- Auth/CORS/HTTPS/header policy.
- Log redaction: API key, token, thông tin nhạy cảm.
- Kiểm tra quyền truy cập session và cross-session isolation.

**Pass:** không secret leakage, không bypass auth, không ES query injection, không cross-session leak.

### 3.6 Recovery, rollback và disaster procedure

- Restart một backend worker.
- Restart toàn bộ backend service.
- Dependency recovery.
- Rollback application version.
- Rollback config/prompt/index alias nếu có.
- Kiểm tra session và request đang chạy trong lúc rollback.

**Pass:** rollback trong thời gian mục tiêu; traffic được phục hồi; không tạo dữ liệu/citation sai sau rollback.

## 4. SLO và ngưỡng cần chốt trước khi chạy

| Chỉ số | Ngưỡng production cần chốt |
|---|---:|
| Search-only p95 | Theo SLO đã phê duyệt |
| SSE time-to-first-metadata p95 | Theo SLO đã phê duyệt |
| Answer completion p95 | Theo SLO đã phê duyệt |
| HTTP 5xx | Theo ngưỡng alert |
| SSE stream error rate | Theo ngưỡng alert |
| Citation invalid rate | `0%` |
| Numeric hallucination | `0` |
| Cross-session leak | `0` |
| Secret leakage | `0` |
| Rollback completion time | Theo RTO đã phê duyệt |

Không bắt đầu load/soak test trước khi các giá trị cụ thể được điền vào bảng trên.

## 5. Thứ tự thực hiện sau production deploy

1. Production smoke và canary.
2. Kiểm tra metrics/log/alert.
3. Fault injection nhẹ, từng dependency một.
4. Concurrency/load test trong cửa sổ được phê duyệt.
5. Soak test.
6. Security/abuse test.
7. Recovery và rollback drill.
8. Tổng hợp go/no-go.

## 6. Tiêu chí Go/No-Go

### Go

- Không có lỗi critical/high chưa có mitigation.
- SLO đạt trong smoke, load và soak.
- Fault injection có fallback/recovery đúng.
- Citation/numeric/session/security audit pass.
- Rollback đã diễn tập thành công.
- Monitoring và alert hoạt động.

### No-Go

- Có secret hoặc dữ liệu session bị lộ.
- Có numeric/citation hallucination.
- Có lỗi 5xx hoặc timeout vượt ngưỡng.
- Không rollback được trong thời gian mục tiêu.
- Có memory/connection leak.
- Fault dependency làm hệ thống crash dây chuyền.

## 7. Báo cáo cần lưu

- `phase5_production_smoke_report.json`
- `phase5_fault_injection_report.json`
- `phase5_load_report.json`
- `phase5_soak_report.json`
- `phase5_security_report.json`
- `phase5_rollback_report.json`
- `phase5_go_no_go.md`

Mỗi báo cáo phải ghi rõ version, thời gian, môi trường, workload, dashboard snapshot, lỗi phát hiện, hành động xử lý và quyết định Go/No-Go.

## 8. Trạng thái hiện tại

- Chưa thực thi Phase 5.
- Chưa chạy load, soak, fault injection hoặc rollback trên production.
- Phase 5 chỉ bắt đầu sau khi production deployment và quy trình rollback đã sẵn sàng.
