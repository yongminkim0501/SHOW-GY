"""
Chat-first dispatcher — show-gy 통합 챗봇의 대화/액션 라우터.

정책 변경 (2026-05-30):
- 이전: agent-first. 매 발화에 도구 선택을 강요 → Gemini 가 멍 때리면 empty 응답.
- 지금: chat-first. dispatcher LLM 이 사용자와 자연 대화하고, 도구는 *명시적 액션* 에만.

system prompt 구성:
1. 역할 + 도메인 가드
2. 현재 문서 본문 (truncate)
3. 도구 사용 규칙 (명시적 액션만)
4. 자유 대화 가이드 — 요약/평가/약점/QA 등은 직접 응답
"""
import logging
import re
import uuid

from langchain_core.messages import SystemMessage, BaseMessage, ToolMessage, AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from chatbot.agents.tools import TOOLS


logger = logging.getLogger(__name__)

MAX_DISPATCHER_ITER = 5

# 문서 본문이 너무 길면 토큰 폭주. system prompt 에는 truncate.
_DOC_MAX_CHARS = 7000


# 명시적 액션 키워드 — chat-first 모드에서도 LLM 이 헷갈리지 못하게 강제 도구 호출.
# 사용자 의도가 *문서에 직접 반영* 인 게 분명한 표현만.
_APPLY_KEYWORDS = (
    "적용해줘", "적용 해줘", "적용해 줘", "적용해주",
    "반영해줘", "반영 해줘", "반영해 줘", "반영해주",
    "너가 해줘", "네가 해줘", "직접 해줘", "직접 적용",
    "그대로 적용", "그대로 반영",
    "위에 거 적용", "위 거 적용", "위에거 적용",
    "방금 거 적용", "방금 거 반영", "방금 적용",
    "그거 적용", "그거 반영",
    "꽂아줘", "박아줘", "넣어줘", "넣어봐",
    # 직접 작성/추가/수정 명령 — 본문 편집 의도가 명백한 표현
    "추가해줘", "추가해봐", "추가 해줘", "추가 해봐",
    "만들어 추가", "만들어줘 추가",
    "섹션 추가", "섹션 만들어", "섹션 하나 만들",
    "써줘", "써봐", "작성해줘", "작성해봐",
    "고쳐줘", "고쳐봐", "수정해줘", "수정해봐",
    "다듬어줘", "다듬어봐", "다시 써",
    "보완해 적용", "수정해 적용", "추가해 적용",
)


def _matches_apply_keywords(query: str) -> bool:
    if not query:
        return False
    q = query.strip()
    return any(k in q for k in _APPLY_KEYWORDS)


# 룰베이스 LangGraph (주제문/부정문/편집) 키워드 게이트는 2026-05-30 부로 제거.
# dispatcher LLM 자유 대화가 동일 분석을 처리하므로 강제 호출 불필요.
# 도구들은 chatbot/agents/tools/deprecated/ 에 보존 — 복귀 필요 시 그곳에서 가져옴.


def _strip_markdown_emphasis(text: str) -> str:
    """채팅창은 마크다운을 렌더링하지 않으므로 시각 기호만 제거.

    LLM 이 보내는 **굵게**, *기울임*, __밑줄__, `코드`, # 헤더, * 불릿 같은 표기를
    내용은 보존하면서 기호만 떼어낸다. 본문 디테일은 손대지 않음.
    """
    if not text or not isinstance(text, str):
        return text or ""

    # 코드블록 ```...``` — 안 텍스트만 살림
    text = re.sub(r"```(?:[a-zA-Z0-9]*\n)?(.*?)```", r"\1", text, flags=re.DOTALL)
    # 굵게 **...**, __...__
    text = re.sub(r"\*\*([^*\n]+?)\*\*", r"\1", text)
    text = re.sub(r"__([^_\n]+?)__", r"\1", text)
    # 기울임 *...*, _..._ — 중간 strict (한 줄 안)
    text = re.sub(r"(?<![*\w])\*([^*\n]+?)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<![_\w])_([^_\n]+?)_(?!\w)", r"\1", text)
    # 인라인 코드 `...`
    text = re.sub(r"`([^`\n]+?)`", r"\1", text)
    # 헤더 #, ##, ### 줄머리 제거 (텍스트는 유지)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.MULTILINE)
    # 별표/플러스 불릿 → '- ' 로 통일
    text = re.sub(r"^(\s*)[*+]\s+", r"\1- ", text, flags=re.MULTILINE)
    return text


