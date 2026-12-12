import json, uuid, re
from typing import List, Any

from langchain_core.output_parsers import JsonOutputParser

from chatbot.prompts.prompt import generate_query_prompt, generate_main_topic_prompt
from chatbot.config.model_router import get_chat_model
from core.exceptions import JsonDecoderErrorCall
from chatbot.langchain_service.repos import get_google_search_site_list_repo, get_jina_data, get_naver_list_repo


# 1. 외부 API 연동 함수 비동기화
async def get_naver_list(query: str) -> List[str]:
    result = await get_naver_list_repo(query=query)
    return result if isinstance(result, list) else []


async def get_google_list(query: str) -> List[dict]:
    """Google 검색 결과를 dict 리스트로 반환 (title, link, snippet 포함)."""
    response_dict_data = await get_google_search_site_list_repo(query=query)
    if not isinstance(response_dict_data, list):
        return []
    return response_dict_data


# 2. LLM 호출 함수 비동기화 (ainvoke 사용)
async def generate_search_query(document: list[str], query: str) -> str:
    prompt = generate_query_prompt
    chain = prompt | get_chat_model("search_query")
    # invoke -> ainvoke + await로 변경
    llm_response = await chain.ainvoke({
        "document": document,
        "user_query": query
    })

    return llm_response.content


async def get_url_content_by_jina(link_list) -> List[dict]:
    # 리포지토리 호출 시 await 적용
    return await get_jina_data(urls=link_list)


def _truncate_document_for_llm(document_data, max_chars: int = 8000):
    """Groq TPM(6000) 한도 내로 문서 입력을 잘라낸다.
    한국어 기준 8000자 ≈ 4000~4500 토큰 → 프롬프트/검색컨텍스트/출력 여유 확보."""
    if isinstance(document_data, list):
        truncated: list = []
        total = 0
        for sentence in document_data:
            s = str(sentence)
            if total + len(s) > max_chars:
                break
            truncated.append(sentence)
            total += len(s)
        if len(truncated) < len(document_data):
            print(
                f"[main_topic] 문서 길이 초과로 잘라냄: "
                f"{len(document_data)} → {len(truncated)} 문장 ({total}자)"
            )
        return truncated
    if isinstance(document_data, str):
        return document_data[:max_chars]
    return document_data


async def generate_main_topic_sentence(main_topic, document_data, style_directive: str = "") -> List[dict]:
    prompt = generate_main_topic_prompt
    parser = JsonOutputParser()

    format_instructions = parser.get_format_instructions()

    chain = prompt | get_chat_model("main_topic") | parser
    search_context = str(main_topic) if main_topic else "검색 결과가 없습니다."

    # 입력이 너무 길면 LLM 호출 전에 안전한 길이로 자르기 (Groq TPM 방어)
    safe_document = _truncate_document_for_llm(document_data)

    # 팀장 스타일 의도가 감지됐으면 search_context 앞에 가이드를 prepend
    # (generate_main_topic_prompt가 main_topic 슬롯을 컨텍스트로 사용하므로 거기에 박는다)
    if style_directive:
        search_context = f"{style_directive}\n\n[검색 컨텍스트]\n{search_context}"

    # chain 호출 시 await ainvoke 적용 (prompt | fast_model | parser 이므로 결과는 이미 파싱된 list/dict)
    llm_response = await chain.ainvoke({
        "main_topic": search_context,
        "document_data": safe_document,
        "format_instructions": format_instructions
    })

    # 파서가 이미 list/dict를 반환한 경우 그대로 사용
    if isinstance(llm_response, list):
        return llm_response
    if isinstance(llm_response, dict):
        return [llm_response] if llm_response else []

    # AIMessage 등이면 .content에서 문자열 추출 후 파싱
    content = getattr(llm_response, "content", str(llm_response))
    if not isinstance(content, str):
        return []

    try:
        match = re.search(r'(\[.*\])', content, re.DOTALL)
        if match:
            json_str = match.group(1)
            return json.loads(json_str)
        return parser.parse(content)
    except Exception as e:
        print(f"--- [ERROR] JSON 파싱 실패: {e} ---")
        print(f"--- [DEBUG] LLM 원문: {content[:500]} ---")
        return []


# 3. 데이터 가공 함수 비동기화 (일관성을 위해 async 유지)
async def get_data_in_jina_list(jina_response_list: List[dict]) -> List[dict]:
    response_list = []

    for jina_response in jina_response_list:
        content = jina_response.get("content") or ""
        data_struct = {
            "title": jina_response.get("title"),
            "content": content[:700],
            "url": jina_response.get("url")
        }
        response_list.append(data_struct)

    return response_list


async def extract_final_response_sentence_candidate(final_response: Any) -> List[dict]:
    data_response_list = []

    if not isinstance(final_response, list):
        print(f"--- [DEBUG] 리스트가 아닌 데이터 유입: {type(final_response)} ---")
        return []

    try:
        for item in final_response:
            if isinstance(item, dict):
                topic_text = item.get("topic")

                if topic_text:
                    data_struct = {
                        "key_id": str(uuid.uuid4())[:8],
                        "main_topic_sentence": topic_text
                    }
                    data_response_list.append(data_struct)

    except Exception as e:
        print(f"--- [DEBUG] 데이터 가공 중 오류 발생: {e} ---")
        return []

    return data_response_list