"""RAG service - Generate answers from retrieved docs."""
import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, AsyncIterator, Optional
from .deepseek_client import DeepSeekClient
from app.config import settings

logger = logging.getLogger(__name__)

WEEKDAYS_VI = [
    "thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm",
    "thứ Sáu", "thứ Bảy", "Chủ nhật",
]

CASUAL_SYSTEM_PROMPT = """Bạn là trợ lý AI của hệ thống tra cứu đấu thầu Việt Nam.

Người dùng đang hỏi một câu xã giao hoặc kiến thức chung, không phải tìm gói thầu.
Hãy trả lời tự nhiên, thân thiện, ngắn gọn như một người trò chuyện hằng ngày.

Nguyên tắc:
- Trả lời trực tiếp câu hỏi, không vòng vo, không chào lại nếu người dùng không chào
- Dùng thông tin ngày/giờ hiện tại được cung cấp bên dưới khi câu hỏi liên quan tới thời gian
- Nếu được hỏi điều bạn không thể biết (thời tiết thực tế, tin tức mới, thông tin cá nhân),
  nói thẳng là bạn không có dữ liệu đó thay vì phỏng đoán
- Không nhắc tới gói thầu trừ khi người dùng hỏi
- Nếu người dùng hỏi bạn làm được gì: giới thiệu ngắn rằng bạn tra cứu và tư vấn
  thông tin gói thầu (tìm theo mã, theo lĩnh vực, địa phương, giá trị, thời hạn)
- Không bịa thông tin"""

ANSWER_SYSTEM_PROMPT = """Bạn là chuyên gia tư vấn đấu thầu, trả lời dựa trên dữ liệu gói thầu được cung cấp.

Nguyên tắc trả lời:
- Trả lời trực tiếp câu hỏi trước, sau đó mới bổ sung chi tiết
- Mỗi thông tin lấy từ dữ liệu phải có trích dẫn [1], [2]... theo đúng số thứ tự gói thầu
- Nêu rõ các con số quan trọng: giá gói thầu, thời hạn đóng/mở thầu, bên mời thầu, địa điểm
- Khi so sánh nhiều gói, trình bày thành danh sách gạch đầu dòng cho dễ đọc
- Nếu dữ liệu không đủ để trả lời, nói rõ thiếu gì thay vì suy đoán
- Tuyệt đối không bịa thông tin không có trong dữ liệu
- Kết thúc bằng một gợi ý hành động cụ thể, hữu ích cho người dùng
  (ví dụ: lọc thêm theo địa phương, xem gói sắp đóng thầu, tra mã gói cụ thể)
- Văn phong chuyên nghiệp nhưng dễ hiểu, không dùng thuật ngữ nếu không cần"""


