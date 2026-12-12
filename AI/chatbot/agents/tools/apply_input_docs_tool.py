"""
챗봇 입력창에 첨부한 문서(input_docs)를 본문에 반영하는 도구.

사용자가 첨부 직후 frontend 칩으로 '양식' 또는 '내용' 으로 분류한 결과(state.input_docs_kind)에 따라 분기:
  - content: input_docs 텍스트를 본문으로 통째 교체 (LLM 호출 없음, 즉시).
  - template: input_docs 의 구조/양식만 차용해 현재 본문 내용을 재배치 (LLM 1회 호출).
  - (값 없음): 사용자에게 어떻게 활용할지 다시 선택해 달라고 안내.

response_type=apply_document 로 통일 — frontend 가 Quill 에디터에 revised_document 를 반영하고
final_response(explain) 을 채팅창에 표시한다.
"""
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langchain_core.prompts import ChatPromptTemplate
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from chatbot.handlers.simple_handlers import _llm_text

logger = logging.getLogger(__name__)


_apply_template_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서 양식 변환 어시스턴트야.
사용자가 [참고 양식 문서] 의 *구조/형식/섹션 구성/표현 스타일* 을 그대로 차용해서,
[현재 본문] 의 *내용은 유지* 하면서 그 양식에 맞게 재배치한 새 본문을 출력해.

