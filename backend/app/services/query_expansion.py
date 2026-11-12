"""Query expansion cho semantic queries - sinh cụm từ kiểu tên gói thầu."""
import json
from typing import List, Dict, Any
from app.services.deepseek_client import DeepSeekClient

async def expand_query(query: str) -> List[str]:
    """
    Sinh 3-5 cụm từ mở rộng cho semantic query.

    Args:
        query: câu hỏi tự nhiên (VD: "cải thiện lưu thông giữa các khu đô thị")

    Returns:
        List các cụm từ kiểu tên gói thầu
    """
    system_prompt = """Bạn là chuyên gia đấu thầu Việt Nam. Nhiệm vụ: với câu hỏi tự nhiên, sinh 3-5 cụm từ như tên gói thầu thật.

Đặc điểm tên gói thầu:
- Kỹ thuật, cụ thể: "Xây dựng tuyến đường", "Cung cấp thiết bị y tế"
- Ít từ trừu tượng: không dùng "cải thiện", "nâng cao", "tăng cường"
- Có danh từ rõ ràng: đường, cầu, thiết bị, phần mềm, xây dựng

VD:
Query: "cải thiện lưu thông giữa các khu đô thị"
→ ["xây dựng đường giao thông", "cải tạo hệ thống đường", "nâng cấp hạ tầng giao thông", "xây dựng cầu vượt", "mở rộng tuyến đường"]

Query: "nâng cao chất lượng khám chữa bệnh"
→ ["cung cấp thiết bị y tế", "mua sắm trang thiết bị bệnh viện", "xây dựng phòng khám", "nâng cấp cơ sở y tế", "thiết bị điều trị"]

Trả JSON: {"expansions": ["...", "...", ...]}"""

    user_prompt = f'Query: "{query}"'

    response = await DeepSeekClient.chat(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        response_format="json",
        temperature=0.3,
        max_tokens=200
    )

    result = json.loads(response)
    return result.get("expansions", [])


# Test
if __name__ == "__main__":
    import asyncio

    test_queries = [
        "cải thiện lưu thông giữa các khu đô thị",
        "nâng cao chất lượng khám chữa bệnh",
    ]

    async def test():
        for q in test_queries:
            expansions = await expand_query(q)
            print(f"\nQuery: {q}")
            print(f"Expansions: {expansions}")

    asyncio.run(test())
