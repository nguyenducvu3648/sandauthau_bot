"""Cache kết quả phân tích intent theo query + ngày."""
import hashlib
import time
from typing import Optional, Dict, Any


class AnalysisCache:
    """In-memory cache cho intent analysis. TTL = 1 ngày."""

    _cache: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def _key(cls, query: str, today: str) -> str:
        """Hash query + ngày thành key."""
        raw = f"{query.strip().lower()}|{today}"
        return hashlib.md5(raw.encode()).hexdigest()

    @classmethod
    def get(cls, query: str, today: str) -> Optional[Dict[str, Any]]:
        """Lấy kết quả cache nếu còn hạn."""
        key = cls._key(query, today)
        entry = cls._cache.get(key)
        if not entry:
            return None
        # TTL = 86400s (1 ngày)
        if time.time() - entry["ts"] > 86400:
            del cls._cache[key]
            return None
        return entry["data"]

    @classmethod
    def set(cls, query: str, today: str, data: Dict[str, Any]) -> None:
        """Lưu kết quả phân tích."""
        key = cls._key(query, today)
        cls._cache[key] = {"data": data, "ts": time.time()}

    @classmethod
    def clear(cls) -> None:
        """Xoá toàn bộ cache."""
        cls._cache.clear()
