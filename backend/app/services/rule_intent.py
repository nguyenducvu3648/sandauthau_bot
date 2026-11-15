"""
Bóc intent bằng luật - dùng 2 chỗ:
  1. Đường tắt: câu không có tín hiệu cần LLM -> khỏi gọi LLM (tiết kiệm 2-6s)
  2. Hạ cấp: LLM chết -> luật đỡ, và báo rõ điều kiện nào KHÔNG áp được

Trả về flat dict, caller map sang IntentAnalysis.
"""
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

# Giá
_RANGE = re.compile(r'từ\s+([\d.,]+)\s*(tỷ|triệu)\s+(?:đến|tới|-)\s*([\d.,]+)\s*(tỷ|triệu)', re.I)
_MAX = re.compile(r'(?:dưới|ít hơn|nhỏ hơn|không quá|tối đa|thấp hơn|thay|<=?)\s*([\d.,]+)\s*(tỷ|triệu)', re.I)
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
        r'thuốc|dược phẩm|y tế|văn phòng phẩm|đèn|led|ups|iot|erp|cctv|camera|servo)\b',
    ],
    "XL": [
        r'\b(xây dựng|xây lắp|xây|lắp đặt|thi công|sửa chữa|nâng cấp|cải tạo|'
        r'xd|cầu|đường|trường|bệnh viện|nhà|công trình|hạ tầng|điện|nước|'
        r'chiếu sáng|giao thông)\b',
    ],
    "TV": [
        r'\b(tư vấn|thiết kế|lập|khảo sát|giám sát|đào tạo|huấn luyện)\b',
    ],
}

_CAT_NEGATION = re.compile(r'(không phải|ngoài|trừ|loại trừ)\s+(xây lắp|hàng hóa|tư vấn|phi tư vấn)', re.I)

# Tín hiệu luật KHÔNG xử lý được -> cần LLM
_NEGATION = re.compile(r'(không phải|không bao gồm|ngoài ra|\bngoài\b|\btrừ\b|loại trừ|except)', re.I)
_COMPARE = re.compile(r'(so sánh|khác nhau|hơn kém|cái nào tốt|chênh lệch|đối chiếu)', re.I)
_AGGREGATE = re.compile(r'(bao nhiêu gói|có bao nhiêu|tổng số|tổng giá trị|thống kê|trung bình|\btop\s*\d|phân bố)', re.I)
_REL_TIME = re.compile(r'(tháng này|tháng sau|tháng tới|tuần này|tuần sau|tuần tới|quý\s*[1-4]|hôm nay|ngày mai|\d+\s*(ngày|tuần|tháng)\s*(tới|nữa|qua))', re.I)

_EXACT_TERM = re.compile(
    r'\b(?:[A-Z]{2,}[-_]?\d{2,}|\d{2,}(?:/\d{2,})+(?:/[A-ZĐ-Ỹ]+)?|ISO\s*\d+(?:[:.-]\d+)?)\b',
    re.I,
)
_CONTINUATION = re.compile(r'\b(thêm\s+điều kiện|bổ sung|giữ nguyên|đổi sang|lọc thêm)\b', re.I)
_FUNCTIONAL = re.compile(r'\b(?:gói\s+thầu|tìm(?:\s+kiếm)?|cho\s+(?:tôi|mình)|giúp\s+(?:tôi|mình)|có\s+bao\s+nhiêu|bao\s+nhiêu|so\s+sánh)\b', re.I)

