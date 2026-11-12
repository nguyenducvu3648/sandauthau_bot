"""FastAPI main application."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from .config import settings
from .routers import search
from .services.es_client import ESClient
from .services.deepseek_client import DeepSeekClient

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    # Startup
    yield
    # Shutdown
    ESClient.close()
    await DeepSeekClient.close()

app = FastAPI(
    title="DauThau Search API",
    version="4.0.0",
    description="""
## Tìm kiếm thông minh gói thầu Việt Nam

API tìm kiếm gói thầu với 8 phương pháp:
- **BM25**: Khớp từ khóa thuần (nhanh, chính xác với thuật ngữ chuyên môn)
- **Vector**: Tìm kiếm ngữ nghĩa (xử lý diễn đạt khác nhau)
- **Hybrid (RRF)**: Gộp BM25 + Vector
- **Auto/V4**: Phân tích intent tự động (LLM + luật) + session tracking

### Workflow V4 (8 bước)
1. **Fast path**: Mã gói thầu, casual chat → không query ES
2. **Pagination**: "5 gói tiếp theo" → tái dùng ranked_ids
3. **Intent analysis**: LLM (DeepSeek) + rule fallback
4. **Session merge**: Gộp filters từ session + lượt hiện tại
5. **Hybrid search**: BM25 + Vector → RRF fusion
6. **Conditional rerank**: Recency + value boost
7. **Auto-relax**: Bỏ từng điều kiện khi 0 kết quả
8. **Session update**: Lưu state cho lượt sau

### Session tracking
Gửi cùng `session_id` qua các lượt để:
- Phân trang: "thêm 10 gói nữa"
- Tham chiếu: "gói thứ 3 giá bao nhiêu", "gói đó đóng thầu khi nào"
- Ghi đè/xóa điều kiện: "đổi thành Hải Phòng", "bỏ điều kiện năm"
- Nối tiếp chủ đề: "ở Hà Nội" (sau "gói thầu xây dựng")

Bỏ trống `session_id` → mỗi lượt độc lập.

### Filter structure
```json
{
  "location": {"include": ["101"], "exclude": []},
  "year": 2024,
  "price_min": 5000000000,
  "price_max": 10000000000,
  "status": "open",
  "category": "HH",
  "category_exclude": ["XL"]
}
```

**Location codes**: mã tỉnh 2-3 chữ số (101=Hà Nội, 103=Hải Phòng, 148=Đà Nẵng...)
**Category codes**: HH (hàng hóa), XL (xây lắp), TV (tư vấn), PTV (phi tư vấn)
**Status**: "open" (đang mở), "closed" (đã đóng)

### Debug endpoints
- `GET /session/{session_id}`: Xem state phiên (filters, topic, offset, focus)
- `POST /cache/clear/{session_id}`: Xóa session
""",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "search",
            "description": "Tìm kiếm gói thầu với nhiều phương pháp (BM25, Vector, Hybrid, V4 intelligent)",
        },
        {
            "name": "health",
            "description": "Health check và system status",
        },
    ],
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Routes
app.include_router(search.router)

@app.get("/")
async def root():
    """Health check."""
    return {"status": "ok", "service": settings.APP_NAME, "version": settings.VERSION}

@app.get("/health")
async def health():
    """Health check with ES connection."""
    es = ESClient.get_client()
    es_health = es.ping()
    return {"status": "ok", "elasticsearch": es_health}  # v4.0.5



