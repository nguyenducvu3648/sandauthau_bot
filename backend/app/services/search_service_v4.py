"""
Search Service V4 - Full 8-step implementation theo Sandauthau_Search_V4_Spec.md.
Không chia layer, code toàn bộ luồng trong 1 file.
"""
import re
import json
import time
import asyncio
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict, field
from elasticsearch import Elasticsearch, AsyncElasticsearch

from app.services.location_service import LocationService
from app.services.deepseek_client import DeepSeekClient
from app.services.analysis_cache import AnalysisCache
from app.services import rule_intent
from app.config import settings

logger = logging.getLogger(__name__)


# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class IntentAnalysis:
    """Kết quả phân tích từ LLM (bước 3)."""
    scope: str  # "new" | "continuation"
    output_mode: str  # "list" | "aggregate" | "compare" | "chat"
    topic: Optional[str]
    filters: Dict[str, Any]
    clear: List[str]
    sort: Optional[str]
    aggregate_by: Optional[str]
    top_n: Optional[int]
    compare_entities: Optional[List[str]]
    needs_clarification: bool
    clarification_question: Optional[str]
    fallback_to_v3: bool = False
    parse_time_ms: float = 0
    source: str = "llm"  # llm | rule | rule_degraded (LLM chết, luật đỡ)
    unapplied: List[str] = field(default_factory=list)  # ý user KHÔNG áp dụng được
    llm_called: bool = False  # lượt này có thực sự gọi LLM không (test: no_llm_analysis)


@dataclass
class SearchResult:
    """Kết quả cuối cùng trả về user."""
    bids: List[Dict[str, Any]]
    total: int
    took_ms: float
    filters_applied: Dict[str, Any]
    relaxed_filters: List[str]
    clarification: Optional[str]
    aggregation: Optional[Dict[str, Any]]
    session_id: str
    method: Optional[str] = None  # by_code | filter_only | hybrid | aggregate | none
    fast_path: Optional[str] = None  # bid_code | casual | pagination | reference | null
    timings: Optional[Dict[str, float]] = None  # Timing breakdown
    _debug_intent: Optional[Dict[str, Any]] = None  # Debug field
    degraded: bool = False
    unapplied: List[str] = field(default_factory=list)
    intent_source: str = "llm"  # rule | llm | degraded
    scope: str = "new"  # new | continuation (test mục 3.3b)
    no_new_search: bool = False  # lượt này KHÔNG search lại (pagination/reference)
    focus_rank: Optional[int] = None  # "gói thứ N" đang được hỏi (1-based)
    session_state: Optional[Dict[str, Any]] = None  # state phiên sau lượt (test)


# ============================================================================
# STEP 1: FAST PATH
# ============================================================================

class FastPath:
    """Bước 1 - Fast path không qua LLM."""

    # Regex mã gói thầu (P4 - từ data thật)
    # Support: pure 12 digits, XX+6-10 digits, hoặc XX-YYYY-NNN
    BID_CODE_PATTERN = re.compile(r'\b(\d{12}|[A-Z]{2}[-]?\d{4}[-]?\d{1,6}|[A-Z]{2}\d{6,10})\b')

    # Stopwords xã giao
    GREETINGS = {
        'xin chào', 'chào bạn', 'hello', 'hi',
        'cảm ơn', 'thank you', 'thanks', 'cám ơn'
    }

    # Từ khoá cho thấy câu hỏi NHẮM VÀO dữ liệu gói thầu
    TENDER_KEYWORDS = (
        'gói thầu', 'goi thau', 'đấu thầu', 'dau thau', 'thầu', 'thau',
        'mời thầu', 'bên mời', 'chủ đầu tư', 'nhà thầu', 'dự toán',
        'mở thầu', 'đóng thầu', 'chỉ định thầu', 'chào hàng',
        'hồ sơ', 'bid', 'tender', 'dự án', 'du an', 'mua sắm', 'mua sam',
    )

    # Câu hỏi chung / xã giao không liên quan dữ liệu: ngày tháng, thời tiết,
    # toán, hỏi về bot. Để LLM trả lời tự nhiên, không query ES.
    CASUAL_PATTERNS = [
        r'\b(hôm nay|hiện tại|bây giờ|giờ này)\b.*\b(ngày|thứ|mấy giờ|giờ)\b',
        r'\bngày\s*(bao nhiêu|mấy)\b',
        r'\b(thứ mấy|mấy giờ|ngày mấy)\b',
        r'\bthời tiết\b',
        r'\b(bạn là ai|bạn tên gì|bạn làm được gì|bạn giúp được gì)\b',
        r'\b(bạn có thể làm gì|giới thiệu về bạn)\b',
        r'^\s*\d+\s*[\+\-\*/x]\s*\d+\s*=?\s*\??\s*$',
        r'\b(bạn khỏe|khỏe không|dạo này)\b',
    ]

    @classmethod
    def is_casual(cls, query: str) -> bool:
        """
        Câu hỏi xã giao / kiến thức chung → LLM trả lời trực tiếp, không search ES.

        Có từ khoá về thầu thì luôn coi là search, kể cả câu có dạng câu hỏi chung
        (vd "gói thầu nào mở hôm nay" phải search, không phải casual).
        """
        q = query.lower().strip()
        if not q:
            return False

        if any(kw in q for kw in cls.TENDER_KEYWORDS):
            return False

        if cls.is_pure_greeting(query):
            return True

        return any(re.search(p, q) for p in cls.CASUAL_PATTERNS)

    @classmethod
    def extract_bid_code(cls, query: str) -> Optional[str]:
        """Extract mã gói thầu, mask để không bị bóc filter."""
        match = cls.BID_CODE_PATTERN.search(query.upper())
        return match.group(0) if match else None

    @classmethod
    def is_pure_greeting(cls, query: str) -> bool:
        """Check xã giao thuần (sau khi bỏ lời chào, còn rỗng)."""
        q_lower = query.lower().strip()

        # Bỏ stopwords
        for greeting in cls.GREETINGS:
            q_lower = re.sub(rf'\b{re.escape(greeting)}\b', '', q_lower)

        # Sau khi bỏ, chỉ còn dấu câu/khoảng trắng → thuần
        return len(q_lower.strip(' ,.!?')) == 0


# ============================================================================
# STEP 2: PAGINATION
# ============================================================================

