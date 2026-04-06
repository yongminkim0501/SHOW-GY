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
curl -X POST http://localhost:8000/api/v1/chatbot/editor/request \
  -H "Content-Type: application/json" \
  -d @examples/requests/chatbot_editor_rewrite.json
```

## Model Routing

모델 분기는 `.env`에서 task 단위로 바꿀 수 있습니다.

- `MODEL_BACKEND_MAIN_TOPIC`
- `MODEL_BACKEND_NEGATIVE_SELECTION`
- `MODEL_BACKEND_EDIT`
- `MODEL_BACKEND_EDITOR_DELTA`
- `MODEL_BACKEND_TITLE`
- `MODEL_BACKEND_HTML_RENDER`

지원 백엔드:

- `groq`
- `openai`
- `internal`

`internal`은 OpenAI 호환 서버를 기준으로 붙습니다. 팀원이 로컬 모델 서버를 열면 `INTERNAL_MODEL_BASE_URL`과 `INTERNAL_MODEL_NAME`만 채워서 연결할 수 있습니다.
