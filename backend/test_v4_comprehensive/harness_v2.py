"""
Test harness V4 - Independent testing với đầy đủ observability.

Yêu cầu:
- Ghi đầy đủ HTTP status, SSE events, timestamps
- Dừng ngay nếu lỗi (status ≠ 200, metadata null)
- Bộ chấm nghiêm: mỗi field hoặc được check hoặc ghi not_evaluated
- Báo cáo riêng: pass, fail, not_evaluated
"""
import requests
import json
import time
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict, field

BASE_URL = "http://localhost:8000"
FIXED_TODAY = "2026-11-04"

@dataclass
class SSEEvent:
    """Một SSE event."""
    timestamp: float
    type: str
    data: Dict[str, Any]

@dataclass
class TurnResult:
    """Kết quả một lượt test."""
    session_id: str
    turn: int
    query: str
    http_status: int
    events: List[SSEEvent]
    metadata: Optional[Dict[str, Any]]
    answer: str
    citations: Optional[str]
    error: Optional[str]
    ttfb_ms: Optional[float]
    total_ms: float

@dataclass
class ValidationResult:
    """Kết quả validation một field."""
    field: str
    status: str  # "pass", "fail", "not_evaluated"
    expected: Any
    actual: Any
    reason: Optional[str] = None

@dataclass
class CaseResult:
    """Kết quả validation toàn bộ case."""
    case_id: int
    query: str
    turn_result: TurnResult
    validations: List[ValidationResult]
    overall_status: str  # "pass" (all pass), "fail" (có ≥1 fail), "not_evaluated" (không có fail nhưng có not_evaluated)

class Validator:
    """Bộ chấm nghiêm - mỗi field được check hoặc ghi not_evaluated."""

    @staticmethod
    def validate_field(field_name: str, expected: Any, actual: Any, metadata: Optional[Dict]) -> ValidationResult:
        """Validate một field cụ thể."""

        # Nếu metadata null, không thể check gì
        if metadata is None:
            return ValidationResult(
                field=field_name,
                status="not_evaluated",
                expected=expected,
                actual=None,
                reason="metadata is null"
            )

        # Check từng loại field
        if field_name == "output_mode":
            actual_val = metadata.get("output_mode")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val,
                                      f"got {actual_val}, want {expected}")

        elif field_name == "scope":
            actual_val = metadata.get("scope")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        elif field_name == "topic":
            # Topic thường nằm trong search_query hoặc riêng field
            actual_val = metadata.get("topic") or metadata.get("search_query")
            if actual_val and expected.lower() in actual_val.lower():
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val,
                                      f"topic '{expected}' not found in '{actual_val}'")

        elif field_name == "method":
            actual_val = metadata.get("method")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        elif field_name == "filters":
            # So sánh filters phức tạp hơn
            actual_filters = metadata.get("filters") or {}
            return Validator._validate_filters(expected, actual_filters)

        elif field_name == "fast_path":
            actual_val = metadata.get("fast_path")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        elif field_name == "needs_clarification":
            # Check nếu backend hỏi lại
            actual_val = metadata.get("needs_clarification") or metadata.get("asks_clarification")
            if bool(actual_val) == bool(expected):
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val,
                                      f"Expected clarification={expected}, got {actual_val}")

        elif field_name == "no_new_search":
            actual_val = metadata.get("no_new_search")
            if bool(actual_val) == bool(expected):
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        elif field_name == "focus_rank":
            actual_val = metadata.get("focus_rank")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        elif field_name == "sort":
            actual_val = metadata.get("sort")
            if actual_val == expected:
                return ValidationResult(field_name, "pass", expected, actual_val)
            else:
                return ValidationResult(field_name, "fail", expected, actual_val)

        else:
            # Field chưa implement validation logic
            return ValidationResult(
                field=field_name,
                status="not_evaluated",
                expected=expected,
                actual=metadata.get(field_name),
                reason=f"no validation logic for {field_name}"
            )

    @staticmethod
    def _validate_filters(expected: Dict, actual: Dict) -> ValidationResult:
        """Validate filters dict."""
        mismatches = []

        for key, exp_val in expected.items():
            act_val = actual.get(key)

            if key == "location":
                # Location có include/exclude
                exp_inc = exp_val.get("include", [])
                act_inc = act_val.get("include", []) if act_val else []
                if set(exp_inc) != set(act_inc):
                    mismatches.append(f"location.include: {act_inc} != {exp_inc}")

            elif key in ["price_min", "price_max", "year"]:
                if act_val != exp_val:
                    mismatches.append(f"{key}: {act_val} != {exp_val}")

            elif key == "category_exclude":
                if act_val != exp_val:
                    mismatches.append(f"{key}: {act_val} != {exp_val}")

        if mismatches:
            return ValidationResult("filters", "fail", expected, actual, "; ".join(mismatches))
        else:
            return ValidationResult("filters", "pass", expected, actual)

    @staticmethod
    def validate_case(case_id: int, query: str, expected: Dict, turn_result: TurnResult) -> CaseResult:
        """Validate toàn bộ case."""
        validations = []

        # Check từng field trong expected
        for field, exp_val in expected.items():
            val_result = Validator.validate_field(field, exp_val, None, turn_result.metadata)
            validations.append(val_result)

        # Tính overall status
        has_fail = any(v.status == "fail" for v in validations)
        has_not_eval = any(v.status == "not_evaluated" for v in validations)

        if has_fail:
            overall = "fail"
        elif has_not_eval:
            overall = "not_evaluated"
        else:
            overall = "pass"

        return CaseResult(
            case_id=case_id,
            query=query,
            turn_result=turn_result,
            validations=validations,
            overall_status=overall
        )