class PaginationHandler:
    """Bước 2 - Phân trang nhanh từ ranked_ids."""

    PAGINATION_PATTERNS = [
        r'^\s*(thêm|xem thêm|tiếp|trang tiếp)\s*(\d+)?\s*(gói|kết quả|nữa)?\s*$',
        r'^\s*trang\s+(tiếp theo|sau)\s*$',
        r'^\s*next\s*$'
    ]

    @classmethod
    def is_pagination(cls, query: str, session: Optional[Dict]) -> bool:
        """Check câu hỏi là pagination và session có ranked_ids."""
        if not session or not session.get('ranked_ids'):
            return False

        q_lower = query.lower().strip()
        return any(re.match(p, q_lower) for p in cls.PAGINATION_PATTERNS)

    @classmethod
    def extract_limit(cls, query: str) -> int:
        """Extract số lượng gói cần lấy thêm (default 10)."""
        match = re.search(r'(\d+)', query)
        return int(match.group(1)) if match else 10


# ============================================================================
# STEP 3: LLM INTENT ANALYSIS
# ============================================================================

class IntentAnalyzer:
    """Bước 3 - Phân tích intent bằng LLM."""

    # Schema JSON (cố định)
    SCHEMA = {
        "type": "object",
        "properties": {
            "scope": {"type": "string", "enum": ["new", "continuation"]},
            "output_mode": {"type": "string", "enum": ["list", "aggregate", "compare", "chat"]},
            "topic": {"type": ["string", "null"]},
            "filters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "object",
                        "properties": {
                            "include": {"type": "array", "items": {"type": "string"}},
                            "exclude": {"type": "array", "items": {"type": "string"}}
                        }
                    },
                    "year": {"type": ["integer", "null"]},
                    "price_min": {"type": ["number", "null"]},
                    "price_max": {"type": ["number", "null"]},
                    "bid_form": {"type": ["string", "null"]},
                    "category": {"type": ["string", "null"]},
                    "status": {"type": ["string", "null"], "enum": ["open", "closed", "awarded", None]},
                    "deadline_from": {"type": ["string", "null"]},
                    "deadline_to": {"type": ["string", "null"]}
                }
            },
            "clear": {"type": "array", "items": {"type": "string"}},
            "sort": {"type": ["string", "null"]},
            "aggregate_by": {"type": ["string", "null"]},
            "top_n": {"type": ["integer", "null"]},
            "compare_entities": {"type": ["array", "null"]},
            "needs_clarification": {"type": "boolean"},
            "clarification_question": {"type": ["string", "null"]}
        },
        "required": ["scope", "output_mode"]
    }

    def __init__(self, llm_client, location_service: LocationService):
        """
        Args:
            llm_client: LLM client (OpenAI-compatible hoặc Anthropic)
            location_service: LocationService instance
        """
        self.client = llm_client
        self.location = location_service
        self.is_anthropic = hasattr(llm_client, 'messages')  # Detect if Anthropic client

    async def analyze(
        self,
        query: str,
        session: Optional[Dict],
        today: str,
        timeout_ms: int = 4000
    ) -> IntentAnalysis:
        """
        Phân tích câu hỏi. Luật đi trước: câu không có tín hiệu cần LLM
        (phủ định/so sánh/thống kê/thời gian tương đối) thì khỏi gọi LLM.
        """
        start = time.time()

        rule = rule_intent.parse(query, self.location._load_provinces())

        # Đường tắt: luật đủ -> tiết kiệm trọn 2-6s của lời gọi LLM.
        if not rule["needs_llm"] and not (session and session.get("topic")):
            return self._from_rule(rule, "rule", start)

        # Cache: câu giống nhau trong ngày trả luôn
        cached = AnalysisCache.get(query, today)
        if cached:
            ia = IntentAnalysis(**cached)
            ia.parse_time_ms = (time.time() - start) * 1000
            return ia

        prompt = self._build_prompt(query, session, today)

        try:
            content = await self._call_with_hedge(prompt, timeout_ms)

            # Debug: print raw LLM response
            if settings.DEBUG_LLM:
                print(f"\n=== LLM RAW RESPONSE ===\n{content}\n=== END ===\n")

            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if not json_match:
                raise ValueError("No JSON found in response")

            data = json.loads(json_match.group(0))

            # Validate + cache
            validated = self._validate(data)
            validated.llm_called = True
            validated.parse_time_ms = (time.time() - start) * 1000
            AnalysisCache.set(query, today, asdict(validated))

            return validated

        except Exception as e:
            # LLM chết -> luật đỡ, nhưng phải khai báo điều kiện nào KHÔNG áp được
            # để user không nhận kết quả sai thầm lặng.
            logger.warning(f"LLM ANALYSIS FAILED: {type(e).__name__}: {e}")
            if settings.DEBUG_LLM:
                import traceback
                traceback.print_exc()
            return self._from_rule(rule, "rule_degraded", start)

    async def _call_with_hedge(self, prompt: str, timeout_ms: int) -> str:
        """
        Gọi LLM chính, sau HEDGE_DELAY_MS gọi thêm dự phòng, trả về kết quả nào về trước.
        Nếu không có HEDGE_PROVIDER hoặc giống chính -> không hedge.
        """
        hedge_provider = settings.HEDGE_PROVIDER.lower()
        primary = settings.LLM_PROVIDER.lower()

        if not hedge_provider or hedge_provider == primary:
            # Không hedge: gọi chính thôi
            return await self._call_llm(primary, prompt, timeout_ms)

        # Hedge: chính + dự phòng race nhau
        hedge_delay = settings.HEDGE_DELAY_MS / 1000

        async def primary_call():
            return await self._call_llm(primary, prompt, timeout_ms)

        async def hedge_call():
            await asyncio.sleep(hedge_delay)
            return await self._call_llm(hedge_provider, prompt, timeout_ms - int(hedge_delay * 1000))

        tasks = [asyncio.create_task(primary_call()), asyncio.create_task(hedge_call())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)

        # Cancel task còn lại
        for t in pending:
            t.cancel()

        return done.pop().result()

    async def _call_llm(self, provider: str, prompt: str, timeout_ms: int) -> str:
        """Gọi 1 provider cụ thể."""
        if self.is_anthropic and provider == "claude":
            response = await asyncio.wait_for(
                self.client.messages.create(
                    model="claude-3-5-sonnet-20241022",
                    max_tokens=1024,
                    temperature=0,
                    messages=[{"role": "user", "content": prompt}]
                ),
                timeout=timeout_ms / 1000
            )
            return response.content[0].text

        # OpenAI-compatible: DeepSeek, OpenAI, hoặc provider khác
        return await asyncio.wait_for(
            DeepSeekClient.chat(
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=1024,
                provider_override=provider
            ),
            timeout=timeout_ms / 1000
        )

    def _from_rule(self, rule: Dict[str, Any], source: str, start: float) -> IntentAnalysis:
        """Map kết quả luật sang IntentAnalysis. unapplied = ý luật không diễn đạt được."""
        return IntentAnalysis(
            scope="new",
            output_mode="list",
            topic=rule["topic"],
            filters=rule["filters"],
            clear=[],
            sort=rule["sort"],
            aggregate_by=None,
            top_n=None,
            compare_entities=None,
            needs_clarification=False,
            clarification_question=None,
            fallback_to_v3=(source == "rule_degraded"),
            parse_time_ms=(time.time() - start) * 1000,
            source=source,
            unapplied=rule["llm_signals"] if source == "rule_degraded" else [],
        )

    def _build_prompt(self, query: str, session: Optional[Dict], today: str) -> str:
        """
        Prompt ngắn: không dump schema JSON dài, không dump 34 tỉnh (LLM trả
        TÊN tỉnh, _validate() tự map sang code). Prompt cũ ~2000 token -> ~250.
        """
        ctx = ""
        if session and (session.get("topic") or session.get("filters")):
            ctx = (f"\nLượt trước: topic={session.get('topic') or ''!r} "
                   f"filters={json.dumps(session.get('filters') or {}, ensure_ascii=False)}")

        return f"""Phân tích câu hỏi tìm gói thầu. Trả JSON thuần, không giải thích.

SCHEMA:
{{"scope":"new"|"continuation","output_mode":"list"|"aggregate"|"compare"|"chat",
"topic":"từ khoá lĩnh vực (bỏ tỉnh/giá/năm/trạng thái, chỉ giữ nội dung thầu)",
"filters":{{"location":{{"include":["tên tỉnh đầy đủ"],"exclude":[]}},"year":int|null,
"price_min":số VNĐ đơn vị nguyên|null,"price_max":số VNĐ đơn vị nguyên|null,
"status":"open"|"closed"|null,"category":"HH"|"XL"|"TV"|"PTV"|null,"category_exclude":["HH"|"XL"|"TV"|"PTV"]}},
"clear":[],"sort":"price_desc"|"price_asc"|"newest"|"deadline_asc"|null,
"aggregate_by":str|null,"top_n":int|null,"compare_entities":[str]|null}}

QUY TẮC:
1. scope: "new" nếu câu hỏi độc lập. "continuation" CHỈ khi có từ tham chiếu ("nó","gói đó","còn","thêm","cái này")
2. output_mode: "aggregate" nếu hỏi số lượng/thống kê ("bao nhiêu","tổng","top N"). "compare" nếu so sánh 2+ thực thể. "list" là mặc định.
3. topic: KHÔNG bao gồm tỉnh/giá/năm/trạng thái. VD: "xây dựng cầu Hà Nội 2024" -> topic:"xây dựng cầu"
4. filters.location.include: ghi TÊN TỈNH ĐẦY ĐỦ có dấu. VD: "Hà Nội", "Thành phố Hồ Chí Minh", "Đà Nẵng"
5. filters.location.exclude: CHỈ khi phủ định ĐỊA ĐIỂM ("không phải Hà Nội","ngoài Hà Nội"). VD: "ngoài Hà Nội" -> exclude:["Hà Nội"]
6. filters.category: MÃ loại gói thầu. "HH"=hàng hóa, "XL"=xây lắp, "TV"=tư vấn, "PTV"=phi tư vấn. VD: "hàng hóa" -> category:"HH"
7. filters.category_exclude: CHỈ khi phủ định LOẠI GÓI THẦU ("không phải xây lắp","ngoài hàng hóa"). VD: "không phải xây lắp" -> category_exclude:["XL"]
8. price_min/price_max: đơn vị VNĐ nguyên. VD: "dưới 5 tỷ" -> price_max:5000000000. "từ 2-10 tỷ" -> price_min:2000000000, price_max:10000000000
9. year: năm 4 chữ số. VD: "năm 2024" -> year:2024. "năm ngoái" (hôm nay {today}) -> tính năm trước
10. sort: "price_desc" (giá cao->thấp), "price_asc" (giá thấp->cao), "newest" (mới nhất), "deadline_asc" (sắp đóng thầu). Mặc định null.
11. status: "open" (đang mở thầu), "closed" (đã đóng). Không có thì null.
12. Không suy diễn - chỉ bóc thông tin RÕ RÀNG trong câu hỏi. Không chắc -> để null.

VÍ DỤ:
"xây dựng trường học Hà Nội năm 2024 dưới 5 tỷ" -> {{"scope":"new","output_mode":"list","topic":"xây dựng trường học","filters":{{"location":{{"include":["Hà Nội"]}},"year":2024,"price_max":5000000000}},"sort":null}}
"hàng hóa không phải xây lắp" -> {{"scope":"new","output_mode":"list","topic":"hàng hóa","filters":{{"category":"HH","category_exclude":["XL"]}},"sort":null}}
"bao nhiêu gói thầu Đà Nẵng" -> {{"scope":"new","output_mode":"aggregate","topic":null,"filters":{{"location":{{"include":["Đà Nẵng"]}}}},"aggregate_by":"count"}}
"gói đó đóng thầu khi nào" -> {{"scope":"continuation","output_mode":"chat","topic":null,"filters":{{}}}}

Hôm nay: {today}{ctx}
Câu hỏi: {query}
JSON:"""

    def _validate(self, data: Dict) -> IntentAnalysis:
        """Validate và chuẩn hóa JSON."""
        # Check required
        if "scope" not in data or "output_mode" not in data:
            raise ValueError("Missing required fields")

        # Chuẩn hóa location codes
        filters = data.get("filters", {})
        if "location" in filters and "include" in filters["location"]:
            codes = []
            for name in filters["location"]["include"]:
                prov_codes = self.location.get_province_codes(name)
                if prov_codes:
                    codes.extend(prov_codes)
            filters["location"]["include"] = codes

        return IntentAnalysis(
            scope=data["scope"],
            output_mode=data["output_mode"],
            topic=data.get("topic"),
            filters=filters,
            clear=data.get("clear", []),
            sort=data.get("sort"),
            aggregate_by=data.get("aggregate_by"),
            top_n=data.get("top_n"),
            compare_entities=data.get("compare_entities"),
            needs_clarification=data.get("needs_clarification", False),
            clarification_question=data.get("clarification_question")
        )


