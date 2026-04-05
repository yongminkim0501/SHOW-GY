import os
import streamlit as st
import httpx
import json
import uuid
from typing import Optional, List, Dict, Any
from bs4 import BeautifulSoup
import asyncio

# 1. 페이지 설정
st.set_page_config(
    page_title="SHOW-GY 문서 편집기",
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. API 설정
# 테스트: 터미널1 → uvicorn main:app --reload  /  터미널2 → streamlit run app.py
CHATBOT_API_URL = os.getenv("CHATBOT_API_URL", "http://localhost:8000/api/v1/chatbot/request")

# 3. 세션 상태 초기화
if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "document_html" not in st.session_state:
    st.session_state.document_html = ""
if "document_json" not in st.session_state:
    st.session_state.document_json = []
if "current_response_type" not in st.session_state:
    st.session_state.current_response_type = None
if "current_response_data" not in st.session_state:
    st.session_state.current_response_data = None
if "selected_topic_text" not in st.session_state:
    st.session_state.selected_topic_text = None


# 4. 유틸리티 함수
def parse_html_to_json(html_content: str) -> List[Dict[str, Any]]:
    if not html_content: return []
    try:
        soup = BeautifulSoup(html_content, "html.parser")
        element = soup.find('div', class_="ql-editor") or soup.body or soup

        def formal_parse(elem):
            local_blocks = []
            if hasattr(elem, 'contents'):
                for child in elem.children:
                    if child.name is None: continue
                    if child.name in ['ul', 'ol']:
                        local_blocks.append(
                            {"id": f"node_{uuid.uuid4().hex[:8]}", "type": child.name, "children": formal_parse(child)})
                    else:
                        inner_content = "";
                        sub_blocks = []
                        for grandchild in child.contents:
                            if getattr(grandchild, 'name', None) in ['ul', 'ol']:
                                sub_blocks = formal_parse(grandchild)
                            else:
                                inner_content += str(grandchild)
                        block = {"id": f"node_{uuid.uuid4().hex[:8]}", "type": child.name,
                                 "content": inner_content.strip()}
                        if sub_blocks: block["children"] = sub_blocks
                        local_blocks.append(block)
            return local_blocks if local_blocks else None

        result = formal_parse(element)
        return result if result else []
    except Exception as e:
        st.error(f"HTML 파싱 오류: {e}")
        return []


async def call_chatbot_api(
    action: str,
    query: Optional[str] = None,
    document_html: Optional[str] = None,
    json_document: Optional[List[Dict[str, Any]]] = None,
    topic_id: Optional[str] = None,
    negative_id: Optional[str] = None,
) -> Dict[str, Any]:
    try:
        payload = {"thread_id": st.session_state.user_id, "action": action}
        if query is not None:
            payload["query"] = query
        if document_html is not None:
            payload["document"] = document_html
        if json_document is not None:
            payload["json_document"] = json_document
        if topic_id is not None:
            payload["topic_id"] = topic_id
        if negative_id is not None:
            payload["negative_id"] = negative_id
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(CHATBOT_API_URL, json=payload)
            response.raise_for_status()
            return response.json()
    except Exception as e:
        st.error(f"API 호출 오류: {e}")
        return {"status": "error", "message": str(e)}


def display_chat_message(role: str, content: str):
    bg = "#007bff" if role == "user" else "#f0f0f0"
    color = "white" if role == "user" else "#333"
    align = "right" if role == "user" else "left"
    st.markdown(
        f'<div style="text-align: {align}; margin: 10px 0;"><div style="display: inline-block; background-color: {bg}; color: {color}; padding: 10px 15px; border-radius: 18px; max-width: 80%; text-align: left;">{content}</div></div>',
        unsafe_allow_html=True)


# 5. UI 렌더링 함수들
def display_topic_selection(data: Dict):
    final_response = data.get("data", {}).get("final_response", []) if isinstance(data.get("data"), dict) else []
    if not final_response and "final_response" in data: final_response = data["final_response"]

    if final_response:
        st.markdown("### 📌 주제문을 선택해주세요")
        topic_options = []
        topic_map = {}
        for idx, topic in enumerate(final_response):
            text = topic.get("main_topic_sentence", topic.get("topic", ""))
            tid = topic.get("key_id", str(uuid.uuid4())[:8])
            label = f"주제 {idx + 1}: {text[:100]}..."
            topic_options.append(label)
            topic_map[label] = {"id": tid, "text": text}

        selected = st.radio("👇 원하는 주제 선택", options=topic_options, key="radio_topic", index=None)
        if selected:
            info = topic_map[selected]
            st.session_state.selected_topic_text = info["text"]
            st.session_state.chat_history.append({"role": "user", "content": f"선택 주제: {info['text']}"})
            with st.spinner("부정문을 분석하고 있습니다..."):
                result = asyncio.run(call_chatbot_api(action="selection_main_topic", topic_id=info["id"]))
                st.session_state.current_response_type = result.get("response_type")
                st.session_state.current_response_data = result
                # 부정문 선정 결과를 챗 기록에 봇 응답으로 추가
                if result.get("response_type") == "selection_negative_sentence":
                    data_inner = result.get("data", {}) or {}
                    fr = (data_inner.get("final_response") if isinstance(data_inner, dict) else None) or {}
                    neg_list = fr.get("negative_sentence_list", []) if isinstance(fr, dict) else []
                    if neg_list:
                        bot_msg = f"**주제와 어긋나는 문장 {len(neg_list)}개를 찾았습니다.**\n\n"
                        for i, s in enumerate(neg_list, 1):
                            bot_msg += f"{i}. {s}\n"
                        st.session_state.chat_history.append({"role": "assistant", "content": bot_msg.strip()})
                st.rerun()


def _get_negative_response(data: Dict) -> tuple:
    """data에서 부정문 응답(final_response 내 negative_sentence_list 등) 추출."""
    inner = data.get("data", data) or {}
    if not isinstance(inner, dict):
        return [], [], ""
    fr = inner.get("final_response", {}) or {}
    if not isinstance(fr, dict):
        return [], [], ""
    neg_sentences = fr.get("negative_sentence_list", []) or []
    neg_ids = fr.get("negative_id_list", []) or []
    highlighted_html = fr.get("highlighted_html", "") or ""
    # 길이 맞추기 (id가 부족하면 인덱스로 채움)
    while len(neg_ids) < len(neg_sentences):
        neg_ids.append(str(len(neg_ids)))
    return neg_sentences, neg_ids, highlighted_html


def _get_edit_result_html(data: Dict) -> str:
    """data에서 편집 결과 HTML 추출."""
    inner = data.get("data", data) or {}
    if not isinstance(inner, dict):
        return ""
    # final_response가 편집된 HTML 문자열인 경우
    fr = inner.get("final_response", "")
    if isinstance(fr, str) and fr.strip():
        return fr
    # result 필드에 있는 경우
    res = inner.get("result", "")
    if isinstance(res, str) and res.strip():
        return res
    return ""


def display_negative_selection(data: Dict):
    neg_sentences, neg_ids, _ = _get_negative_response(data)

    if neg_sentences:
        st.markdown(f"🤖 **아래 문장 중 수정할 항목을 선택하세요.**")
        for idx, (nid, sen) in enumerate(zip(neg_ids, neg_sentences)):
            if st.button(f"🚩 문장 {idx + 1}: {sen[:80]}{'…' if len(sen) > 80 else ''}", key=f"btn_neg_{idx}_{nid}", use_container_width=True):
                st.session_state.chat_history.append({"role": "user", "content": f"수정 요청: {sen}"})
                with st.spinner("문서를 수정하는 중..."):
                    result = asyncio.run(call_chatbot_api(action="selection_negative_topic", negative_id=str(nid)))
                    st.session_state.current_response_type = result.get("response_type")
                    st.session_state.current_response_data = result
                    st.rerun()
    else:
        st.success("✅ 어긋나는 문장이 없습니다!")


def display_edit_result(data: Dict):
    """편집 결과: 수정 목록(list) 또는 생성된 HTML 문자열."""
    data_inner = data.get("data", data)
    res = data_inner.get("result") if isinstance(data_inner, dict) else None
    if res is None:
        return
    if isinstance(res, str) and res.strip().startswith("<"):
        st.success("✅ 수정 완료 (HTML)")
        st.components.v1.html(res, height=400, scrolling=True)
    elif isinstance(res, list) and res:
        st.success("✅ 수정 완료!")
        for item in res:
            st.markdown(f"**결과:** {item.get('editted_sentence', str(item))}")


# 6. 메인 레이아웃
def main():
    st.markdown("### 🎯 SHOW-GY 문서 마법사")
    st.divider()
    col_left, col_right = st.columns([2, 1])

    with col_left:
        st.markdown("#### 📄 문서 초안")
        
        # 현재 응답 데이터에서 HTML 추출
        display_html = ""
        if st.session_state.current_response_data:
            rtype = st.session_state.current_response_type
            data = st.session_state.current_response_data
            
            # 부정문 선정 단계: highlighted_html (빨간 밑줄 표시)
            if rtype == "selection_negative_sentence":
                neg_list, _, highlighted_html = _get_negative_response(data)
                if highlighted_html:
                    display_html = highlighted_html
                if neg_list:
                    st.error(f"🚨 부정문 {len(neg_list)}개 감지 - 빨간 밑줄로 표시됨")
                    with st.expander("감지된 목록", expanded=False):
                        for s in neg_list: st.markdown(f"- {s}")
            
            # 편집 완료 단계: 수정된 HTML
            elif rtype == "final_edit":
                edit_html = _get_edit_result_html(data)
                if edit_html:
                    display_html = edit_html
                    st.success("✅ 수정 완료! 아래에서 결과를 확인하세요.")
        
        # HTML이 있으면 렌더링, 없으면 텍스트 에디터
        if display_html:
            st.markdown("**📌 미리보기 (수정 사항 반영)**")
            st.components.v1.html(
                f'<div style="font-family: sans-serif; padding: 10px; border: 1px solid #ddd; border-radius: 8px; background: white;">{display_html}</div>',
                height=450,
                scrolling=True
            )
            with st.expander("원본 HTML 코드 보기"):
                st.code(display_html, language="html")
        else:
            doc = st.text_area("내용 입력", value=st.session_state.document_html, height=500, key="editor")
            if doc != st.session_state.document_html:
                st.session_state.document_html = doc
                st.session_state.document_json = parse_html_to_json(doc)

    with col_right:
        tab1, _, _ = st.tabs(["🤖 챗봇", "💬 피드백", "📚 참고자료"])
        with tab1:
            chat_box = st.container()
            with chat_box:
                if not st.session_state.chat_history: display_chat_message("assistant",
                                                                           "분석을 시작하려면 아래 버튼을 누르거나 질문을 입력하세요.")
                for m in st.session_state.chat_history: display_chat_message(m["role"], m["content"])

                if st.session_state.current_response_data:
                    data = st.session_state.current_response_data
                    rtype = st.session_state.current_response_type

                    if st.session_state.selected_topic_text:
                        st.info(f"🎯 **선택 주제:** {st.session_state.selected_topic_text}")

                    neg_sentences, _, _ = _get_negative_response(data)
                    if rtype == "selection_negative_sentence" or neg_sentences:
                        display_negative_selection(data)
                    elif rtype == "final_edit":
                        display_edit_result(data)
                    elif not st.session_state.selected_topic_text:
                        display_topic_selection(data)

            u_input = st.text_input("메시지 입력", key="u_input")
            btn_col1, btn_col2 = st.columns(2)
            with btn_col1:
                if st.button("📤 분석 전송", use_container_width=True, type="primary"):
                    st.session_state.chat_history.append({"role": "user", "content": u_input or "문서 분석해줘"})
                    # API는 json_document(파싱된 트리)로 문서를 처리함. 없으면 html_list=[] 로 동작.
                    doc_json = st.session_state.document_json or parse_html_to_json(st.session_state.document_html or "")
                    with st.spinner("분석 중..."):
                        res = asyncio.run(call_chatbot_api(
                            action="first",
                            query=u_input or "문서 분석해줘",
                            document_html=st.session_state.document_html or "",
                            json_document=doc_json,
                        ))
                        st.session_state.current_response_type, st.session_state.current_response_data = res.get(
                            "response_type"), res
                        st.rerun()
            with btn_col2:
                if st.button("🔄 초기화", use_container_width=True):
                    # 인덴트 에러 방지를 위해 명시적으로 줄 나눔
                    for k in ["chat_history", "current_response_type", "current_response_data", "selected_topic_text"]:
                        if k == "chat_history":
                            st.session_state[k] = []
                        else:
                            st.session_state[k] = None
                    st.rerun()


if __name__ == "__main__":
    main()