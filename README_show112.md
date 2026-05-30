# show-gy-AI
![챗봇 의사결정 및 아키텍처 구조](./images/architecture.png)

## Local Test

1. `.env.example`을 복사해 `.env`를 만든 뒤 API 키를 채웁니다.
2. FastAPI를 실행합니다.

```bash
uvicorn main:app --reload
```

3. 샘플 요청은 `examples/requests` 폴더에 있습니다.

```bash
curl -X POST http://localhost:8000/api/v1/chatbot/request \
  -H "Content-Type: application/json" \
  -d @examples/requests/chatbot_first.json
```

에디터 요청 예시:

```bash
curl -X POST http://localhost:8000/api/v1/chatbot/request \
  -H "Content-Type: application/json" \
  -d @examples/requests/chatbot_editor_rewrite.json
```

`/chatbot/request`는 이제 `mode=chat`과 `mode=editor`를 모두 받을 수 있습니다.  
`/chatbot/editor/request`는 하위 호환용으로 유지됩니다.

## Model Routing

모델 분기는 `.env`에서 task 단위로 바꿀 수 있습니다.

- `MODEL_BACKEND_MAIN_TOPIC`
- `MODEL_BACKEND_NEGATIVE_SELECTION`
- `MODEL_BACKEND_EDIT`
- `MODEL_BACKEND_EDITOR_DELTA`
- `MODEL_BACKEND_FLEX_DOCUMENT`
- `MODEL_BACKEND_TITLE`
- `MODEL_BACKEND_HTML_RENDER`

지원 백엔드:

- `groq`
- `openai`
- `anthropic` (`claude`도 별칭으로 허용)
- `internal`

Claude API를 쓰려면 `.env`에 `ANTHROPIC_API_KEY`를 넣고, 원하는 task만 `anthropic`으로 바꾸면 됩니다.

예: 최초 문서 요약 이후 챗봇 질의/수정 쪽만 Claude로 우선 전환

```env
ANTHROPIC_API_KEY=...
MODEL_BACKEND_FLEX_DOCUMENT=anthropic
MODEL_BACKEND_DEFAULT_FAST=anthropic
MODEL_BACKEND_EDITOR_DELTA=anthropic
MODEL_BACKEND_EDIT=anthropic
MODEL_BACKEND_EDIT_FALLBACK=anthropic
```

`internal`은 OpenAI 호환 서버를 기준으로 붙습니다. 팀원이 로컬 모델 서버를 열면 `INTERNAL_MODEL_BASE_URL`과 `INTERNAL_MODEL_NAME`만 채워서 연결할 수 있습니다.

## Docs

- [단일 엔드포인트 + Delta 입력 표준화 설계안](./map/단일_엔드포인트_델타_표준화_설계안.md)