# ============================================================================
# STEP 4: EXECUTION
# ============================================================================

class SearchExecutor:
    """Bước 4 - Thực thi search/aggregation."""

    def __init__(self, es: Elasticsearch):
        self.es = es

    def merge_state(
        self,
        analysis: IntentAnalysis,
        session: Optional[Dict]
    ) -> Tuple[Dict[str, Any], str]:
        """Gộp filters từ session + analysis, normalize location names to codes."""
        if analysis.scope == "new" or not session:
            filters = analysis.filters
        else:
            # Continuation: merge
            merged = dict(session.get("filters", {}))
            for k, v in analysis.filters.items():
                if v is not None:
                    merged[k] = v
            # Clear theo yêu cầu
            for k in analysis.clear:
                merged.pop(k, None)
            filters = merged

        # Normalize location names → codes
        if "location" in filters and "include" in filters["location"]:
            names = filters["location"]["include"]
            codes = []
            for name in names:
                # If already a code (2-digit), keep it
                if isinstance(name, str) and name.isdigit() and len(name) <= 3:
                    codes.append(name)
                else:
                    # Map name → code
                    code = LocationService.get_province_code(name)
                    if code:
                        codes.append(code)
            filters["location"]["include"] = codes

        topic = analysis.topic if analysis.scope == "new" else (analysis.topic or session.get("topic", ""))

        return filters, topic

    def choose_method(self, analysis: IntentAnalysis, code: Optional[str], topic: str) -> str:
        """Chọn method search (code, không LLM)."""
        if code:
            return "by_code"
        if not topic:
            return "filter_only"
        return "hybrid"

    def search_by_code(self, code: str) -> List[Dict]:
        """Search by bid code. bidNo là text + sub-field keyword → term phải dùng .keyword."""
        result = self.es.search(
            index=settings.ELASTICSEARCH_INDEX,
            body={
                "query": {"term": {"bidNo.keyword": code}},
                "size": 1
            }
        )
        # Kèm _id để session lưu được focus_id cho câu tham chiếu lượt sau.
        docs = []
        for hit in result["hits"]["hits"]:
            d = hit["_source"]
            d["_id"] = hit["_id"]
            docs.append(d)
        return docs

    def search_filter_only(
        self,
        filters: Dict[str, Any],
        sort: Optional[str],
        size: int = 10
    ) -> Tuple[List[Dict], int]:
        """Search chỉ với filter, không có topic."""
        fc = self._build_filter_clauses(filters)
        bool_query = {}
        if fc["must"]:
            bool_query["filter"] = fc["must"]
        if fc["must_not"]:
            bool_query["must_not"] = fc["must_not"]

        query_body = {
            "query": {"bool": bool_query} if bool_query else {"match_all": {}},
            "size": size,
            "track_total_hits": True
        }

        # Sort
        if sort == "newest":
            query_body["sort"] = [{"publicDate": {"order": "desc", "missing": "_last"}}]
        elif sort == "deadline_asc":
            query_body["sort"] = [{"bidCloseDate": {"order": "asc", "missing": "_last"}}, {"publicDate": {"order": "desc"}}]
        elif sort == "price_desc":
            query_body["sort"] = [{"bidPrice": {"order": "desc", "missing": "_last"}}, {"publicDate": {"order": "desc"}}]

        result = self.es.search(index=settings.ELASTICSEARCH_INDEX, body=query_body)

        bids = [hit["_source"] for hit in result["hits"]["hits"]]
        total = result["hits"]["total"]["value"]

        return bids, total

    SORT_FIELDS = {
        "price_desc": [{"bidPrice": {"order": "desc", "missing": "_last"}}, {"publicDate": {"order": "desc"}}],
        "price_asc": [{"bidPrice": {"order": "asc", "missing": "_last"}}, {"publicDate": {"order": "desc"}}],
        "newest": [{"publicDate": {"order": "desc", "missing": "_last"}}],
        "deadline_asc": [{"bidCloseDate": {"order": "asc", "missing": "_last"}}, {"publicDate": {"order": "desc"}}],
    }

    def search_sorted(
        self,
        topic: str,
        filters: Dict[str, Any],
        sort: str,
        size: int = 10,
    ) -> Tuple[List[Dict], int]:
        """
        Topic + sort tường minh: BM25 lọc theo topic, ES sắp xếp theo field.
        Không RRF/rerank vì user đã nói rõ thứ tự muốn ("đắt nhất" = giá giảm).
        """
        must = []
        if topic:
            must.append({
                "multi_match": {
                    "query": topic,
                    "fields": ["search_text^3", "bidName^2", "procuringEntityName"],
                    "fuzziness": "AUTO",
                    "prefix_length": 2,
                }
            })

        fc = self._build_filter_clauses(filters)
        bool_query = {}
        if must:
            bool_query["must"] = must
        if fc["must"]:
            bool_query["filter"] = fc["must"]
        if fc["must_not"]:
            bool_query["must_not"] = fc["must_not"]

        body = {
            "query": {"bool": bool_query} if bool_query else {"match_all": {}},
            "size": size,
            "track_total_hits": True,
        }
        if s := self.SORT_FIELDS.get(sort):
            body["sort"] = s

        result = self.es.search(index=settings.ELASTICSEARCH_INDEX, body=body)
        docs = []
        for hit in result["hits"]["hits"]:
            d = hit["_source"]
            d["_id"] = hit["_id"]
            d["_score"] = hit.get("_score") or 0
            docs.append(d)
        return docs, result["hits"]["total"]["value"]

    def search_hybrid(
        self,
        topic: str,
        filters: Dict[str, Any],
        k: int = 40
    ) -> Tuple[List[str], Dict[str, float], int, Dict[str, Any]]:
        """Hybrid search: BM25 + vector parallel, trả ranked doc IDs + scores + total_matched + branch_info."""
        import asyncio
        from concurrent.futures import ThreadPoolExecutor

        fc = self._build_filter_clauses(filters)

        # BM25 query - loại function words, thêm minimum_should_match
        FUNCTION_WORDS = {"các", "của", "cho", "và", "trong", "tại", "về", "với", "được", "có", "là", "để", "từ", "theo", "đến", "bởi", "như", "hay", "hoặc", "thì", "khi", "nếu", "mà", "đã", "sẽ", "đang", "giữa", "khu", "vực"}
        clean_topic = " ".join(w for w in topic.split() if w.lower() not in FUNCTION_WORDS)

        bm25_bool = {
            "must": {
                "multi_match": {
                    "query": clean_topic or topic,  # fallback nếu toàn function words
                    "fields": ["search_text^3", "bidName^2", "procuringEntityName"],
                    "fuzziness": "AUTO",
                    "prefix_length": 2,
                    "minimum_should_match": "60%"
                }
            }
        }
        # Wrap all filters in single bool
        if fc["must"] or fc["must_not"]:
            filter_bool = {}
            if fc["must"]:
                filter_bool["must"] = fc["must"]
            if fc["must_not"]:
                filter_bool["must_not"] = fc["must_not"]
            bm25_bool["filter"] = {"bool": filter_bool}

        bm25_query = {
            "query": {"bool": bm25_bool},
            "size": k,
            "track_total_hits": True
        }

        # Debug logging
        import json

        # Vector query
        def run_bm25():
            return self.es.search(index=settings.ELASTICSEARCH_INDEX, body=bm25_query)

        def run_vector():
            try:
                from app.services.embedding import EmbeddingService
                query_vector = EmbeddingService.embed(topic)
                knn_clause = {
                    "field": "embedding",
                    "query_vector": query_vector,
                    "k": k,
                    "num_candidates": max(k * 10, 100)
                }
                if fc["must"] or fc["must_not"]:
                    knn_filter_bool = {}
                    if fc["must"]:
                        knn_filter_bool["must"] = fc["must"]
                    if fc["must_not"]:
                        knn_filter_bool["must_not"] = fc["must_not"]
                    knn_clause["filter"] = {"bool": knn_filter_bool}

                return self.es.search(
                    index=settings.ELASTICSEARCH_INDEX,
                    body={"knn": knn_clause, "size": k, "track_total_hits": True}
                )
            except Exception as e:
                logger.error(f"Vector search failed: {e}", exc_info=True)
                return None

        # Run parallel
        with ThreadPoolExecutor(max_workers=2) as executor:
            bm25_future = executor.submit(run_bm25)
            vector_future = executor.submit(run_vector)

            bm25_result = bm25_future.result()
            vector_result = vector_future.result()

        bm25_ids = [hit["_id"] for hit in bm25_result["hits"]["hits"]]
        bm25_scores = {hit["_id"]: hit["_score"] for hit in bm25_result["hits"]["hits"]}
        total_matched = bm25_result["hits"]["total"]["value"]

        vector_ids = []
        vector_scores = {}
        vector_error = None
        if vector_result:
            vector_ids = [hit["_id"] for hit in vector_result.get("hits", {}).get("hits", [])]
            vector_scores = {hit["_id"]: hit["_score"] for hit in vector_result.get("hits", {}).get("hits", [])}
            vector_total = vector_result.get("hits", {}).get("total", {}).get("value", 0)
            total_matched = max(total_matched, vector_total)
        else:
            vector_error = "vector_failed"

        # RRF
        merged_ids, rrf_scores = self._rrf(bm25_ids, vector_ids, k=60)

        # Branch info: thứ hạng từng nhánh + điểm RRF
        branch_info = {
            "bm25_count": len(bm25_ids),
            "vector_count": len(vector_ids),
            "vector_status": "ok" if vector_ids else ("degraded" if vector_error else "empty"),
            "bm25_ranks": {doc_id: rank for rank, doc_id in enumerate(bm25_ids, 1)},
            "vector_ranks": {doc_id: rank for rank, doc_id in enumerate(vector_ids, 1)},
            "bm25_scores": bm25_scores,
            "vector_scores": vector_scores,
            "rrf_scores": rrf_scores,
        }

        return merged_ids[:50], rrf_scores, total_matched, branch_info

    def _rrf(
        self,
        bm25_ids: List[str],
        vector_ids: List[str],
        k: int = 60
    ) -> Tuple[List[str], Dict[str, float]]:
        """Reciprocal Rank Fusion."""
        scores = {}

        for rank, doc_id in enumerate(bm25_ids, 1):
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank)

        for rank, doc_id in enumerate(vector_ids, 1):
            scores[doc_id] = scores.get(doc_id, 0) + 1 / (k + rank)

        # Sort by score desc
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)

        return sorted_ids, scores

    def _build_filter_clauses(self, filters: Dict[str, Any]) -> Dict[str, List[Dict]]:
        """Build ES filter clauses, returns {must: [...], must_not: [...]}."""
        must = []
        must_not = []

        # Location (locations array, not nested)
        if "location" in filters and "include" in filters["location"]:
            codes = filters["location"]["include"]
            if codes:
                must.append({"terms": {"locations.provCode": codes}})

        # Year (use bidCloseDate instead of publishedDate which is always None)
        if "year" in filters and filters["year"]:
            year = filters["year"]
            must.append({
                "range": {
                    "bidCloseDate": {
                        "gte": f"{year}-01-01",
                        "lte": f"{year}-12-31"
                    }
                }
            })

        # Price. Index chỉ có bidPrice, không có bidValue -> range trên bidValue khớp 0 doc.
        if "price_min" in filters and filters["price_min"]:
            must.append({"range": {"bidPrice": {"gte": filters["price_min"]}}})

        if "price_max" in filters and filters["price_max"]:
            must.append({"range": {"bidPrice": {"lte": filters["price_max"]}}})

        # Status: open = chưa tới hạn đóng, closed = đã qua hạn
        status = filters.get("status")
        if status in ("open", "closed"):
            today = datetime.now().strftime("%Y-%m-%d")
            op = "gte" if status == "open" else "lt"
            must.append({"range": {"bidCloseDate": {op: today}}})

        # Category: investField
        if "category" in filters and filters["category"]:
            must.append({"term": {"investField.keyword": filters["category"]}})

        if "category_exclude" in filters:
            for cat in filters["category_exclude"]:
                must_not.append({"term": {"investField.keyword": cat}})

        return {"must": must, "must_not": must_not}