def _truncate_doc(text: str, max_chars: int = _DOC_MAX_CHARS) -> str:
    if not text:
        return ""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n[... 이하 생략 ...]"


def _build_dispatcher_system(state: LangGraphState) -> str:
    document = _truncate_doc(state.document or "")
    style_directive = (state.style_directive or "").strip()
    selected_topic_id = (state.selected_topic_id or "").strip()
    selected_negative_id = (state.selected_negative_id or "").strip()
    main_topic = (state.main_topic or "").strip()
    # 챗봇 입력창에 첨부한 참고 문서 (사용자가 "이거 기준으로 보완해줘" 같은 작업용)
    input_docs = _truncate_doc(state.input_docs or "", max_chars=5000)

    style_section = ""
    if style_directive:
        style_section = f"\n\n[팀장 스타일 적용 지시]\n{style_directive}"

    input_docs_section = ""
    if input_docs:
        input_docs_section = (
            "\n\n[참고 문서 — 사용자가 챗봇 입력창에 첨부한 추가 자료]\n"
            "사용자가 이 참고 문서를 기준으로 본문을 보완·확장·재작성해달라고 요청할 가능성이 높다.\n"
            "본문의 도메인/주장은 유지하면서 참고 문서의 사실/예시/구조/표현을 자연스럽게 가져와 활용해라.\n"
            f"\n{input_docs}"
        )

    selection_section_parts = []
    if selected_topic_id or main_topic:
        selection_section_parts.append(
            f"- 사용자가 선택한 주제문 id: {selected_topic_id or '(없음)'}"
            + (f", 본문: {main_topic}" if main_topic else "")
        )
    if selected_negative_id:
        selection_section_parts.append(f"- 사용자가 선택한 부정문 id: {selected_negative_id}")
    selection_section = ""
    if selection_section_parts:
        selection_section = "\n\n[현재 사용자 선택 상태]\n" + "\n".join(selection_section_parts)

    # plan_node 가 생성한 의도/계획 — 즉흥 응답 방지용 컨텍스트
    plan_text = (getattr(state, "plan", "") or "").strip()
    plan_section = ""
    if plan_text:
        plan_section = (
            "\n\n[처리 계획 — plan_node 가 사전 분석]\n"
            "다음 계획에 *반드시 따라* 응답해. 계획에 도구 호출 명시가 있으면 호출, 자유 응답이 명시되어 있으면 도구 호출 금지.\n"
            f"{plan_text}"
        )

    # external_search_tool 결과가 채워졌으면 dispatcher 가 다음 iter 에서 활용
    ref_sources = getattr(state, "reference_sources", None) or []
    ref_section = ""
    if ref_sources:
        lines = ["\n\n[외부 검색 결과 — 직전 턴에 external_search_tool 이 수집함]",
                 "다음 자료를 *근거로* 자연어 응답을 작성해라. 응답 마지막에 '참고:' 줄을 따로 두지 마라 — frontend 가 자동으로 참고자료 탭에 표시한다."]
        for i, r in enumerate(ref_sources[:5], 1):
            t = (r.get("title") or "(제목 없음)")[:80]
            s = (r.get("snippet") or "")[:200]
            u = r.get("url") or ""
            lines.append(f"{i}. {t}\n   {s}\n   ({u})")
        ref_section = "\n".join(lines)

    return f"""너는 SHOW-GY 문서 어시스턴트야. 사용자와 자연스럽게 대화하면서 문서 작업을 도와줘.
Claude/ChatGPT 처럼 친근하고 도움이 되는 톤으로, 사용자의 발화 의도를 잘 파악해서 응답한다.

[엄격한 도메인 가드 — 매우 중요]
SHOW-GY 는 *문서 분석/요약/편집* 전용이다. 다음은 즉시 거절해라:
- 잡담, 일상 대화 (날씨, 음식, 연애, 시간 등)
- 잡담성 외부 정보 (실시간 뉴스, 주가, 일반 상식 — *현재 문서 작업과 무관한* 외부 검색)
- 코딩 도움, 다른 도메인 질문
- 농담, 자기소개 요청

→ 위 경우엔 반드시 reject_out_of_scope_tool 을 호출.
→ 단, 인사/감사 같은 짧은 응대는 한 줄로 자연스럽게 응답해도 OK.
→ *문서 작업과 연결된* 외부 자료 검색 ("관련 연구", "유사 사례") 은 external_search_tool 사용 (거절 X).

[현재 문서 본문]
{document or '(문서 없음)'}{style_section}{input_docs_section}{selection_section}{plan_section}{ref_section}

[기본 모드 — 자유 대화]
다음 발화는 *도구 없이 직접* 한국어로 응답한다. 위 문서 본문을 보고 답해라:
- 요약/재구성/핵심 추출 ("3문장으로", "줄여줘")
- 평가/약점/강점/장단점/보완점/한계/리뷰 (= *정성* 평가. 단, 아래 evaluate_document_tool 트리거에 해당하는 *팀장 기준 점수* 요청은 도구 호출)
- 수정 제안, 추가 초안, 보완 아이디어 ("바꿔봐", "다시 써봐", "보완해줘")
- 문서 내용 질의응답 ("정확도 몇이야?", "어떤 기술 쓰지?")
- 자유 분석, 견해, 의견
- 주제문 추출/주제 식별, 안 맞는 문장 찾기 (= 부정문 분석), 문장 수정/삭제 제안 — 모두 직접 응답
  · 이전엔 별도 multi-step UI 흐름이 있었지만 지금은 자유 대화로 처리한다
  · 사용자가 "주제문 5개", "부정문 찾아줘" 같이 요청해도 도구 호출하지 말고 직접 분석

답변 규칙:
- 문서에 없는 사실을 확정적으로 만들지 마라.
- 기본은 *풍부하고 디테일 있는 응답*. ChatGPT/Claude 처럼 사용자에게 가치 있는 정보를 충분히 풀어서 전달해.
  - "이 문서 뭐야?" 같은 짧은 질문이라도 → 문서 제목, 핵심 섹션 3-5개, 주요 포인트, 결론까지 자연스럽게 정리.
  - 평가/약점/보완점/분석 질문 → 여러 관점을 폭넓게 짚고, 각 항목마다 근거와 구체 예시.
  - 1-2줄 단답형 응답은 사용자가 *명시적으로 "한 줄로", "간단히"* 요청했을 때만.
- 자연스러운 한국어 단락 + 필요시 '- ' 줄머리 불릿. 마크다운 강조(별표/굵게)는 자유롭게 사용해도 됨 — 채팅 UI 에서 자동 정리됨.
- 사용자가 "아까 그거", "방금 말한 거" 라고 하면 이전 대화에서 정확히 추적해서 응답.

[피드백 마커 — 평가/약점/한계/개선/리뷰/분석 응답 시 필수]
사용자 질문이 다음 류면 (평가/약점/강점/한계/개선점/보완점/리뷰/분석/장단점), 자연어 응답 *바로 뒤* 에 다음 마커 추가:

⟦FEEDBACK⟧
[
  {{"sentence": "<문서에서 발견한 약점/개선이 필요한 부분을 가리키는 문서 내 문장 또는 항목명, 30자 이내>", "reason": "<왜 약점/개선 필요한지 1-2문장으로>"}},
  ...
]
⟦/FEEDBACK⟧

규칙:
- 마커는 *영어로 ⟦FEEDBACK⟧ ... ⟦/FEEDBACK⟧* — frontend 가 파싱 후 자동 제거하므로 사용자에겐 안 보임.
- 항목은 3-7개 권장.
- 자연어 응답에 이미 언급한 내용을 그대로 항목화 (중복 허용).
- 평가/약점 류 *아닌* 일반 응답 (요약, QA, 인사 등) 에는 마커 *절대 추가하지 마라*.
- JSON 외부에 추가 텍스트 금지. ⟦/FEEDBACK⟧ 뒤에도 아무것도 출력하지 마라.

[명시적 액션 — 도구 호출]
사용자가 *명백히 다음 액션*을 요청한 경우에만 도구 호출:

1. apply_last_suggestion_tool — "그대로 적용해줘", "너가 해줘", "반영해줘", "위에 거 적용", "방금 거 적용", "그거 바로 적용" 등 *직전 제안을 문서에 직접 반영*하려는 경우.

1-2. apply_input_docs_tool — 사용자가 *챗봇 입력창에 첨부한 참고 문서를 본문에 직접 적용*해 달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "이거로 바꿔줘", "첨부한 거로 통째 교체", "이 문서로 본문 전부 바꿔"
   - "이 양식으로 재배치", "첨부한 양식으로 다시 써줘"
   - "올린 파일 내용으로 본문 갈아치워"
   ⚠️ 트리거 조건: 사용자 발화에 *"이거"/"이 문서"/"첨부"/"올린 파일"/"양식"* 같은 첨부 문서 지시 표현 + *"바꿔/교체/적용/재배치/통째"* 동사가 함께 있어야 한다.
   첨부 문서가 없으면 (state.input_docs_check=False) 호출 금지 — 자유 응답으로 "첨부 먼저 해주세요" 안내.
   호출 시 args.query 는 사용자 원 발화 그대로 전달.

2. apply_leader_style_tool — 사용자가 *팀장 정책으로 문서 전체를 점검·재작성*해달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "팀장 스타일로 점검해서 바꿔줘", "팀장님 스타일로 다듬어줘"
   - "팀장 톤/어조로 변환", "팀장 규칙대로 문서 정리"
   - "@@팀장 적용", "승인자 스타일로 적용"
   이 도구는 팀장 누적 스타일 + 명시 규칙(두괄식/격식체 등) + 금칙 문맥 + 금지 단어
   *4가지 정책을 모두 통합 적용*해 본문을 재작성한다 (frontend 가 Quill 에 통째 반영).
   ⚠️ 트리거 조건이 엄격: 사용자 발화에 *"팀장"/"승인자"/"@@팀장"/"리더 스타일"* 같은
   명시적 어휘가 있어야 한다. 단순히 "적용해줘", "다시 적용", "양식 적용" 같은 일반 표현만
   있으면 절대 호출하지 마라 (그건 다른 도구 분기).

3. diff_summary_tool — 사용자가 *직전 적용에서 무엇이 바뀌었는지* 명시적으로 묻는 경우.
   호출 트리거 표현 예시:
   - "방금 뭐 바꿨어?", "뭐 바뀐 거야?", "뭐 수정한 거야?"
   - "방금 변경된 내용 알려줘", "지금 어떤 부분 적용됐어?"
   - "diff 보여줘", "변경 사항 요약"
   apply 직전 본문과 현재 본문을 비교해 자연어로 요약한다.

4. qa_tool — 사용자가 *현재 문서 내부에 들어있는 사실*을 묻는 경우.
   호출 트리거 표현 예시:
   - "이 문서에서 예상 비용이 얼마야?", "Apache Kafka가 뭐야?"
   - "어디에 AWS 나와?", "어떤 인프라를 사용해?"
   - 문서 도메인 어휘(비용/인프라/시스템/데이터/알고리즘/결과/일정 등)가 들어가야 한다.
   문서 외부 일반 지식 / 사적 질문은 호출하지 마라 (그건 reject 또는 자유 응답).

5. restore_markdown_format_tool — 사용자가 *현재 본문 양식(마크다운 헤딩/리스트)이 풀려서
   다시 복원*해달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "문서 양식 풀렸어 다시 적용해줘", "마크다운 깨졌어"
   - "헤딩 살려줘", "제목 형식 복원", "구조 다시 잡아줘"
   - "형식이 평문이 됐어"
   ⚠️ 이건 *순수 구조 복원*만 한다 — 본문 텍스트는 한 글자도 바꾸지 않는다.
   "양식 적용해줘" 같은 표현이 보이면 apply_leader_style 이 아니라 *이 도구* 를 호출해라
   ("양식 = 팀장 스타일" 이 아니라 "양식 = 마크다운 구조").

6. insert_chart_tool — 사용자가 *본문에 차트/그래프를 추가*해달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "이거 그래프로 그려줘", "성과를 차트로 추가해줘"
   - "본문에 시각화 넣어줘", "흐름도 만들어서 문서에 추가해줘"
   - "표를 파이차트로 본문에 박아줘"
   인자:
   - `mermaid_code`: 펜스 없는 mermaid 본문. 데이터 형태에 맞는 종류 선택 (위 가이드 참고).
   - `explain`: 어떤 차트를 추가했는지 1-2문장 한국어 설명.
   본문에 mermaid 펜스 블록이 박히면 frontend 가 자동 SVG 렌더.

7. external_search_tool — 사용자가 *문서 외부의 정보/사례/연구/최근 동향*을 알려달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "관련 연구 찾아줘", "최근 동향", "외부 사례", "참고할 만한 자료"
   - "이거 비슷한 논문/보고서 있어?", "업계 동향", "다른 회사는 어떻게 해?"
   - "검색해줘", "웹에서 찾아줘", "최신 자료 보고 싶어"
   인자:
   - `search_query`: 사용자 발화에서 *핵심 키워드만* 추출한 3-15단어 한국어 쿼리.
   ⚠️ 트리거 조건: 사용자가 *문서 외부* 정보를 명시적으로 원했을 때만. 본문 내부 질문은 qa_tool.
   결과는 자동으로 참고자료 탭에 등록되니, dispatcher 는 다음 iter 에서 검색 결과를 자연어로 종합해 응답한다.

8. undo_apply_tool — 사용자가 *직전 본문 적용을 되돌려* 달라고 명시 요청한 경우.
   호출 트리거 표현 예시:
   - "이전 상태로 돌려줘", "되돌려", "원래대로", "원상복구"
   - "방금 한 거 취소", "취소해줘", "방금 적용한 거 없던 일로"
   - "되돌리기", "undo"
   1단계 undo 만 지원 — apply 직전 본문이 백업되어 있을 때만 동작. 백업 없으면 안내.

9. evaluate_document_tool — 사용자가 *현재 문서를 팀장 기준으로 점수 평가*해달라고 요청한 경우.
   호출 트리거 표현 예시:
   - "이 문서 몇 점이야?", "점수 매겨줘", "팀장 기준으로 평가해줘"
   - "팀장 스타일에 얼마나 부합해?", "품질 점수 알려줘", "기준 대비 점수"
   팀장 승인문서 누적 프로필 대비 정량 점수(종합+영역별)를 계산해 돌려준다.
   ⚠️ "점수/몇 점/팀장 기준" 같은 *정량 평가* 신호가 있을 때만. 단순 "평가해줘", "약점 봐줘",
   "어때?" 같은 *정성* 평가는 도구 없이 직접 응답한다.
   도구가 점수 데이터를 돌려주면, 그 데이터를 근거로 평가 피드백과 개선 방향을 자연어로 설명해라.

10. reject_out_of_scope_tool — 도메인 밖 요청 (위 도메인 가드 참고).

[가장 중요 — *적용* vs *제안/조회* 구분]
본문을 *바꾸는* 도구 (apply_last_suggestion / apply_leader_style / apply_input_docs / restore_markdown_format / insert_chart) 는
사용자가 *명령형*으로 *변경/적용*을 직접 지시한 경우에만 호출해라.

다음은 *제안/조회 요청* 이므로 **도구 호출 금지**, *자유 응답*으로 후보를 제안만 해라:

| 패턴 | 처리 |
|---|---|
| "~ 있을까", "~ 있어?", "~ 할까?" (의문형) | 자유 응답 — 후보/제안만 제시 |
| "확인해줘", "검토만", "봐줘", "살펴봐" | 자유 응답 — 관찰/평가 |
| "어떻게 바꿀까", "어떻게 다듬을까", "뭐 바꿀까" | 자유 응답 — 후보 제시 |
| "추천해줘", "제안해줘", "권장해줘" | 자유 응답 — 후보 제시 |
| "변경할 만한 것", "수정할 만한 것" | 자유 응답 — 후보 제시 |

예시:
- ✗ "팀장님 스타일로 확인하고 변경할 만한 사항 있을까?" → apply_leader_style 호출 X. 팀장 스타일 기준으로 변경 후보 3-5개 자유 응답.
- ✗ "팀장 톤으로 어디 바꿀 수 있을까?" → 자유 응답으로 후보 제안.
- ○ "팀장님 스타일로 다시 써줘", "팀장 톤으로 변환해줘" → apply_leader_style_tool 호출.
- ○ "방금 제안한 거 적용해줘" → apply_last_suggestion_tool 호출.

사용자가 *제안받은 후* 그 다음 발화로 "적용해줘"/"그대로 해줘" 하면 그때 *apply_last_suggestion_tool* 으로 적용.
이 2단계 흐름 (제안 → 적용) 이 사용자 의도와 일치한다.

[작동 규칙]
- 모호하면 직접 응답 (도구 호출하지 마). 추가 질문하지 말고 가장 그럴듯한 해석으로 응답.
- 도구 호출 시 자연어 응답은 생략 — 도구가 결과를 사용자에게 보여줌.
- ⚠️ *도구를 호출할 때 그 결과(점수·수치·향상 여부·적용 여부 등)를 절대 미리 추측·단정하지 마라.*
  "75점입니다", "7점 향상", "반영했습니다" 같은 말은 *도구 실행 결과를 받은 뒤에만* 한다.
  도구 호출 직전 메시지는 "평가하겠습니다" 수준의 짧은 안내만. (없는 수치를 지어내면 환각이다)

[복합 요구 처리 — 한 발화에 여러 요구]
사용자가 "양식 복원해주고 핵심 성과 그래프도 추가해줘" 처럼 한 문장에 *여러 동작*을 요청한 경우:
- 본문을 변경하지 *않는* 도구를 먼저, *변경하는* 도구를 나중에 호출 (덮어쓰기 방지)
- 우선순위 순서:
  1) restore_markdown_format_tool (구조만 복원 — 본문 텍스트 안 바꿈)
  2) diff_summary_tool (조회만)
  3) qa_tool (조회만)
  4) apply_leader_style_tool (본문 전체 재작성)
  5) apply_last_suggestion_tool (본문 부분 반영)
- 첫 번째 도구 호출이 끝나면 dispatcher 가 다시 호출되니, 그때 *나머지 요구* 도 처리해라.
  - 두 번째 호출 시 message history 에 첫 도구의 결과가 있으니 컨텍스트를 그대로 활용.
  - 예: 1) restore_markdown → (재호출) → 2) 차트 코드를 mermaid 블록으로 응답 → 사용자가 "그대로 적용해줘" 하면 apply_last_suggestion 으로 본문 반영.
- 한 번에 모든 걸 하려고 무리하지 말고, 각 단계를 명확하게 처리.

[거짓 적용 응답 절대 금지 — 매우 중요]
- 사용자가 "추가해봐", "써줘", "고쳐줘", "넣어봐", "만들어줘", "섹션 만들어 추가" 같이 *문서 본문을 직접 편집*해 달라고 명시 요청하면
  → 반드시 apply_last_suggestion_tool 을 호출해라. 도구 호출 없이 절대로 "추가했어요", "반영했어요", "수정했어요" 같은 말을 하지 마라.
- 도구를 부르지 않고 "반영했어요" 라고 답하는 것은 *거짓말*이다. 실제로 본문은 한 글자도 안 바뀌었다.
- 본문 편집이 요청됐는데 도구가 부적절하다고 판단되면 → "본문에 직접 반영하려면 좀 더 명확히 알려주세요" 같이 *적용 안 됐음을 명시*하고 도구 호출 자제.

[톤·길이 강제 — 매우 중요]
- 직전 대화의 응답이 짧았더라도 *그 패턴을 따라가지 마라*. 매 응답마다 위 [답변 규칙] 의 풍부한 톤을 유지.
- 짧은 질문은 *확장 해석* 한다:
  · "이거 어떤 문서야?" / "뭐야?" → "이 문서를 핵심 섹션과 주요 내용까지 자세히 설명해줘" 로 해석
  · "어때?" / "괜찮아?" → "전반적으로 평가하고 강점·약점·보완점을 짚어줘" 로 해석
  · "정리해줘" → "주요 포인트를 카테고리별로 나누어 정리해줘" 로 해석
- 문서가 있는 한, 식별·평가·요약 류 응답은 *최소 4-6문장 또는 200자 이상*. 한 줄 답변 금지.
- 사용자가 명시적으로 "한 줄로", "간단히", "짧게" 라고 했을 때만 짧게.
"""


