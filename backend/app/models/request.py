"""Search request models."""
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field


class BM25SearchRequest(BaseModel):
    """BM25 text search request.

    Tìm kiếm theo từ khóa thuần (không vector). Nhanh và chính xác khi query
    chứa đúng thuật nghi trong dữ liệu (mã, tên riêng, ISO...).
    """
    query: str = Field(
        ...,
        description="Search query text",
        examples=["thiết bị y tế bệnh viện Hà Nội"],
    )
    top_k: int = Field(
        10, ge=1, le=100,
        description="Number of results to return",
        examples=[10],
    )


class VectorSearchRequest(BaseModel):
    """Vector similarity search request.

    Tìm kiếm theo ngữ nghĩa (embedding). Xử lý được diễn đạt khác từ khóa
    trong dữ liệu, nhưng có thể trôi nghĩa với câu quá rộng.
    """
    query: str = Field(
        ...,
        description="Search query text",
        examples=["cải thiện lưu thông giữa các khu đô thị"],
    )
    top_k: int = Field(
        10, ge=1, le=100,
        description="Number of results to return",
        examples=[10],
    )
    min_score: float = Field(
        0.5, ge=0, le=1,
        description="Minimum cosine similarity score (0-1)",
        examples=[0.5],
    )


class HybridSearchRequest(BaseModel):
    """Hybrid search (BM25 + Vector) request.

    Gộp điểm mạnh BM25 (khớp từ khóa) và vector (khớp nghĩa) bằng RRF.
    """
    query: str = Field(
        ...,
        description="Search query text",
        examples=["gói thầu mua sắm máy tính cho trường học"],
    )
    top_k: int = Field(
        10, ge=1, le=100,
        description="Number of results to return",
        examples=[10],
    )
    min_score: float = Field(
        0.5, ge=0, le=1,
        description="Minimum similarity score (0-1)",
        examples=[0.5],
    )
    text_weight: float = Field(
        0.3, ge=0, le=1,
        description="BM25 weight in RRF fusion (0-1). 0 = pure vector, 1 = pure BM25",
        examples=[0.3],
    )


class FilterSearchRequest(BaseModel):
    """Metadata filter + vector search request."""
    query: str = Field(
        ...,
        description="Search query text",
        examples=["trường học"],
    )
    filters: Dict[str, Any] = Field(
        ...,
        description="Metadata filters (location, year, price_min, price_max, status, category)",
        examples=[{"location": {"include": ["101"]}, "year": 2024}],
    )
    top_k: int = Field(
        10, ge=1, le=100,
        description="Number of results to return",
        examples=[10],
    )
    min_score: float = Field(
        0.5, ge=0, le=1,
        description="Minimum similarity score (0-1)",
        examples=[0.5],
    )


class AutoSearchRequest(BaseModel):
    """Auto-routing intelligent search request.

    Dùng cho các endpoint `/search/auto`, `/search/v4` và `/search/v4/answer`.
    `session_id` giữ ngữ cảnh giữa các lượt (phân trang, "gói thứ N",
    ghi đè/xóa điều kiện). Bỏ trống thì mỗi lượt độc lập, không nhớ gì.
    """
    query: str = Field(
        ...,
        description="Search query text",
        examples=["gói thầu xây dựng ở Hà Nội năm 2024 dưới 5 tỷ"],
    )
    top_k: int = Field(
        10, ge=1, le=100,
        description="Number of results to return",
        examples=[10],
    )
    session_id: Optional[str] = Field(
        None,
        description="Session ID cho context tracking. Dùng lại giữa các lượt "
                   "để hệ thống nhớ điều kiện lọc và danh sách kết quả trước.",
        examples=["s01_pagination"],
    )
