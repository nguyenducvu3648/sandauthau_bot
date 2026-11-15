"""Session state cho V4: filters, topic, danh sách kết quả đã xếp hạng, phân trang."""
from typing import Any, Dict, List, Optional


class SessionStore:
    """
    Lưu trạng thái hội thoại theo session_id.

    Mục tiêu:
    - Câu nối tiếp ("thêm 5 gói nữa") phân trang trên danh sách đã xếp hạng, không re-query.
    - Biết được lần trước user hỏi gì, lọc gì để tái sử dụng.
    - Giới hạn số lần hỏi lại (clarification) để không hỏi liên tiếp.
    """

    MAX_HISTORY_TURNS = 10  # 10 lượt user+assistant gần nhất, đủ ngữ cảnh mà prompt không phình

    _sessions: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def get(cls, session_id: Optional[str]) -> Dict[str, Any]:
        if not session_id:
            return cls._empty()
        if session_id not in cls._sessions:
            cls._sessions[session_id] = cls._empty()
        return cls._sessions[session_id]

    @classmethod
    def reset(cls, session_id: Optional[str]) -> None:
        if session_id and session_id in cls._sessions:
            cls._sessions[session_id] = cls._empty()

    @classmethod
    def clear(cls, session_id: str) -> None:
        cls._sessions.pop(session_id, None)

    @classmethod
    def _empty(cls) -> Dict[str, Any]:
        # SearchServiceV4 ghi thẳng vào dict này (STEP 2b/7/8), không qua setter.
        return {
            "filters": {},      # filter đã áp dụng lần trước
            "topic": "",        # chủ đề (từ khóa) lần trước
            "ranked_ids": [],   # _id theo thứ tự đã rerank -> "gói thứ N"
            "focus_id": None,   # gói đang bàn tới -> "gói đó"
            "offset": 0,        # vị trí phân trang trong ranked_ids
            "total_matched": 0,
            "last_answer_facts": {},
            "last_reference_facts": {},
            "history": [],      # [{"role": "user"|"assistant", "content": str}]
        }

    @classmethod
    def add_turn(cls, session_id: Optional[str], role: str, content: str) -> None:
        """Ghi 1 lượt hội thoại, giữ MAX_HISTORY_TURNS lượt gần nhất."""
        if not session_id or not content:
            return
        st = cls.get(session_id)
        history = st.setdefault("history", [])
        history.append({"role": role, "content": content})
        if len(history) > cls.MAX_HISTORY_TURNS:
            del history[: len(history) - cls.MAX_HISTORY_TURNS]

    @classmethod
    def get_history(cls, session_id: Optional[str]) -> List[Dict[str, str]]:
        """Lịch sử hội thoại để chèn vào prompt LLM."""
        if not session_id:
            return []
        return list(cls.get(session_id).get("history") or [])


def _demo():
    SessionStore.clear("t")
    st = SessionStore.get("t")
    st.update({"ranked_ids": ["a", "b"], "focus_id": "a"})
    for i in range(12):
        SessionStore.add_turn("t", "user", f"q{i}")
    assert len(SessionStore.get_history("t")) == 10, "sliding window phải cắt còn 10"
    assert SessionStore.get_history("t")[0]["content"] == "q2", "phải cắt từ đầu"
    assert SessionStore.get("t")["focus_id"] == "a", "add_turn không được xoá state khác"
    SessionStore.clear("t")
    assert SessionStore.get("t")["ranked_ids"] == [], "clear phải về rỗng"
    print("OK - session_store")


if __name__ == "__main__":
    _demo()