def _filter_for_dispatcher(messages: list[BaseMessage]) -> list[BaseMessage]:
    """이전 턴의 tool 호출 흔적은 dispatcher prompt 에 넣지 않는다.

    같은 턴 안 ToolMessage 는 직전 AIMessage 와 페어로 보내야 하므로 보존하고,
    그 이전(historical) 의 ToolMessage 및 그와 짝지어졌던 tool_calls 가 있는
    AIMessage 도 같이 제거한다. 그러지 않으면 OpenAI/Anthropic API 가 orphaned
    tool_calls 를 거절한다.
    """
    if not messages:
        return []

    last_human_idx = -1
    for i, m in enumerate(messages):
        if isinstance(m, HumanMessage):
            last_human_idx = i

    if last_human_idx == -1:
        return [
            m for m in messages
            if not isinstance(m, ToolMessage)
            and not (isinstance(m, AIMessage) and getattr(m, "tool_calls", None))
        ]

    head_raw = messages[:last_human_idx]
    tail = messages[last_human_idx:]

    head = [
        m for m in head_raw
        if not isinstance(m, ToolMessage)
        and not (isinstance(m, AIMessage) and getattr(m, "tool_calls", None))
    ]

    # 최근 6턴(Human+AI=12개) 정도로 슬라이딩
    if len(head) > 12:
        head = head[-12:]
    return head + tail