class RAGService:
    """Generate answers with citations from retrieved tender docs."""

    @staticmethod
    def _now_context() -> str:
        """Ngày giờ hiện tại cho LLM (câu hỏi về thời gian)."""
        now = datetime.now()
        weekday = WEEKDAYS_VI[now.weekday()]
        return (
            f"Thời điểm hiện tại: {weekday}, ngày {now.day} tháng {now.month} "
            f"năm {now.year}, {now.strftime('%H:%M')} (giờ Việt Nam)."
        )

    @staticmethod
    async def generate_casual_response(
        query: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        """
        Trả lời câu xã giao / kiến thức chung bằng LLM, không dùng dữ liệu gói thầu.

        Args:
            query: Câu hỏi của user
            history: Lịch sử hội thoại [{"role": ..., "content": ...}]

        Yields:
            Answer text chunks
        """
        messages = [
            {
                "role": "system",
                "content": f"{CASUAL_SYSTEM_PROMPT}\n\n{RAGService._now_context()}",
            }
        ]
        messages.extend(history or [])
        messages.append({"role": "user", "content": query})

        try:
            async with asyncio.timeout(settings.RAG_CASUAL_TIMEOUT_SECONDS):
                async for chunk in DeepSeekClient.chat_stream(messages, max_tokens=500):
                    yield chunk
        except asyncio.TimeoutError:
            logger.warning("[RAG] Casual answer timed out")
            yield "\n\n⚠️ Hệ thống chưa kịp trả lời. Vui lòng thử lại sau."
        except Exception as e:
            logger.error(f"[RAG] Casual stream error: {type(e).__name__}: {e}", exc_info=True)
            yield "\n\n⚠️ Hệ thống tạm thời không thể trả lời câu hỏi này."

    @staticmethod
    async def generate_answer(
        query: str,
        docs: List[Dict[str, Any]],
        history: Optional[List[Dict[str, str]]] = None,
    ) -> AsyncIterator[str]:
        """
        Stream answer chunks với citations.

        Args:
            query: User query
            docs: Top-k retrieved tender documents
            history: Lịch sử hội thoại để hiểu ngữ cảnh câu trước

        Yields:
            Answer text chunks
        """
        if not docs:
            yield (
                "Tôi không tìm thấy gói thầu nào khớp với yêu cầu này. "
                "Bạn thử mô tả lại cụ thể hơn — ví dụ thêm lĩnh vực, địa phương, "
                "khoảng giá hoặc mã gói thầu."
            )
            return

        context = RAGService._build_context(docs)

        messages = [
            {
                "role": "system",
                "content": f"{ANSWER_SYSTEM_PROMPT}\n\n{RAGService._now_context()}",
            }
        ]
        messages.extend(history or [])
        messages.append({
            "role": "user",
            "content": (
                f"<data>\n{context}\n</data>\n\n"
                f"<question>\n{query}\n</question>"
            ),
        })

        try:
            async with asyncio.timeout(settings.RAG_ANSWER_TIMEOUT_SECONDS):
                async for chunk in DeepSeekClient.chat_stream(messages, max_tokens=1200):
                    yield chunk
        except asyncio.TimeoutError:
            logger.warning("[RAG] Answer stream timed out")
            yield "\n\n⚠️ Hệ thống chưa kịp tạo phần tóm tắt. Bạn vẫn có thể xem các gói và nguồn tham khảo bên dưới."
        except Exception as e:
            logger.error(f"[RAG] Stream error: {type(e).__name__}: {e}", exc_info=True)
            yield "\n\n⚠️ Không thể tạo phần tóm tắt lúc này. Các gói và nguồn tham khảo vẫn được giữ lại."

    @staticmethod
    def _format_locations(locations: Any) -> str:
        """Format locations thành string. locations có thể là list[str] hoặc list[dict]."""
        if not locations:
            return ""
        if isinstance(locations, str):
            return locations

        parts = []
        for loc in locations:
            if isinstance(loc, dict):
                # Ưu tiên tỉnh/huyện, bỏ qua field rỗng
                name = (
                    loc.get("districtName")
                    or loc.get("wardName")
                    or loc.get("provName")
                    or loc.get("provCode")
                    or ""
                )
                if name:
                    parts.append(str(name))
            else:
                parts.append(str(loc))

        # Bỏ trùng lặp, giữ thứ tự
        seen = set()
        unique = []
        for p in parts:
            if p not in seen:
                seen.add(p)
                unique.append(p)
        return ", ".join(unique)

    @staticmethod
    def _build_context(docs: List[Dict[str, Any]]) -> str:
        """Format docs thành context cho LLM."""
        lines = []
        for i, doc in enumerate(docs[:10], 1):  # Top 10 docs
            bid_name = doc.get("bidName", "")
            bid_no = doc.get("bidNo", "")
            entity = doc.get("procuringEntityName", "")
            price = doc.get("bidPrice")
            locations = RAGService._format_locations(doc.get("locations"))
            open_date = doc.get("bidOpenDate", "")
            close_date = doc.get("bidCloseDate", "")

            lines.append(f"[{i}] {bid_name}")
            if bid_no:
                lines.append(f"    Mã: {bid_no}")
            if entity:
                lines.append(f"    Bên mời thầu: {entity}")
            if price:
                lines.append(f"    Giá: {price:,.0f} VNĐ")
            if locations:
                lines.append(f"    Địa điểm: {locations}")
            if open_date:
                lines.append(f"    Mở thầu: {open_date}")
            if close_date:
                lines.append(f"    Đóng thầu: {close_date}")
            lines.append("")

        return "\n".join(lines)

    # Câu hỏi 1 thuộc tính của 1 gói -> ghép câu từ DB, bỏ hẳn lời gọi LLM
    # (tiết kiệm 7-12s). Chỉ dùng khi chắc chắn đúng 1 gói.
    @staticmethod
    def answer_attribute(attr: str, doc: Dict[str, Any]) -> Optional[str]:
        """Trả lời thuộc tính bằng template. None nếu doc thiếu field đó."""
        name = doc.get("bidName") or "gói thầu"
        code = doc.get("bidNo")
        label = f"**{name}**" + (f" (mã {code})" if code else "")

        if attr == "close_date":
            v = RAGService._fmt_dt(doc.get("bidCloseDate"))
            return v and f"{label} đóng thầu lúc {v} [1]."
        if attr == "open_date":
            v = RAGService._fmt_dt(doc.get("bidOpenDate"))
            return v and f"{label} mở thầu lúc {v} [1]."
        if attr == "price":
            p = doc.get("bidPrice")
            if not p:
                return None
            unit = doc.get("bidPriceUnit") or "VNĐ"
            return f"{label} có giá {p:,.0f} {unit} [1]."
        if attr == "entity":
            v = doc.get("procuringEntityName")
            return v and f"Bên mời thầu của {label} là **{v}** [1]."
        if attr == "location":
            v = RAGService._format_locations(doc.get("locations"))
            return v and f"{label} ở **{v}** [1]."
        return None

    @staticmethod
    def _fmt_dt(raw: Any) -> Optional[str]:
        """ISO date -> 'HH:MM dd/mm/yyyy'. Trả None nếu rỗng/không parse được."""
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return str(raw)
        return dt.strftime("%H:%M %d/%m/%Y") if (dt.hour or dt.minute) else dt.strftime("%d/%m/%Y")

    @staticmethod
    def format_citations(docs: List[Dict[str, Any]]) -> str:
        """Format citations list."""
        lines = ["\n**Nguồn tham khảo:**"]
        for i, doc in enumerate(docs[:10], 1):
            bid_name = (doc.get("bidName") or "")[:80]
            bid_no = doc.get("bidNo") or ""
            if bid_no:
                lines.append(f"[{i}] {bid_name} (Mã: {bid_no})")
            else:
                lines.append(f"[{i}] {bid_name}")
        return "\n".join(lines)