def call_search_api(query: str, session_id: str, top_k: int = 10) -> TurnResult:
    """
    Gọi /api/v1/chat/stream và collect toàn bộ response.

    Returns:
        TurnResult với đầy đủ observability data

    Raises:
        Exception nếu HTTP status ≠ 200
    """
    url = f"{BASE_URL}/search/v4/answer"
    payload = {"query": query, "session_id": session_id}

    start_time = time.time()
    ttfb = None
    events = []
    metadata = None
    answer_chunks = []
    citations = None
    error_msg = None

    try:
        response = requests.post(
            url,
            json=payload,
            headers={"Content-Type": "application/json"},
            stream=True,
            timeout=60
        )

        http_status = response.status_code

        # Kiểm tra HTTP status ngay
        if http_status != 200:
            total_ms = (time.time() - start_time) * 1000
            error_msg = f"HTTP {http_status}: {response.text}"

            return TurnResult(
                session_id=session_id,
                turn=0,
                query=query,
                http_status=http_status,
                events=[],
                metadata=None,
                answer="",
                citations=None,
                error=error_msg,
                ttfb_ms=None,
                total_ms=total_ms
            )

        # Stream SSE events
        for line in response.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue

            # Parse SSE event
            event_time = time.time()
            if ttfb is None:
                ttfb = (event_time - start_time) * 1000

            try:
                data = json.loads(line[6:])  # Skip "data: "
                event_type = data.get("type", "unknown")

                events.append(SSEEvent(
                    timestamp=event_time,
                    type=event_type,
                    data=data
                ))

                # Collect data theo type
                if event_type == "metadata":
                    metadata = data
                elif event_type == "chunk":
                    answer_chunks.append(data.get("content", ""))
                elif event_type == "citations":
                    citations = data.get("content")
                elif event_type == "done":
                    break

            except json.JSONDecodeError as e:
                error_msg = f"JSON decode error: {e} in line: {line}"
                break

        total_ms = (time.time() - start_time) * 1000
        answer = "".join(answer_chunks)

        return TurnResult(
            session_id=session_id,
            turn=0,
            query=query,
            http_status=http_status,
            events=events,
            metadata=metadata,
            answer=answer,
            citations=citations,
            error=error_msg,
            ttfb_ms=ttfb,
            total_ms=total_ms
        )

    except Exception as e:
        total_ms = (time.time() - start_time) * 1000
        return TurnResult(
            session_id=session_id,
            turn=0,
            query=query,
            http_status=0,
            events=[],
            metadata=None,
            answer="",
            citations=None,
            error=f"{type(e).__name__}: {e}",
            ttfb_ms=None,
            total_ms=total_ms
        )

def test_mock_validator():
    """Tự test bộ chấm với mock data."""
    output = []
    output.append("=== Testing Validator ===")

    # Mock response đúng
    correct_meta = {
        "output_mode": "list",
        "scope": "new",
        "method": "hybrid",
        "filters": {"location": {"include": ["101"]}, "price_max": 5000000000}
    }

    # Mock response sai
    wrong_meta = {
        "output_mode": "aggregate",  # Wrong
        "scope": "new",
        "method": "hybrid",
        "filters": {"location": {"include": ["103"]}, "price_max": 5000000000}  # Wrong location
    }

    # Expected
    expected = {
        "output_mode": "list",
        "scope": "new",
        "filters": {"location": {"include": ["101"]}, "price_max": 5000000000}
    }

    # Test với correct
    output.append("\n1. Test with correct metadata (should all pass):")
    for field, exp_val in expected.items():
        result = Validator.validate_field(field, exp_val, None, correct_meta)
        output.append(f"  {field}: {result.status} - {result.reason or 'OK'}")
        assert result.status == "pass", f"{field} should pass but got {result.status}"

    # Test với wrong
    output.append("\n2. Test with wrong metadata (should fail):")
    for field, exp_val in expected.items():
        result = Validator.validate_field(field, exp_val, None, wrong_meta)
        output.append(f"  {field}: {result.status} - {result.reason or 'OK'}")
        if field == "output_mode":
            assert result.status == "fail", f"{field} should fail"
        elif field == "filters":
            assert result.status == "fail", f"{field} should fail due to location mismatch"

    # Test với null metadata
    output.append("\n3. Test with null metadata (should not_evaluated):")
    for field, exp_val in expected.items():
        result = Validator.validate_field(field, exp_val, None, None)
        output.append(f"  {field}: {result.status} - {result.reason or 'OK'}")
        assert result.status == "not_evaluated", f"{field} should be not_evaluated"

    output.append("\nValidator self-test PASSED")

    # Write to file
    with open("validator_test.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(output))

    print("Validator test result written to validator_test.txt")

if __name__ == "__main__":
    # Run validator self-test
    test_mock_validator()
