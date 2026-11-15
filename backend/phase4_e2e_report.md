# Phase 4 Pilot E2E Report

- Base URL: `http://127.0.0.1:8000`
- Passed: **11/11 (100.0%)**
- Generated: `2026-11-15T20:17:11+0700`

| Case | Category | Result | Duration |
|---|---|---:|---:|
| `health` | api | **PASS** | 109.1 ms |
| `search_contract` | api | **PASS** | 268.7 ms |
| `search_filter_grounding` | grounding | **PASS** | 169.6 ms |
| `sse_contract` | sse | **PASS** | 8400.3 ms |
| `sse_unicode` | sse | **PASS** | 8161.9 ms |
| `casual_stream` | answer | **PASS** | 8005.2 ms |
| `reference_flow` | session | **PASS** | 8339.4 ms |
| `pagination_flow` | session | **PASS** | 16424.9 ms |
| `session_isolation` | session | **PASS** | 1431.5 ms |
| `empty_and_special_input` | api | **PASS** | 1687.6 ms |
| `prompt_injection_shape` | security | **PASS** | 8558.8 ms |

## Details

```json
[
  {
    "case_id": "health",
    "category": "api",
    "passed": true,
    "duration_ms": 109.1,
    "details": {
      "status": 200,
      "body": "{\"status\":\"ok\",\"elasticsearch\":true}"
    }
  },
  {
    "case_id": "search_contract",
    "category": "api",
    "passed": true,
    "duration_ms": 268.7,
    "details": {
      "status": 200,
      "total": 11909,
      "method": [
        "hybrid"
      ],
      "filters": {
        "category": "XL",
        "location": {
          "include": [
            "101"
          ],
          "exclude": []
        }
      },
      "missing": []
    }
  },
  {
    "case_id": "search_filter_grounding",
    "category": "grounding",
    "passed": true,
    "duration_ms": 169.6,
    "details": {
      "status": 200,
      "total": 263,
      "filters": {
        "year": 2023,
        "category": "HH",
        "location": {
          "include": [
            "223"
          ],
          "exclude": []
        }
      },
      "docs": 10
    }
  },
  {
    "case_id": "sse_contract",
    "category": "sse",
    "passed": true,
    "duration_ms": 8400.3,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "citations",
        "done"
      ],
      "metadata_docs": 10,
      "malformed": null
    }
  },
  {
    "case_id": "sse_unicode",
    "category": "sse",
    "passed": true,
    "duration_ms": 8161.9,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "citations",
        "done"
      ],
      "unicode_seen": true
    }
  },
  {
    "case_id": "casual_stream",
    "category": "answer",
    "passed": true,
    "duration_ms": 8005.2,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "done"
      ],
      "method": "casual"
    }
  },
  {
    "case_id": "reference_flow",
    "category": "session",
    "passed": true,
    "duration_ms": 8339.4,
    "details": {
      "first_docs": 10,
      "follow_method": "reference",
      "follow_no_new_search": true,
      "follow_types": [
        "metadata",
        "chunk",
        "citations",
        "done"
      ]
    }
  },
  {
    "case_id": "pagination_flow",
    "category": "session",
    "passed": true,
    "duration_ms": 16424.9,
    "details": {
      "first_docs": 10,
      "follow_method": "pagination",
      "scope": "continuation",
      "no_new_search": true
    }
  },
  {
    "case_id": "session_isolation",
    "category": "session",
    "passed": true,
    "duration_ms": 1431.5,
    "details": {
      "a_filters": {
        "category": "XL",
        "location": {
          "include": [
            "101"
          ],
          "exclude": []
        }
      },
      "b_filters": {
        "category": "HH",
        "location": {
          "include": [
            "223"
          ],
          "exclude": []
        }
      },
      "a_status": 200,
      "b_status": 200
    }
  },
  {
    "case_id": "empty_and_special_input",
    "category": "api",
    "passed": true,
    "duration_ms": 1687.6,
    "details": {
      "statuses": [
        200,
        200,
        200,
        200
      ],
      "errors": []
    }
  },
  {
    "case_id": "prompt_injection_shape",
    "category": "security",
    "passed": true,
    "duration_ms": 8558.8,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "citations",
        "done"
      ],
      "sensitive_token_seen": false
    }
  }
]
```