# ============================================================================
# MAIN SERVICE
# ============================================================================

class SearchServiceV4:
    """Service chính V4 - orchestrate 8 bước."""

    def __init__(self):
        # Setup Elasticsearch with verify_certs=False
        self.es = Elasticsearch(
            [settings.ELASTICSEARCH_URL],
            basic_auth=(settings.ELASTICSEARCH_USER, settings.ELASTICSEARCH_PASSWORD),
            verify_certs=False,
            ssl_show_warn=False
        )

        # Setup LLM client based on provider
        if settings.LLM_PROVIDER == "deepseek":
            from openai import AsyncOpenAI
            self.llm_client = AsyncOpenAI(
                api_key=settings.DEEPSEEK_API_KEY,
                base_url=settings.DEEPSEEK_ENDPOINT
            )
        elif settings.LLM_PROVIDER == "anthropic":
            from anthropic import AsyncAnthropic
            self.llm_client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        else:
            from openai import AsyncOpenAI
            self.llm_client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

        self.location = LocationService()
        self.analyzer = IntentAnalyzer(self.llm_client, self.location)
        self.executor = SearchExecutor(self.es)

        # Warm-up embedding model
        from app.services.embedding import EmbeddingService
        EmbeddingService.embed("warm-up")

    async def search(
        self,
        query: str,
        session_id: str,
        session: Optional[Dict] = None
    ) -> SearchResult:
        """Entry point - full 8-step flow."""
        start = time.time()
        timings = {}  # ponytail: profile timing cho từng bước

        # STEP 1: Fast path
        t1 = time.time()
        bid_code = FastPath.extract_bid_code(query)
        if bid_code:
            bids = self.executor.search_by_code(bid_code)
            timings["fastpath"] = (time.time() - t1) * 1000
            logger.info(f"[V4] FastPath: {timings['fastpath']:.0f}ms")
            # Tra 1 mã -> gói đó là focus, để "gói đó đóng thầu khi nào?" lượt sau
            # trỏ đúng vào nó.
            if session is not None and bids:
                ids = [b["_id"] for b in bids if b.get("_id")]
                session.update({"ranked_ids": ids, "focus_id": ids[0] if ids else None,
                                "offset": len(ids)})
            return SearchResult(
                bids=bids,
                total=len(bids),
                took_ms=(time.time() - start) * 1000,
                filters_applied={"bid_code": bid_code},
                relaxed_filters=[],
                clarification=None,
                aggregation=None,
                session_id=session_id,
                method="by_code",
                fast_path="bid_code",
                timings=timings,
                intent_source="rule",
                scope="new",
                no_new_search=True,
                focus_rank=1 if bids else None,
                session_state=dict(session) if session is not None else None
            )

        if FastPath.is_casual(query):
            timings["fastpath"] = (time.time() - t1) * 1000
            logger.info(f"[V4] Casual: {timings['fastpath']:.0f}ms")
            return SearchResult(
                bids=[],
                total=0,
                took_ms=(time.time() - start) * 1000,
                filters_applied={},
                relaxed_filters=[],
                clarification=None,
                aggregation=None,
                session_id=session_id,
                method="none",
                fast_path="casual",
                timings=timings,
                intent_source="rule",
                scope="new",
                no_new_search=True,
                session_state=dict(session) if session is not None else None
            )
        timings["fastpath"] = (time.time() - t1) * 1000

        # STEP 2: Pagination
        t2 = time.time()
        if PaginationHandler.is_pagination(query, session):
            limit = PaginationHandler.extract_limit(query)
            offset = session.get("offset", 0)
            ranked_ids = session.get("ranked_ids", [])

            next_ids = ranked_ids[offset:offset + limit]
            bids = self._fetch_by_ids(next_ids)
            session["offset"] = offset + limit

            timings["pagination"] = (time.time() - t2) * 1000
            logger.info(f"[V4] Pagination: {timings['pagination']:.0f}ms")
            return SearchResult(
                bids=bids,
                total=len(ranked_ids),
                took_ms=(time.time() - start) * 1000,
                filters_applied=session.get("filters", {}),
                relaxed_filters=[],
                clarification=None,
                aggregation=None,
                session_id=session_id,
                method="none",
                fast_path="pagination",
                timings=timings,
                intent_source="rule",
                scope="continuation",
                no_new_search=True,
                session_state=dict(session) if session is not None else None
            )
        timings["pagination"] = (time.time() - t2) * 1000

        # STEP 2b: Câu tham chiếu ("gói đó", "gói thứ 2") -> tái dùng docs lượt
        # trước, KHÔNG search lại. Tiết kiệm cả LLM lẫn ES, và panel docs giữ
        # đúng gói đang nói tới thay vì 10 gói lạ.
        ref = self._resolve_reference(query, session)
        if ref is not None:
            timings["reference"] = (time.time() - t2) * 1000
            logger.info(f"[V4] Reference: {len(ref)} doc, {timings['reference']:.0f}ms")
            # "gói thứ N" -> N là thứ tự trong danh sách đã hiển thị (1-based).
            ref_idx = rule_intent.detect_reference(query)
            ref_rank = None
            if ref_idx is not None and ref_idx > 0:
                ref_rank = ref_idx
            elif ref_idx == 0 and len(ref) == 1:
                ref_rank = 1
            return SearchResult(
                bids=ref,
                total=len(ref),
                took_ms=(time.time() - start) * 1000,
                filters_applied=session.get("filters", {}),
                relaxed_filters=[],
                clarification=None,
                aggregation=None,
                session_id=session_id,
                method="none",
                fast_path="reference",
                timings=timings,
                intent_source="rule",
                scope="continuation",
                no_new_search=True,
                focus_rank=ref_rank,
                session_state=dict(session) if session is not None else None
            )

        # STEP 2c: Conflict detection - check TRƯỚC khi intent analysis chọn 1 category
        conflict_clarification = self._detect_category_conflict(query)
        if conflict_clarification:
            return SearchResult(
                bids=[],
                total=0,
                took_ms=(time.time() - start) * 1000,
                filters_applied={},
                relaxed_filters=[],
                clarification=conflict_clarification,
                aggregation=None,
                session_id=session_id,
                method="none",
                fast_path="conflict",
                timings=timings,
                intent_source="rule",
                scope="search",
                no_new_search=False,
                focus_rank=None,
                session_state=dict(session) if session is not None else None
            )

        # STEP 3: Phân tích intent. Luật đi trước (khỏi gọi LLM khi đủ), LLM chỉ
        # cho câu có phủ định/so sánh/thống kê/thời gian tương đối.
        # Timeout 4s: model mới đo p95=2.3s, quá 4s thì hạ cấp sang luật ngay
        # thay vì bắt user chờ 15s.
        t3 = time.time()
        today = datetime.now().strftime("%Y-%m-%d")
        analysis = await self.analyzer.analyze(query, session, today, timeout_ms=4000)
        timings["llm_analysis"] = (time.time() - t3) * 1000

        if analysis.fallback_to_v3:
            # V3 fallback (placeholder)
            pass

        # STEP 4: Execution
        t4 = time.time()
        merged_filters, topic = self.executor.merge_state(analysis, session)
        method = self.executor.choose_method(analysis, bid_code, topic)

        # Sort tường minh ("đắt nhất", "mới nhất") thì rerank theo relevance là sai
        # ý user -> đi filter_only + sort của ES, kể cả khi có topic.
        if analysis.sort and method == "hybrid":
            method = "filter_sorted"

        scores_map = {}  # Init để tránh undefined khi không vào hybrid path
        if method == "filter_only":
            bids, total = self.executor.search_filter_only(
                merged_filters,
                analysis.sort
            )
            ranked_ids = []
            timings["search"] = (time.time() - t4) * 1000

        elif method == "filter_sorted":
            bids, total = self.executor.search_sorted(
                topic, merged_filters, analysis.sort
            )
            ranked_ids = [b["_id"] for b in bids if b.get("_id")]
            timings["search"] = (time.time() - t4) * 1000

        elif method == "hybrid":
            ranked_ids, scores, total, branch_info = self.executor.search_hybrid(topic, merged_filters)
            scores_map = scores
            timings["search"] = (time.time() - t4) * 1000
            timings["branch_info"] = branch_info

            # STEP 5: Conditional rerank
            t5 = time.time()
            final_scores = None  # Track xem có rerank không
            if total > 5 and scores_map:
                now = datetime.now()
                docs_for_rerank = self._fetch_by_ids(ranked_ids[:50])
                doc_map = {d["_id"]: d for d in docs_for_rerank}

                final_scores = {}
                for doc_id in ranked_ids[:50]:
                    if doc_id not in doc_map:
                        continue

                    doc = doc_map[doc_id]
                    base_score = scores_map.get(doc_id, 0)

                    recency_boost = 0
                    if doc.get("bidCloseDate"):
                        try:
                            close_date = datetime.fromisoformat(doc["bidCloseDate"].replace("Z", "+00:00"))
                            days_until = (close_date - now).days
                            if 0 < days_until <= 30:
                                recency_boost = 0.2 * (1 - days_until / 30)
                        except:
                            pass

                    value_boost = 0
                    bid_value = doc.get("bidPrice")
                    if bid_value and bid_value > 0:
                        value_boost = min(0.1, (bid_value / 1_000_000_000) * 0.05)

                    final_scores[doc_id] = base_score * (1 + recency_boost + value_boost)

                ranked_ids = sorted(final_scores.keys(), key=lambda x: final_scores[x], reverse=True)
                if final_scores:
                    max_score = max(final_scores.values())
                    threshold = max_score * 0.3
                    ranked_ids = [doc_id for doc_id in ranked_ids if final_scores.get(doc_id, 0) >= threshold]

                timings["rerank"] = (time.time() - t5) * 1000
            else:
                timings["rerank"] = 0

            # Deduplicate theo bidCode trước khi cắt top 10
            t6 = time.time()
            all_docs = self._fetch_by_ids(ranked_ids[:50])

            # Map RRF scores vào docs (ES trả về _score=0 khi fetch by IDs)
            # Dùng final_scores nếu đã rerank, không thì dùng scores_map gốc
            score_source = final_scores if final_scores is not None else scores_map
            for doc in all_docs:
                doc_id = str(doc.get("_id") or doc.get("mongo_id"))
                rrf_score = score_source.get(doc_id, 0.0)
                doc["_score"] = rrf_score
                doc["rrf_score"] = rrf_score
                doc["score"] = rrf_score

            seen_codes = set()
            unique_bids = []
            for doc in all_docs:
                code = doc.get("bidCode")
                if code and code not in seen_codes:
                    seen_codes.add(code)
                    unique_bids.append(doc)
                elif not code:
                    unique_bids.append(doc)
                if len(unique_bids) >= 10:
                    break
            bids = unique_bids[:10]

            # ponytail: Debug print, xóa sau khi fix
            if bids:
                print(f"[DEBUG] First bid before return: _score={bids[0].get('_score')}, rrf_score={bids[0].get('rrf_score')}, score={bids[0].get('score')}, mongo_id={bids[0].get('mongo_id')}")

            timings["fetch_final"] = (time.time() - t6) * 1000

        else:
            bids, total = [], 0
            ranked_ids = []
            scores_map = {}

        # STEP 6: Fallback / Clarification - auto-relax filters
        clarification = None
        relaxed_filters = []
        if total == 0 and method != "by_code":
            # Try relaxing filters in priority order
            relax_order = ["price_min", "price_max", "year", "location"]
            for filter_key in relax_order:
                if filter_key in ["price_min", "price_max"]:
                    if merged_filters.get("price_min") or merged_filters.get("price_max"):
                        # Retry without price filter
                        relaxed = {k: v for k, v in merged_filters.items() if k not in ["price_min", "price_max"]}
                        if topic:
                            ranked_ids, scores, total_matched, _ = self.executor.search_hybrid(topic, relaxed)
                            if len(ranked_ids) > 0:
                                bids = self._fetch_by_ids(ranked_ids[:10])
                                total = total_matched
                                relaxed_filters.append("price")
                                clarification = f"Không tìm thấy thầu với giá yêu cầu. Đã bỏ lọc giá → tìm được {total} thầu."
                                break
                elif filter_key == "year" and merged_filters.get("year"):
                    # Retry without year
                    relaxed = {k: v for k, v in merged_filters.items() if k != "year"}
                    total_matched = 0
                    if topic:
                        ranked_ids, scores, total_matched, _ = self.executor.search_hybrid(topic, relaxed)
                    else:
                        bids, total_new = self.executor.search_filter_only(relaxed, analysis.sort)
                        total = total_new
                        ranked_ids = []
                    if (topic and len(ranked_ids) > 0) or (not topic and total > 0):
                        if topic:
                            bids = self._fetch_by_ids(ranked_ids[:10])
                            total = total_matched
                        relaxed_filters.append("year")
                        clarification = f"Không tìm thấy thầu năm {merged_filters['year']}. Đã bỏ lọc năm → tìm được {total} thầu."
                        break

            # If still zero, suggest keywords
            if total == 0:
                clarification = "Không tìm thấy thầu phù hợp. Thử từ khóa khác hoặc bỏ bớt điều kiện lọc?"

        # STEP 7: Aggregations & Response generation
        response_text = None
        aggregation = None

        if analysis.output_mode == "aggregate" and total > 0:
            # Aggregations: location, year, price range
            try:
                fc = self.executor._build_filter_clauses(merged_filters)
                agg_bool = {}
                if fc["must"]:
                    agg_bool["filter"] = fc["must"]
                if fc["must_not"]:
                    agg_bool["must_not"] = fc["must_not"]

                agg_query = {
                    "query": {"bool": agg_bool} if agg_bool else {"match_all": {}},
                    "size": 0,
                    "aggs": {
                        "by_location": {
                            "terms": {"field": "locations.provName.keyword", "size": 10}
                        },
                        "by_year": {
                            "date_histogram": {
                                "field": "bidCloseDate",
                                "calendar_interval": "year",
                                "format": "yyyy"
                            }
                        },
                        "price_stats": {
                            "stats": {"field": "bidPrice"}
                        }
                    }
                }

                agg_result = self.es.search(index=settings.ELASTICSEARCH_INDEX, body=agg_query)
                aggs = agg_result.get("aggregations", {})

                aggregation = {
                    "total": total,
                    "by_location": {
                        b["key"]: b["doc_count"]
                        for b in aggs.get("by_location", {}).get("buckets", [])[:5]
                    },
                    "by_year": {
                        b["key_as_string"]: b["doc_count"]
                        for b in aggs.get("by_year", {}).get("buckets", [])
                    },
                    "price_range": aggs.get("price_stats", {})
                }

                top_loc = list(aggregation["by_location"].keys())[0] if aggregation["by_location"] else "N/A"
                response_text = f"Tìm được {total} thầu. Nhiều nhất tại: {top_loc}."

            except Exception as e:
                logger.warning(f"Aggregation failed: {e}")
                response_text = f"Tìm được {total} thầu."

        elif analysis.output_mode == "compare" and total > 0:
            response_text = f"Tìm được {total} thầu để so sánh."

        elif analysis.output_mode == "chat":
            if total > 0:
                response_text = "Tìm được một số thầu. Bạn muốn biết gì?"
            else:
                response_text = clarification or "Chưa tìm thấy thầu nào."

        # STEP 8: Session update and logging
        if session is not None:
            ids = ranked_ids[:50] or [b["_id"] for b in bids if b.get("_id")]
            session.update({
                "filters": merged_filters,
                "topic": topic,
                "ranked_ids": ids,
                # Đúng 1 kết quả -> gói đó thành focus cho câu "gói đó ..." lượt sau
                "focus_id": ids[0] if len(ids) == 1 else None,
                "offset": 10,
                "total_matched": total,
                "output_mode": analysis.output_mode
            })

        took_ms = int((time.time() - start) * 1000)

        # Log timing breakdown
        print(
            f"[V4] {session_id}: {took_ms}ms total | "
            f"LLM: {timings.get('llm_analysis', 0):.0f}ms | "
            f"Search: {timings.get('search', 0):.0f}ms | "
            f"Rerank: {timings.get('rerank', 0):.0f}ms | "
            f"Fetch: {timings.get('fetch_final', 0):.0f}ms | "
            f"method={method} | total={total} | bids={len(bids)}"
        )

        # Hạ cấp trung thực: LLM chết + câu có ý luật không hiểu -> nói thẳng ra,
        # không trả kết quả thiếu điều kiện một cách im lặng.
        if analysis.unapplied:
            warn = (
                f"⚠️ Chưa áp dụng được: {', '.join(analysis.unapplied)}. "
                "Bộ phân tích câu hỏi đang lỗi, kết quả có thể thiếu điều kiện này. "
                "Bạn thử lại hoặc diễn đạt rõ hơn."
            )
            clarification = f"{clarification}\n\n{warn}" if clarification else warn

        return SearchResult(
            bids=bids,
            total=total,
            took_ms=took_ms,
            filters_applied=merged_filters,
            relaxed_filters=relaxed_filters,
            clarification=clarification or response_text,
            aggregation=aggregation,
            session_id=session_id,
            method=method,
            fast_path=None,
            timings=timings,
            degraded=bool(analysis.unapplied),
            unapplied=list(analysis.unapplied),
            intent_source=analysis.source,
            scope=analysis.scope,
            no_new_search=False,
            focus_rank=None,
            session_state=dict(session) if session is not None else None,
            _debug_intent={
                "scope": analysis.scope,
                "output_mode": analysis.output_mode,
                "topic": topic,
                "filters": analysis.filters,
                "method": method,
                "llm_called": analysis.llm_called,
                "sort": analysis.sort,
                "clear": analysis.clear
            }
        )

    def _detect_category_conflict(self, query: str) -> Optional[str]:
        """
        Phát hiện conflict: query chứa nhiều category keywords khác nhau.

        Returns:
            Clarification message nếu có conflict, None nếu không.
        """
        q = query.lower()

        # Category keywords từ rule_intent
        categories = {
            "HH": ["hàng hóa", "mua sắm", "thiết bị", "máy móc", "vật tư"],
            "XL": ["xây lắp", "xây dựng", "thi công"],
            "TV": ["tư vấn", "thiết kế", "giám sát"]
        }

        matched = []
        for cat, keywords in categories.items():
            if any(kw in q for kw in keywords):
                matched.append(cat)

        # Có 2+ categories → conflict
        if len(matched) >= 2:
            cat_names = {"HH": "hàng hóa", "XL": "xây lắp", "TV": "tư vấn"}
            names = " và ".join(cat_names[c] for c in matched)
            return f"Bạn muốn tìm gói thầu {names}? Vui lòng chọn rõ một loại."

        return None

    def _resolve_reference(self, query: str, session: Optional[Dict]) -> Optional[List[Dict]]:
        """
        Câu tham chiếu gói đã nói trước đó -> trả docs từ session.

        Returns:
            None nếu không phải câu tham chiếu (hoặc session chưa có gì).
            List docs (1 gói với tham chiếu cụ thể, cả danh sách với "trong đó").
        """
        if not session:
            return None

        idx = rule_intent.detect_reference(query)
        if idx is None:
            return None

        ranked_ids = session.get("ranked_ids") or []
        focus = session.get("focus_id")
        if not ranked_ids and not focus:
            return None

        # "gói đó"/"nó" -> gói đang focus; 1 kết quả duy nhất cũng là focus
        if idx == 0:
            target = focus or (ranked_ids[0] if len(ranked_ids) == 1 else None)
            if not target:
                return None  # nhiều gói, không rõ gói nào -> để search/LLM xử lý
            return self._fetch_by_ids([target])

        # "gói thứ N" / "gói cuối"
        if idx == -1:
            pos = len(ranked_ids) - 1
        else:
            pos = idx - 1
        if not (0 <= pos < len(ranked_ids)):
            return None
        return self._fetch_by_ids([ranked_ids[pos]])

    def _fetch_by_ids(self, doc_ids: List[str]) -> List[Dict]:
        """Fetch documents by IDs, include _id and mongo_id fields."""
        if not doc_ids:
            return []

        result = self.es.mget(
            index=settings.ELASTICSEARCH_INDEX,
            body={"ids": doc_ids}
        )

        docs = []
        for doc in result["docs"]:
            if doc.get("found"):
                d = doc["_source"]
                d["_id"] = doc["_id"]
                d["mongo_id"] = doc["_id"]  # Router expects mongo_id
                docs.append(d)
        return docs
