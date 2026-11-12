"""
Bóc intent bằng luật - dùng 2 chỗ:
  1. Đường tắt: câu không có tín hiệu cần LLM -> khỏi gọi LLM (tiết kiệm 2-6s)
  2. Hạ cấp: LLM chết -> luật đỡ, và báo rõ điều kiện nào KHÔNG áp được

Trả về flat dict, caller map sang IntentAnalysis.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

# Giá
_RANGE = re.compile(r'từ\s+([\d.,]+)\s*(tỷ|triệu)\s+(?:đến|tới|-)\s*([\d.,]+)\s*(tỷ|triệu)', re.I)
_MAX = re.compile(r'(?:dưới|ít hơn|nhỏ hơn|không quá|tối đa|thấp hơn|<=?)\s*([\d.,]+)\s*(tỷ|triệu)', re.I)
_MIN = re.compile(r'(?:trên|hơn|lớn hơn|từ|tối thiểu|cao hơn|>=?)\s*([\d.,]+)\s*(tỷ|triệu)', re.I)
_YEAR = re.compile(r'năm\s+(\d{4})|\b(20[12]\d)\b')

# Trạng thái
_OPEN = re.compile(r'(đang mở thầu|đang mở|còn hạn|chưa đóng|còn nhận|đang nhận hồ sơ)', re.I)
_CLOSED = re.compile(r'(đã đóng|hết hạn|đã hết hạn|đã kết thúc|đóng thầu rồi)', re.I)

# Sắp xếp (thứ tự quan trọng: khớp trước thắng)
_SORTS = [
    (re.compile(r'(sắp hết hạn|sắp đóng thầu|gần hết hạn|sắp tới hạn)', re.I), "deadline_asc"),
    (re.compile(r'(đắt nhất|giá cao nhất|giá trị lớn nhất|lớn nhất|cao nhất)', re.I), "price_desc"),
    (re.compile(r'(rẻ nhất|giá thấp nhất|giá trị nhỏ nhất|nhỏ nhất|thấp nhất)', re.I), "price_asc"),
    (re.compile(r'(mới nhất|gần đây nhất|mới đăng|mới nhất đây)', re.I), "newest"),
]

# Loại gói thầu (investField) - khớp cụm dài trước
_CATEGORIES = [
    ("phi tư vấn", "PTV"),
    ("tư vấn", "TV"),
    ("xây lắp", "XL"),
    ("hàng hóa", "HH"),
    ("hỗn hợp", "HON_HOP"),
    ("khác", "KHAC"),
]

# Keywords cho category detection (bổ sung cho exact match)
_CATEGORY_KEYWORDS = {
    "HH": [
        r'\b(mua sắm|mua|cung cấp|thiết bị|máy móc|vật tư|hàng hóa|máy tính|phần mềm|'
        r'thuốc|dược phẩm|y tế|văn phòng phẩm|đèn|led|ups|iot|erp|cctv|camera|servo)',
    ],
    "XL": [
        r'\b(xây dựng|xây lắp|xây|lắp đặt|thi công|sửa chữa|nâng cấp|cải tạo|'
        r'xd|cầu|đường|trường|bệnh viện|nhà|công trình|hạ tầng|điện|nước|'
        r'chiếu sáng|giao thông)',
    ],
    "TV": [
        r'\b(tư vấn|thiết kế|lập|khảo sát|giám sát|đào tạo|huấn luyện)',
    ],
}

_CAT_NEGATION = re.compile(r'(không phải|ngoài|trừ|loại trừ)\s+(xây lắp|hàng hóa|tư vấn|phi tư vấn)', re.I)

# Tín hiệu luật KHÔNG xử lý được -> cần LLM
_NEGATION = re.compile(r'(không phải|không bao gồm|ngoài ra|\bngoài\b|\btrừ\b|loại trừ|except)', re.I)
_COMPARE = re.compile(r'(so sánh|khác nhau|hơn kém|cái nào tốt|chênh lệch|đối chiếu)', re.I)
_AGGREGATE = re.compile(r'(bao nhiêu gói|có bao nhiêu|tổng số|tổng giá trị|thống kê|trung bình|\btop\s*\d|phân bố)', re.I)
_REL_TIME = re.compile(r'(tháng này|tháng sau|tháng tới|tuần này|tuần sau|tuần tới|quý\s*[1-4]|hôm nay|ngày mai|\d+\s*(ngày|tuần|tháng)\s*(tới|nữa|qua))', re.I)

# Tham chiếu tới gói đã nói
_REF_NTH = re.compile(r'gói\s*(?:thứ\s*)?(\d+)\b', re.I)
_REF_WORDS = re.compile(
    r'(gói (?:đó|này|ấy|vừa rồi|vừa nói|trên|đầu tiên|cuối|cuối cùng)'
    r'|cái (?:đó|này|đầu tiên|đầu|cuối)'
    r'|\bnó\b|\bchúng\b|gói nào trong đó|trong đó'
    r'|\bthêm\b|\bcòn\b|\bnữa\b)', re.I
)
_REF_ORDINAL = {
    "đầu tiên": 1, "đầu": 1, "thứ nhất": 1, "thứ hai": 2, "thứ ba": 3,
    "cuối": -1, "cuối cùng": -1,
}

# Thuộc tính trả lời được bằng template, không cần LLM
ATTR_PATTERNS = [
    (re.compile(r'(đóng thầu|hết hạn|deadline)\s*(khi nào|lúc nào|ngày nào|bao giờ)?', re.I), "close_date"),
    (re.compile(r'(mở thầu)\s*(khi nào|lúc nào|ngày nào|bao giờ)?', re.I), "open_date"),
    (re.compile(r'(giá|giá trị|trị giá|dự toán)\s*(bao nhiêu|là bao nhiêu|thế nào)?', re.I), "price"),
    (re.compile(r'(chủ đầu tư|bên mời thầu|đơn vị mời|ai mời)', re.I), "entity"),
    (re.compile(r'(ở đâu|địa điểm|tỉnh nào|khu vực nào)', re.I), "location"),
]

_UNIT = {"tỷ": 1_000_000_000, "triệu": 1_000_000}


def _vnd(num: str, unit: str) -> int:
    return int(float(num.replace(".", "").replace(",", ".")) * _UNIT[unit.lower()])


def _find_alias(haystack: str, alias: str) -> int:
    """
    Vị trí alias trong câu, -1 nếu không có.
    Alias ngắn ("hn", "hp") phải đứng riêng thành từ, nếu không "hp" khớp bừa
    trong từ khác và gán sai tỉnh.
    """
    if len(alias) > 4:
        return haystack.find(alias)
    m = re.search(rf'(?<![\w]){re.escape(alias)}(?![\w])', haystack)
    return m.start() if m else -1


def detect_reference(query: str) -> Optional[int]:
    """
    Câu có tham chiếu tới gói đã nói trước đó?

    Returns:
        None nếu không phải tham chiếu.
        index 1-based của gói trong danh sách lượt trước (-1 = gói cuối),
        0 = tham chiếu chung ("gói đó") -> dùng focus_id.
    """
    q = query.lower().strip()

    if m := _REF_NTH.search(q):
        return int(m.group(1))

    if not _REF_WORDS.search(q):
        return None

    for word, idx in _REF_ORDINAL.items():
        if word in q:
            return idx
    return 0


def detect_attribute(query: str) -> Optional[str]:
    """Câu hỏi 1 thuộc tính cụ thể -> trả lời bằng template từ DB, khỏi gọi LLM."""
    for pat, name in ATTR_PATTERNS:
        if pat.search(query):
            return name
    return None


def parse(query: str, province_lookup=None) -> Dict[str, Any]:
    """
    Bóc filter + topic bằng luật.

    Args:
        query: câu hỏi
        province_lookup: callable(name) -> list[code]; None thì bỏ qua tỉnh

    Returns:
        {filters, topic, sort, needs_llm, llm_signals}
        needs_llm=True khi có ý luật không diễn đạt được (phủ định, so sánh,
        thống kê, thời gian tương đối).
    """
    filters: Dict[str, Any] = {}
    spans: List[Tuple[int, int]] = []
    sort = None

    if m := _YEAR.search(query):
        filters["year"] = int(m.group(1) or m.group(2))
        spans.append(m.span())

    if m := _RANGE.search(query):
        filters["price_min"] = _vnd(m.group(1), m.group(2))
        filters["price_max"] = _vnd(m.group(3), m.group(4))
        spans.append(m.span())
    elif m := _MAX.search(query):
        filters["price_max"] = _vnd(m.group(1), m.group(2))
        spans.append(m.span())
    elif m := _MIN.search(query):
        filters["price_min"] = _vnd(m.group(1), m.group(2))
        spans.append(m.span())

    if m := _OPEN.search(query):
        filters["status"] = "open"
        spans.append(m.span())
    elif m := _CLOSED.search(query):
        filters["status"] = "closed"
        spans.append(m.span())

    # Category: khớp cụm dài trước (phi tư vấn > tư vấn)
    cat_exclude = []

    # Check negation first
    if m := _CAT_NEGATION.search(query):
        cat_text = m.group(2).lower()
        for phrase, code in _CATEGORIES:
            if phrase in cat_text:
                cat_exclude.append(code)
                spans.append(m.span())
                break

    # Then check positive category (skip negated phrase)
    for phrase, code in _CATEGORIES:
        pat = r'\b' + re.escape(phrase) + r'\b'
        for m in re.finditer(pat, query, re.I):
            # Skip if inside negation span
            if any(s <= m.start() < e for s, e in spans):
                continue
            filters["category"] = code
            spans.append(m.span())
            break
        if "category" in filters:
            break

    # Fallback: keyword-based detection if no exact match
    if "category" not in filters:
        q_lower = query.lower()
        for cat_code, patterns in _CATEGORY_KEYWORDS.items():
            for pattern in patterns:
                if re.search(pattern, q_lower, re.I):
                    filters["category"] = cat_code
                    break
            if "category" in filters:
                break

    if cat_exclude:
        filters["category_exclude"] = cat_exclude

    for pat, name in _SORTS:
        if m := pat.search(query):
            sort = name
            spans.append(m.span())
            break

    if province_lookup:
        codes, prov_spans = _match_provinces(query, province_lookup)
        if codes:
            filters["location"] = {"include": codes, "exclude": []}
            spans.extend(prov_spans)

    signals = []
    if _NEGATION.search(query):
        signals.append("loại trừ")
    if _COMPARE.search(query):
        signals.append("so sánh")
    if _AGGREGATE.search(query):
        signals.append("thống kê")
    if _REL_TIME.search(query):
        signals.append("thời gian tương đối")

    return {
        "filters": filters,
        "topic": _strip_spans(query, spans),
        "sort": sort,
        "needs_llm": bool(signals),
        "llm_signals": signals,
    }


def _match_provinces(query: str, lookup) -> Tuple[List[str], List[Tuple[int, int]]]:
    """
    Bóc TẤT CẢ tỉnh trong câu ("Hải Phòng và Quảng Ninh" -> 2 tỉnh).

    Khớp theo chuỗi dài nhất trước, rồi loại vùng đã khớp để "Hà Nội" không
    ăn mất "Hà Nam" và alias ngắn không chồng lên tên dài.
    """
    q_low = query.lower()

    # (độ dài, vị trí, codes) - duyệt alias dài trước
    hits = []
    for name, entry in lookup.items():
        if isinstance(entry, dict):
            codes = entry.get("codes") or []
            aliases = [name] + list(entry.get("aliases") or [])
        else:
            codes, aliases = entry, [name]
        if not codes:
            continue
        for alias in aliases:
            idx = _find_alias(q_low, alias.lower())
            if idx >= 0:
                hits.append((len(alias), idx, tuple(codes)))

    hits.sort(key=lambda h: -h[0])

    taken: List[Tuple[int, int]] = []
    codes_out: List[str] = []
    spans_out: List[Tuple[int, int]] = []
    for ln, idx, codes in hits:
        s, e = idx, idx + ln
        if any(s < te and e > ts for ts, te in taken):
            continue  # chồng lấn vùng đã khớp
        if codes[0] in codes_out:
            continue  # cùng tỉnh khớp qua alias khác
        taken.append((s, e))
        codes_out.append(codes[0])  # Chỉ lấy mã chính, không extend toàn bộ
        spans_out.append((s, e))

    return codes_out, spans_out


def _strip_spans(query: str, spans: List[Tuple[int, int]]) -> str:
    """Topic = query trừ các đoạn đã bóc thành filter."""
    if not spans:
        return query.strip()

    spans = sorted(spans)
    parts, last = [], 0
    for s, e in spans:
        if s >= last:
            parts.append(query[last:s])
            last = e
    parts.append(query[last:])

    topic = re.sub(r'\s+', ' ', " ".join(parts)).strip()
    topic = re.sub(r'^\s*(và|,|\.)\s*', '', topic)
    topic = re.sub(r'\s*(ở|tại|của|trong|vào|,|\.|và)\s*$', '', topic).strip()
    return topic
