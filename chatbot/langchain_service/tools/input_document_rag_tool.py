import re
from typing import Any

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from core.config import settings

CHUNK_SIZE = 900
CHUNK_OVERLAP = 150
DEFAULT_TOP_K = 4


def normalize_input_document_text(value: Any) -> str:
    if value is None:
        return ""

    if not isinstance(value, str):
        value = str(value)

    value = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", value, flags=re.IGNORECASE | re.DOTALL)
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"&nbsp;?", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _extract_input_doc_items(input_docs: list[dict]) -> list[Document]:
    documents: list[Document] = []

    for idx, item in enumerate(input_docs or []):
        if not isinstance(item, dict):
            continue

        raw_content = (
            item.get("content")
            or item.get("text_preview")
            or item.get("text")
            or item.get("document")
            or ""
        )
        normalized = normalize_input_document_text(raw_content)
        if not normalized:
            continue

        source = item.get("source") or f"input_doc_{idx}"
        documents.append(
            Document(
                page_content=normalized,
                metadata={
                    "source": source,
                    "doc_index": idx,
                },
            )
        )

    return documents


def has_input_documents(input_docs: list[dict]) -> bool:
    return len(_extract_input_doc_items(input_docs)) > 0


def extract_input_document_seed_texts(
    input_docs: list[dict],
    *,
    max_items: int = 3,
    max_length: int = 700,
) -> list[str]:
    seed_texts: list[str] = []
    for document in _extract_input_doc_items(input_docs)[:max_items]:
        seed_texts.append(document.page_content[:max_length])
    return seed_texts


def _split_input_documents(input_docs: list[dict]) -> list[Document]:
    source_documents = _extract_input_doc_items(input_docs)
    if not source_documents:
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    split_documents = splitter.split_documents(source_documents)

    for idx, document in enumerate(split_documents):
        document.metadata["chunk_index"] = idx

    return split_documents


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[가-힣A-Za-z0-9_]+", (text or "").lower()))


def _lexical_retrieve(chunks: list[Document], query: str, top_k: int) -> list[Document]:
    if not chunks:
        return []

    query_tokens = _tokenize(query)
    if not query_tokens:
        return chunks[:top_k]

    scored_chunks: list[tuple[float, int, Document]] = []
    for chunk in chunks:
        content = chunk.page_content or ""
        chunk_tokens = _tokenize(content)
        overlap = len(query_tokens & chunk_tokens)
        frequency = sum(content.lower().count(token) for token in query_tokens)
        score = overlap * 2 + frequency
        scored_chunks.append((score, len(content), chunk))

    scored_chunks.sort(key=lambda item: (item[0], item[1]), reverse=True)
    selected = [chunk for score, _, chunk in scored_chunks if score > 0][:top_k]
    return selected or chunks[:top_k]


def _format_retrieved_chunks(chunks: list[Document]) -> list[str]:
    formatted_chunks: list[str] = []
    seen_contents: set[str] = set()

    for idx, chunk in enumerate(chunks, start=1):
        content = normalize_input_document_text(chunk.page_content)
        if not content or content in seen_contents:
            continue

        seen_contents.add(content)
        source = chunk.metadata.get("source", "input_document")
        chunk_index = chunk.metadata.get("chunk_index", idx - 1)
        formatted_chunks.append(
            f"[입력 문서 근거 {idx} | source={source} | chunk={chunk_index}] {content[:700]}"
        )

    return formatted_chunks


async def retrieve_input_document_context(
    input_docs: list[dict],
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
) -> list[str]:
    chunks = _split_input_documents(input_docs)
    if not chunks:
        return []

    normalized_query = normalize_input_document_text(query) or "문서 핵심 주제"

    if settings.OPEN_AI_API_KEY:
        try:
            embeddings = OpenAIEmbeddings(api_key=settings.OPEN_AI_API_KEY)
            vectorstore = FAISS.from_documents(documents=chunks, embedding=embeddings)
            retrieved_chunks = vectorstore.similarity_search(
                normalized_query,
                k=min(top_k, len(chunks)),
            )
            formatted = _format_retrieved_chunks(retrieved_chunks)
            if formatted:
                return formatted
        except Exception as exc:
            print(f"[input_document_rag_tool] 임베딩 검색 실패, lexical fallback 사용: {exc}")

    fallback_chunks = _lexical_retrieve(chunks, normalized_query, top_k=min(top_k, len(chunks)))
    return _format_retrieved_chunks(fallback_chunks)