[엄격한 출력 규칙]
1) 출력은 변환된 본문 *전체* 마크다운만. 머리말("변환된 문서:"), 꼬리말, 메타 설명, 코드블록 펜스(```), 따옴표 절대 금지.
2) JSON / key-value 형식 금지.
3) [현재 본문] 의 사실/숫자/주장은 그대로 유지. 빠뜨리지 마.
4) [참고 양식 문서] 의 *구조* (헤딩 레벨, 섹션 순서, 리스트 vs 단락 등) 와 *표현 톤* (격식/구어/개조식 등) 을 모방.
5) 단, 참고 양식의 *실제 내용/숫자/사실* 은 절대 가져오지 마. 어디까지나 형식만 차용.

[예시]
- 참고 양식이 "## 요약\\n- 핵심1\\n- 핵심2\\n## 분석\\n단락" 구조면 → 현재 본문도 그 구조로 재배치.
- 참고 양식이 격식체면 → 현재 본문도 격식체로 통일.
"""),
    ("human", "[참고 양식 문서]\n{template}\n\n[현재 본문]\n{document}\n\n위 양식을 차용해 현재 본문을 재배치해. 본문 내용은 그대로, 형식만 양식을 따라."),
])


_apply_content_prompt = ChatPromptTemplate.from_messages([
    ("system", """너는 문서 *내용 통합 / 재작성* 어시스턴트야.
사용자가 첨부한 [참고 자료] (PDF/논문/보고서 등 텍스트) 의 *내용을 추출·요약·구조화* 해서,
[현재 본문 양식] 의 구조(헤딩 레벨, 섹션 순서, 단락 vs 리스트 등) 에 맞춰 *새 본문* 을 작성해.

⚠️ 절대로 [참고 자료] 의 텍스트를 그대로 복사하지 마라. 항상 *재작성·요약·정리* 한 결과를 출력.

[엄격한 출력 규칙]
1) 출력은 *마크다운 본문 전체* 만. 머리말("새 문서:"), 꼬리말, 메타 설명, 코드블록 펜스(```), 따옴표 절대 금지.
2) JSON / key-value 금지.
3) [참고 자료] 의 핵심 내용(주제, 방법, 결과, 결론) 을 빠뜨리지 말되 *자연어로 요약/재구성*.
4) [현재 본문 양식] 이 비어있지 않으면 그 헤딩 구조·섹션 순서·톤(격식/구어/개조식) 을 그대로 따라가.
5) [현재 본문 양식] 이 비어있거나 너무 짧으면 일반적인 보고서 양식(요약 → 배경 → 방법 → 결과 → 결론) 으로 자동 구성.
6) 분량은 [참고 자료] 의 길이/밀도에 맞게 적절히 (압축은 OK, 무리한 확장은 금지).
7) 사실/숫자/고유명사는 정확히 인용. 추측 금지.
"""),
    ("human", "[참고 자료 — 새 본문의 source]\n{input_docs}\n\n[현재 본문 양식 — 출력 구조의 reference]\n{document}\n\n위 [참고 자료] 의 내용을 [현재 본문 양식] 구조에 맞춰 *재작성한 새 본문* 을 출력해. 첨부 텍스트 복사 금지."),
])


@tool
async def apply_input_docs_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """챗봇 입력창에 첨부된 참고 문서(input_docs)를 현재 본문에 반영한다.

    사용자가 "이거로 바꿔줘", "첨부한 거로 통째 교체", "이 양식으로 재배치" 같이
    *첨부 문서를 본문에 적용해 달라고 명시* 한 경우 호출.

    state.input_docs_kind 값에 따라 동작:
      - 'content' → input_docs 텍스트를 본문으로 통째 교체
      - 'template' → input_docs 의 구조만 차용, 본문 내용은 유지해 재배치
      - 그 외(빈 값) → 사용자에게 칩 선택을 다시 요청

    Args:
        query: 사용자 원 요청 (로깅용).
    """
    input_docs = (state.input_docs or "").strip()
    kind = (state.input_docs_kind or "").strip().lower()
    current_doc = state.document or ""
    # 백업은 *양식이 살아있는 raw HTML* 로 — undo 시 frontend 가 그대로 setContents 해서 양식 복원
    backup_for_undo = getattr(state, "document_raw", "") or current_doc

    # frontend 가 kind 를 set 못 한 경우 (사용자가 칩 안 누르고 자유 타이핑) → query 키워드로 추론.
    if kind not in ("content", "template"):
        q_lower = (query or "").lower()
        template_kw = ("양식", "형식", "구조", "포맷", "스타일", "format", "template", "재배치", "맞춰")
        content_kw = ("내용", "통째", "교체", "갈아", "대체", "갈아치", "본문 전체", "통째로", "이걸로 바꿔", "이거로 바꿔")
        has_template = any(k in (query or "") for k in template_kw) or "format" in q_lower or "template" in q_lower
        has_content = any(k in (query or "") for k in content_kw)
        if has_template and not has_content:
            kind = "template"
        elif has_content and not has_template:
            kind = "content"
        # 둘 다 매칭되거나 둘 다 아니면 kind 빈 상태 유지 — 아래 분기에서 사용자에게 다시 묻기

    if not input_docs:
        explain = (
            "첨부된 참고 문서가 없습니다. 챗봇 입력창의 클립 아이콘으로 PDF/텍스트 파일을 먼저 첨부해 주세요."
        )
        return Command(
            update={
                "messages": [ToolMessage(explain, tool_call_id=tool_call_id, name="apply_input_docs_tool")],
                "response_type": "apply_document",
                "final_response": explain,
                "revised_document": "",
                "previous_document": backup_for_undo,
            },
            goto="unified_response_node",
        )

    if kind not in ("content", "template"):
        explain = (
            "첨부하신 문서를 어떻게 활용할지 선택해 주세요:\n"
            "- 양식(구조만 차용) — 본문 내용은 유지하고 첨부 문서의 형식에 맞게 재배치\n"
            "- 내용(통째 교체) — 첨부 문서 자체를 새 본문으로 사용"
        )
        return Command(
            update={
                "messages": [ToolMessage(explain, tool_call_id=tool_call_id, name="apply_input_docs_tool")],
                "response_type": "apply_document",
                "final_response": explain,
                "revised_document": "",
                "previous_document": backup_for_undo,
            },
            goto="unified_response_node",
        )

    if kind == "content":
        # 첨부 자료 *내용 차용* — LLM 으로 요약·재구성 후 본문 양식(또는 표준 양식)에 맞춰 새 본문 생성.
        # 기존 raw 복사 방식은 양식이 풀려서 사용자 의도와 다름 (멘토님 피드백 반영).
        try:
            chain = _apply_content_prompt | get_chat_model("flex_document", temperature=0.2)
            resp = await chain.ainvoke({
                "input_docs": input_docs[:12000],
                "document": (current_doc or "")[:5000],
            })
            revised = _llm_text(resp)
            if not revised:
                raise ValueError("LLM 빈 응답")
            explain = (
                "첨부하신 자료의 내용을 정리해 본문 양식에 맞춰 새로 작성했습니다. "
                "구조(헤딩/섹션 순서)는 기존 본문을 따랐어요."
                if current_doc.strip() else
                "첨부하신 자료의 내용을 표준 보고서 양식(요약/배경/방법/결과/결론)으로 정리했습니다."
            )
            logger.warning(
                "[APPLY-INPUT-DOCS] kind=content query=%r input_docs_len=%s doc_len=%s -> revised_len=%s",
                (query or "")[:80], len(input_docs), len(current_doc), len(revised),
            )
        except Exception as e:
            logger.error(f"apply_input_docs content 재작성 실패: {e}")
            revised = ""
            explain = (
                "첨부 자료를 본문으로 정리하는 중 오류가 발생했습니다. "
                "첨부 문서가 너무 길거나 형식이 복잡할 수 있어요. 다시 시도해 보세요."
            )
    else:
        # template — LLM 으로 양식 차용 재배치
        try:
            chain = _apply_template_prompt | get_chat_model("flex_document", temperature=0.1)
            resp = await chain.ainvoke({
                "template": input_docs[:7000],
                "document": (current_doc or "")[:7000],
            })
            revised = _llm_text(resp)
            if not revised:
                raise ValueError("LLM 빈 응답")
            explain = "첨부하신 양식을 차용해 본문을 재배치했습니다. 본문 내용은 그대로 유지하고 구조/형식만 양식을 따랐어요."
            logger.warning(
                "[APPLY-INPUT-DOCS] kind=template query=%r template_len=%s doc_len=%s -> revised_len=%s",
                (query or "")[:80], len(input_docs), len(current_doc), len(revised),
            )
        except Exception as e:
            logger.error(f"apply_input_docs template 변환 실패: {e}")
            revised = ""
            explain = (
                "양식 적용 중 오류가 발생했습니다. 첨부 문서가 너무 길거나 형식이 복잡할 수 있어요. "
                "다시 시도하시거나, '내용(통째 교체)' 모드로 활용해 보세요."
            )

    return Command(
        update={
            "messages": [ToolMessage(explain, tool_call_id=tool_call_id, name="apply_input_docs_tool")],
            "response_type": "apply_document",
            "final_response": explain,
            "revised_document": revised,
            "previous_document": current_doc,
        },
        goto="unified_response_node",
    )
