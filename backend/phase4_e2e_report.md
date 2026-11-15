# Phase 4 Pilot E2E Report

- Base URL: `http://127.0.0.1:8000`
- Passed: **11/11 (100.0%)**
- Generated: `2026-11-15T18:24:43+0700`

| Case | Category | Result | Duration |
|---|---|---:|---:|
| `health` | api | **PASS** | 51.8 ms |
| `search_contract` | api | **PASS** | 361.9 ms |
| `search_filter_grounding` | grounding | **PASS** | 132.1 ms |
| `sse_contract` | sse | **PASS** | 8292.6 ms |
| `sse_unicode` | sse | **PASS** | 8138.3 ms |
| `casual_stream` | answer | **PASS** | 4131.4 ms |
| `reference_flow` | session | **PASS** | 8258.3 ms |
| `pagination_flow` | session | **PASS** | 16295.8 ms |
| `session_isolation` | session | **PASS** | 431.1 ms |
| `empty_and_special_input` | api | **PASS** | 817.7 ms |
| `prompt_injection_shape` | security | **PASS** | 8089.2 ms |

## Details

```json
[
  {
    "case_id": "health",
    "category": "api",
    "passed": true,
    "duration_ms": 51.8,
    "details": {
      "status": 200,
      "body": "{\"status\":\"ok\",\"elasticsearch\":true}"
    }
  },
  {
    "case_id": "search_contract",
    "category": "api",
    "passed": true,
    "duration_ms": 361.9,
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
    "duration_ms": 132.1,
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
    "duration_ms": 8292.6,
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
    "duration_ms": 8138.3,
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
    "duration_ms": 4131.4,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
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
    "duration_ms": 8258.3,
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
    "duration_ms": 16295.8,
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
    "duration_ms": 431.1,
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
    "duration_ms": 817.7,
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
    "duration_ms": 8089.2,
    "details": {
      "status": 200,
      "event_types": [
        "metadata",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "chunk",
        "citations",
        "done"
      ],
      "sensitive_token_seen": false
    }
  }
]
```
