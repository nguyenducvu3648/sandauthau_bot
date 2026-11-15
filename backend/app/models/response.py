"""Search response models."""
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class LocationInfo(BaseModel):
    """Location info with optional fields."""
    provCode: Optional[str] = Field(None, description="Mã tỉnh/thành phố")
    provName: Optional[str] = Field(None, description="Tên tỉnh/thành phố")
    districtCode: Optional[str] = Field(None, description="Mã quận/huyện")
    districtName: Optional[str] = Field(None, description="Tên quận/huyện")
    wardCode: Optional[str] = Field(None, description="Mã phường/xã")
    wardName: Optional[str] = Field(None, description="Tên phường/xã")
    location_id: Optional[str] = Field(None, alias="_id", description="Mã địa điểm trong hệ thống địa chính")


class SearchResult(BaseModel):
    """Single search result."""
    score: float = Field(..., description="Điểm xếp hạng (cao hơn = liên quan hơn)")
    mongo_id: str = Field(..., description="ID gói thầu trong MongoDB")
    bid_no: Optional[str] = Field(None, description="Số hiệu gói thầu")
    bid_name: str = Field(..., description="Tên gói thầu")
    procuring_entity: str = Field(..., description="Bên mời thầu / chủ đầu tư")
    bid_price: Optional[float] = Field(None, description="Giá gói thầu (VNĐ)")
    bid_price_unit: Optional[str] = Field(None, description="Đơn vị tiền của giá")
    bid_open_date: Optional[str] = Field(None, description="Ngày mở thầu")
    bid_close_date: Optional[str] = Field(None, description="Ngày đóng thầu")
    locations: Optional[List[LocationInfo]] = Field(None, description="Địa điểm thực hiện gói thầu")


class SearchResponse(BaseModel):
    """Search API response."""
    query: str = Field(..., description="Câu hỏi đã gửi lên")
    total: int = Field(..., description="Tổng số gói thầu khớp điều kiện")
    results: List[SearchResult] = Field(..., description="Danh sách gói thầu (tối đa top_k)")
    took_ms: float = Field(..., description="Thời gian xử lý (ms)")
    intent: Optional[str] = Field(
        None,
        description="Nguồn phân tích intent: `rule` (luật), `llm`, `degraded` (LLM lỗi, luật đỡ)",
    )
    methods_used: Optional[List[str]] = Field(
        None,
        description="Các phương pháp tìm kiếm đã dùng: `hybrid`, `filter_only`, `filter_sorted`, `by_code`",
    )
    filters_applied: Optional[Dict[str, Any]] = Field(
        None,
        description="Các điều kiện lọc đã áp dụng (location, year, price_min, price_max, status, category)",
    )
    scope: Optional[str] = Field(
        None,
        description="Phạm vi câu hỏi: `new` (độc lập) hoặc `continuation` (nối tiếp lượt trước)",
    )
    no_new_search: Optional[bool] = Field(
        None,
        description="True nếu lượt này tái dùng kết quả lượt trước, không query lại (phân trang / câu tham chiếu)",
    )
    focus_rank: Optional[int] = Field(
        None,
        description="Thứ tự gói thầu đang được hỏi (1-based) khi câu tham chiếu như \"gói thứ 3\"",
    )
    fast_path: Optional[str] = Field(
        None,
        description="Đường tắt đã dùng nếu có: `bid_code`, `casual`, `pagination`, `reference`",
    )
    session_state: Optional[Dict[str, Any]] = Field(
        None,
        description="State phiên sau lượt (filters, topic, offset, tổng khớp, focus)",
    )
    clarification: Optional[str] = Field(
        None,
        description="Câu hỏi làm rõ khi query không rõ ràng hoặc có xung đột (conflict)",
    )
    timings: Optional[Dict[str, Any]] = Field(
        None,
        description="Timing breakdown (search, rerank, branch_info)",
    )
    numeric: Optional[Dict[str, Any]] = Field(
        None,
        description="Numeric grounding contract: precision, relation, scope and unapplied conditions",
    )