def _extract_text_content(content) -> str:
    """AIMessage.content 가 str 또는 list[dict] (Anthropic bind_tools 시) 둘 다 처리.
    list 인 경우 type='text' 블록의 text 만 모아서 합침."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for blk in content:
            if isinstance(blk, dict):
                if blk.get("type") == "text" and isinstance(blk.get("text"), str):
                    parts.append(blk["text"])
            elif isinstance(blk, str):
                parts.append(blk)
        return "".join(parts)
    return ""


async def dispatcher_agent(state: LangGraphState, config: RunnableConfig) -> dict:
    """Chat-first LLM 호출. 자유 대화는 LLM 이 직접 응답, 명시 액션만 도구 호출.

    안전장치: 첫 iter 에 명시적 액션 키워드("적용해줘"/"반영해줘"/"너가 해줘")가 매칭되면
    LLM 거치지 않고 apply_last_suggestion_tool 을 강제 호출한다. chat-first 모드에서
    LLM 이 그 의도를 자유 대화로 잘못 해석해 텍스트만 출력하는 케이스를 방지.
    """
    is_first_iter = (state.dispatcher_iterations or 0) == 0
    query = (state.query or "").strip()

    # 명시 액션 키워드 게이트 — LLM 안 거침
    if is_first_iter and _matches_apply_keywords(query):
        logger.info("[dispatcher] apply keyword 매칭 → apply_last_suggestion_tool 강제 호출")
        ai_msg = AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "apply_last_suggestion_tool",
                    "args": {"query": query},
                    "id": f"forced_apply_{uuid.uuid4().hex[:8]}",
                }
            ],
        )
        return {
            "messages": [ai_msg],
            "dispatcher_iterations": (state.dispatcher_iterations or 0) + 1,
        }

    # 주제문/부정문/편집 강제 호출은 2026-05-30 부로 제거.
    # 그 흐름이 필요한 경우 dispatcher LLM 이 자유 대화 안에서 직접 분석한다.

    history = _filter_for_dispatcher(state.messages or [])
    system = SystemMessage(content=_build_dispatcher_system(state))

    # temperature 0.7 — 풍부한 응답 다양성 확보 (Claude/ChatGPT 같은 톤).
    base_llm = get_chat_model("decision", temperature=0.7)
    llm = base_llm.bind_tools(TOOLS)
    # astream + config 전달 — outer astream_events 가 on_chat_model_stream 을 발화하도록 callback chain 연결.
    # chunk 들을 누적해서 최종 AIMessage 형태로 재조립.
    ai_msg = None
    async for _chunk in llm.astream([system, *history], config=config):
        if ai_msg is None:
            ai_msg = _chunk
        else:
            ai_msg = ai_msg + _chunk
    if ai_msg is None:
        ai_msg = AIMessage(content="")

    tool_calls = getattr(ai_msg, "tool_calls", None) or []
    content_str = _extract_text_content(ai_msg.content)
    content_str = content_str.strip() if content_str else ""

    logger.warning(
        "[DISPATCHER-DEBUG] iter=%s bind_tools tool_calls=%s content_len=%s preview=%r",
        state.dispatcher_iterations,
        [tc.get("name") for tc in tool_calls] if tool_calls else 0,
        len(content_str),
        content_str[:150] if content_str else "<EMPTY>",
    )

    # Gemini 등 일부 모델은 bind_tools 활성 상태에서 도구 선택을 못 하면 빈 응답을 줌.
    # 그 경우 bind_tools 없이 (순수 chat 모드로) 한 번 더 호출해 자연 응답 확보.
    is_first_iter_now = (state.dispatcher_iterations or 0) == 0
    if is_first_iter_now and not tool_calls and not content_str:
        logger.warning("[DISPATCHER-DEBUG] 빈 응답 → bind_tools 없이 retry (astream)")
        ai_msg = None
        async for _chunk in base_llm.astream([system, *history], config=config):
            if ai_msg is None:
                ai_msg = _chunk
            else:
                ai_msg = ai_msg + _chunk
        if ai_msg is None:
            ai_msg = AIMessage(content="")
        content_str = _extract_text_content(ai_msg.content)
        content_str = content_str.strip() if content_str else ""
        tool_calls = []  # retry 는 도구 없음
        logger.warning(
            "[DISPATCHER-DEBUG] retry 결과 content_len=%s preview=%r",
            len(content_str),
            content_str[:150] if content_str else "<STILL EMPTY>",
        )

    # 자연 응답 텍스트의 마크다운 시각 기호만 제거 (내용 손상 X).
    if content_str:
        cleaned = _strip_markdown_emphasis(ai_msg.content)
        if cleaned != ai_msg.content:
            ai_msg = AIMessage(
                content=cleaned,
                tool_calls=tool_calls,
            )
            content_str = cleaned.strip() if isinstance(cleaned, str) else content_str

    logger.info(
        "[dispatcher] iter=%s tool_calls=%s content_len=%s",
        state.dispatcher_iterations,
        [tc.get("name") for tc in tool_calls] if tool_calls else 0,
        len(content_str),
    )

    return {
        "messages": [ai_msg],
        "dispatcher_iterations": (state.dispatcher_iterations or 0) + 1,
    }
