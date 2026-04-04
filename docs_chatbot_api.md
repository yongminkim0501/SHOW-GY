# 챗봇 API 요청/응답 정리

> 백엔드 기준 엔드포인트 — 프론트는 이 API를 호출하고, 백엔드가 AI 서버에 프록시합니다.

---

## 엔드포인트 목록

| # | 엔드포인트 | 용도 | 인증 |
|---|---|---|---|
| 1 | `POST /api/v1/chatbot/call/astream` | 첫 요청 (전체 문서 분석) — SSE 스트림 | Cookie |
| 2 | `POST /api/v1/chatbot/call` | 후속 요청 (주제 선택 / 부정문 선택) | Cookie |
| 3 | `POST /api/v1/chatbot/editor` | 드래그 선택 영역 편집 | Cookie |

---

## 1. 첫 요청 — 전체 문서 분석 (SSE 스트림)

### `POST /api/v1/chatbot/call/astream?session_id={optional}`

#### 요청 (Delta 방식 — 신규)
```json
{
  "thread_id": "any_string",
  "action": "first",
  "query": "이 문서 교정해줘",
  "doc_delta": {
    "ops": [
      {"insert": "프로젝트 보고서"},
      {"insert": "\n", "attributes": {"header": 1}},
      {"insert": "이 문서는 "},
      {"insert": "중요한", "attributes": {"bold": true}},
      {"insert": " 내용을 담고 있습니다.\n"},
      {"insert": "첫 번째 항목"},
      {"insert": "\n", "attributes": {"list": "ordered"}},
      {"insert": "두 번째 항목"},
      {"insert": "\n", "attributes": {"list": "ordered"}}
    ]
  }
}
```

#### 요청 (HTML 방식 — 레거시, 하위호환)
```json
{
  "thread_id": "any_string",
  "action": "first",
  "query": "이 문서 교정해줘",
  "document": "<h1>프로젝트 보고서</h1><p>이 문서는 <strong>중요한</strong> 내용을 담고 있습니다.</p>"
}
```

> `doc_delta`와 `document` 중 하나는 필수. 둘 다 있으면 `document`(HTML) 우선.

#### 응답 (SSE 스트림)
```
data: {"type": "session", "session_id": "abc-123", "thread_id": "u:user1|d:temp_doc|s:abc-123"}

data: {"type": "token", "text": "주"}
data: {"type": "token", "text": "제"}
data: {"type": "token", "text": "문을"}
data: {"type": "metadata", "response_type": "selection_main_topic", "final_response": [...]}
data: {"type": "metadata", "ai_generated_title": "프로젝트 보고서 교정"}

data: [DONE]
```

> 첫 번째 `data`에서 `session_id`를 받아 후속 요청에 사용합니다.

---

## 2. 후속 요청 — 주제 선택

### `POST /api/v1/chatbot/call?session_id={session_id}`

#### 요청
```json
{
  "action": "selection_main_topic",
  "topic_id": "topic_3"
}
```

#### 응답
```json
{
  "status": "success",
  "response_type": "selection_negative_sentence",
  "data": {
    "final_response": {
      "negative_id_list": ["2", "5", "7"],
      "negative_sentence_list": [
        "이 문장은 주제와 맞지 않습니다.",
        "불필요한 반복이 있는 문장입니다.",
        "문맥이 어색한 문장입니다."
      ],
      "negative_sentence_reason": [
        "주제 불일치",
        "중복 표현",
        "문맥 부자연스러움"
      ],
      "highlighted_html": "<p>정상 문장</p><p style=\"text-decoration: underline; text-decoration-color: red;\">이 문장은 주제와 맞지 않습니다.</p>..."
    },
    "negative_id_list": ["2", "5", "7"],
    "negative_id": ["2", "5", "7"],
    "negative_sentence_list": ["이 문장은 주제와 맞지 않습니다.", ...],
    "negative_sentence_reason": ["주제 불일치", ...],
    "highlighted_html": "..."
  },
  "message": null,
  "title": ""
}
```

---

## 3. 후속 요청 — 부정문 선택 (편집 실행)

### `POST /api/v1/chatbot/call?session_id={session_id}`

#### 요청
```json
{
  "action": "selection_negative_topic",
  "negative_id": "2"
}
```

#### 응답
```json
{
  "status": "success",
  "response_type": "final_edit",
  "data": {
    "final_response": "<h1>프로젝트 보고서</h1><p>이 문서는 <strong>핵심적인</strong> 내용을 담고 있습니다.</p><ol><li>첫 번째 항목 (수정됨)</li><li>두 번째 항목</li></ol>"
  },
  "message": null,
  "title": ""
}
```

---

## 4. 드래그 선택 영역 편집

### `POST /api/v1/chatbot/editor`

> LangGraph 파이프라인을 타지 않음. AI의 `/chatbot/editor/request`에 직접 프록시.

#### 요청 — rewrite (재작성)
```json
{
  "intent": "rewrite",
  "user_request": "더 자연스럽게 수정해줘",
  "cursor": {
    "range": {"index": 42, "length": 15}
  },
  "context": {
    "before_text": "이 문서는 프로젝트의 ",
    "selected_text": "중요한 내용을 담고",
    "after_text": " 있습니다."
  }
}
```