# Tham chiếu tới gói đã nói
_REF_NTH = re.compile(r'gói\s*(?:thứ\s*)?(\d+)\b', re.I)
_REF_WORDS = re.compile(
    r"g.i\s+th.\s+nh.t\b"
    r"|"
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
    query = unicodedata.normalize("NFC", query or "")
    filters: Dict[str, Any] = {}
    spans: List[Tuple[int, int]] = []
    sort = None
    exact_terms = [m.group(0) for m in _EXACT_TERM.finditer(query)]
    spans.extend(m.span() for m in _FUNCTIONAL.finditer(query))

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

    # Then check positive categories (skip negated phrases). Preserve all
    # explicit categories so multi-intent retrieval can use an OR filter.
    positive_categories = []
    for phrase, code in _CATEGORIES:
        pat = r'\b' + re.escape(phrase) + r'\b'
        for m in re.finditer(pat, query, re.I):
            if any(s <= m.start() < e for s, e in spans):
                continue
            if code not in positive_categories:
                positive_categories.append(code)
            break
    if positive_categories:
        filters["category"] = positive_categories[0]
        if len(positive_categories) > 1:
            filters["category_any"] = positive_categories

    # Fallback: keyword-based detection if no exact match
    if "category" not in filters:
        q_lower = _mask_spans(query, spans).lower()
        q_fold = _fold(q_lower)
        has_diacritics = any(
            unicodedata.combining(char)
            for char in unicodedata.normalize("NFD", q_lower)
        )

        if re.search(r"\b(led|lighting)\b.*\b(đường|duong|phố|pho)\b", q_lower, re.I):
            filters["category"] = "XL"
        elif re.search(r"\by te\b", q_fold) and re.search(r"\bgiao duc\b", q_fold):
            # Cross-domain OR query: do not force the healthcare category.
            pass
        elif re.search(r"(hạ tầng công nghệ thông tin|ha tang cong nghe thong tin|\bit infrastructure\b)", q_lower, re.I):
            filters["category"] = "HH"
        elif re.search(r"(đội ngũ giáo viên|doi ngu giao vien|giảng viên|giang vien)", q_lower, re.I):
            filters["category"] = "TV"
        else:
            for cat_code, patterns in _CATEGORY_KEYWORDS.items():
                for pattern in patterns:
                    if re.search(pattern, q_lower, re.I) or (
                        not has_diacritics and re.search(_fold(pattern), q_fold, re.I)
                    ):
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

    clear = []
    if re.search(r"bỏ\s+(?:điều kiện\s+)?năm", query, re.I):
        clear.append("year")
    if re.search(r"(?:không\s+giới\s+hạn|bỏ\s+(?:điều kiện\s+)?giá)", query, re.I):
        clear.extend(["price_min", "price_max"])

    recognized_negation = bool(cat_exclude)
    district_match = re.search(
        r"(?:không phải|ngoài|trừ|loại trừ)\s+(quận|huyện|thành phố)\s+([^,.;]+)",
        query,
        re.I,
    )
    if district_match:
        filters["district_exclude"] = [
            f"{district_match.group(1)} {district_match.group(2).strip()}"
        ]
        spans.append(district_match.span())
        recognized_negation = True

    if province_lookup:
        codes, prov_spans = _match_provinces(query, province_lookup)
        if codes:
            include_codes = []
            exclude_codes = []
            for code, (start, end) in zip(codes, prov_spans):
                prefix = query[max(0, start - 24):start]
                if re.search(r"(không phải|ngoài|trừ|loại trừ)\s*$", prefix, re.I):
                    exclude_codes.append(code)
                    recognized_negation = True
                else:
                    include_codes.append(code)
            filters["location"] = {"include": include_codes, "exclude": exclude_codes}
            spans.extend(prov_spans)

    if "district_exclude" not in filters:
        remaining = _mask_spans(query, spans)
        topic_negation = re.search(
            r"(?:không phải|ngoài|trừ|loại trừ)\s+([^,.;]+)",
            remaining,
            re.I,
        )
        if topic_negation:
            excluded_topic = topic_negation.group(1).strip()
            if excluded_topic:
                filters["topic_exclude"] = [excluded_topic]
                spans.append(topic_negation.span())
                recognized_negation = True

    signals = []
    if _NEGATION.search(query) and not recognized_negation:
        signals.append("loại trừ")

    compare_entities = None
    if _COMPARE.search(query):
        location_codes = filters.get("location", {}).get("include", [])
        if len(location_codes) == 2 or len(exact_terms) == 2:
            compare_entities = location_codes or exact_terms
        else:
            signals.append("so sánh")

    if _REL_TIME.search(query):
        signals.append("thời gian tương đối")

    if _CONTINUATION.search(query):
        scope = "continuation"
    else:
        scope = "new"

    requery = bool(re.search(r"t.m\s+l.i|tim\s+lai", query, re.I))

    if _AGGREGATE.search(query):
        output_mode = "aggregate"
    elif _COMPARE.search(query):
        output_mode = "compare"
    else:
        output_mode = "list"

    clarification_question = None
    if re.search(r"\b\d{2,}/\d{2,}/[A-ZĐ-Ỹ]{1,8}\b", query, re.I):
        clarification_question = "Không tìm thấy số hiệu này trong dữ liệu. Vui lòng kiểm tra lại mã hoặc bổ sung tên gói thầu."

    unresolved = list(signals)
    topic = _strip_spans(query, spans)
    intent_topics = [
        part.strip()
        for part in re.split(r"\s+(?:v\u00e0|ho\u1eb7c|and|or)\s+", topic, flags=re.I)
        if part.strip()
    ]
    return {
        "filters": filters,
        "topic": topic,
        "intent_topics": intent_topics,
        "sort": sort,
        "needs_llm": bool(signals),
        "llm_signals": signals,
        "unresolved": unresolved,
        "exact_terms": exact_terms,
        "scope": scope,
        "output_mode": output_mode,
        "aggregate_by": "count" if output_mode == "aggregate" else None,
        "top_n": _extract_top_n(query),
        "compare_entities": compare_entities,
        "needs_clarification": clarification_question is not None,
        "clarification_question": clarification_question,
        "clear": clear,
        "requery": requery,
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



def _fold(value: str) -> str:
    normalized = unicodedata.normalize("NFD", value)
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _mask_spans(query: str, spans: List[Tuple[int, int]]) -> str:
    """Replace consumed spans without changing offsets used by later rules."""
    chars = list(query)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = " "
    return "".join(chars)


def _extract_top_n(query: str) -> Optional[int]:
    match = re.search(r"\btop\s*(\d+)\b", query, re.I)
    return int(match.group(1)) if match else None