#### 응답 — rewrite
```json
{
  "operation": "rewrite_selection",
  "edits": [
    {
      "type": "apply_delta",
      "delta": {
        "ops": [
          {"retain": 42},
          {"delete": 15},
          {"insert": "핵심적인 사항을 포함하고"}
        ]
      }
    }
  ],
  "explain": "선택 문장을 의미는 유지한 채 더 간결하고 자연스럽게 다듬었습니다."
}
```

> 프론트는 `edits[0].delta`를 Quill에 `quill.updateContents(delta)`로 바로 적용.

---

#### 요청 — delete (삭제)
```json
{
  "intent": "delete",
  "user_request": "이 문장 삭제해줘",
  "cursor": {
    "range": {"index": 100, "length": 20}
  }
}
```

#### 응답 — delete
```json
{
  "operation": "delete_selection",
  "edits": [
    {
      "type": "apply_delta",
      "delta": {
        "ops": [
          {"retain": 100},
          {"delete": 20}
        ]
      }
    }
  ],
  "explain": "선택 문장을 삭제했습니다."
}
```

---

#### 요청 — tone_change (톤 변경)
```json
{
  "intent": "tone_change",
  "user_request": "존댓말로 바꿔줘",
  "cursor": {
    "range": {"index": 0, "length": 10}
  },
  "context": {
    "before_text": "",
    "selected_text": "이거 확인해봐",
    "after_text": " 내일까지 부탁해"
  }
}
```

#### 응답 — tone_change
```json
{
  "operation": "tone_change_selection",
  "edits": [
    {
      "type": "apply_delta",
      "delta": {
        "ops": [
          {"retain": 0},
          {"delete": 10},
          {"insert": "확인 부탁드립니다"}
        ]
      }
    }
  ],
  "explain": "선택 문장의 의미를 유지하면서 요청한 톤으로 변경했습니다."
}
```

---

#### 요청 — summarize (요약)
```json
{
  "intent": "summarize",
  "user_request": "요약해줘",
  "cursor": {
    "range": {"index": 50, "length": 80}
  },
  "context": {
    "before_text": "서론: ",
    "selected_text": "이 프로젝트는 다양한 목표를 가지고 있으며 첫 번째로는 사용자 경험 개선이고 두 번째로는 성능 최적화입니다",
    "after_text": ". 결론..."
  }
}
```

#### 응답 — summarize
```json
{
  "operation": "summarize_selection",
  "edits": [
    {
      "type": "apply_delta",
      "delta": {
        "ops": [
          {"retain": 50},
          {"delete": 80},
          {"insert": "이 프로젝트는 UX 개선과 성능 최적화를 목표로 합니다"}
        ]
      }
    }
  ],
  "explain": "선택 문장의 핵심 의미를 유지하고 더 짧게 요약했습니다."
}
```

---

#### 요청 — insert (삽입)
```json
{
  "intent": "insert",
  "user_request": "여기에 결론 문장 추가해줘",
  "cursor": {
    "range": {"index": 200, "length": 0}
  }
}
```

#### 응답 — insert
```json
{
  "operation": "insert_text",
  "edits": [
    {
      "type": "apply_delta",
      "delta": {
        "ops": [
          {"retain": 200},
          {"insert": "이상의 내용을 종합하면, 본 프로젝트는 성공적으로 목표를 달성했습니다."}
        ]
      }
    }
  ],
  "explain": "현재 문맥에 맞는 문장을 삽입했습니다."
}
```

---

## 에러 응답

### 드래그 편집 에러
```json
{
  "operation": "error",
  "edits": [],
  "explain": "편집 요청 처리 중 오류가 발생했습니다."
}
```

### 전체 문서 편집 에러 (후속 요청)
```json
{
  "status": "error",
  "response_type": "exception",
  "data": {
    "final_response": "AI 서버 오류",
    "exception_final_response": "AI 서버 오류"
  },
  "message": "AI 서버 오류",
  "title": ""
}
```

### Validation 에러 (422)
```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "cursor"],
      "msg": "Field required"
    }
  ]
}
```

---

## 전체 플로우 요약

```
[전체 문서 편집 플로우]
1. POST /chatbot/call/astream  (action: "first", doc_delta or document)
   → SSE 스트림 응답 + session_id 수신
   → response_type: "selection_main_topic" (주제문 5개 리스트)

2. POST /chatbot/call?session_id=xxx  (action: "selection_main_topic", topic_id)
   → response_type: "selection_negative_sentence" (부정문 리스트 + highlighted_html)

3. POST /chatbot/call?session_id=xxx  (action: "selection_negative_topic", negative_id)
   → response_type: "final_edit" (수정된 HTML)

[드래그 선택 편집 플로우]
1. POST /chatbot/editor  (intent + cursor + context)
   → Delta ops 즉시 반환 (프론트에서 quill.updateContents()로 적용)
```

---

## intent 지원 목록

| intent | 설명 | 선택 필수 | LLM 호출 |
|---|---|---|---|
| `rewrite` | 더 자연스럽게 재작성 | O | O |
| `summarize` | 핵심만 남겨 요약 | O | O |
| `tone_change` | 요청 톤으로 변경 | O | O |
| `insert` | 문맥에 맞는 문장 삽입 | X (커서 위치) | O |
| `delete` | 선택 영역 삭제 | O | X (즉시 삭제) |

> intent를 생략하거나 알 수 없는 값이면 `rewrite`로 폴백됩니다.
