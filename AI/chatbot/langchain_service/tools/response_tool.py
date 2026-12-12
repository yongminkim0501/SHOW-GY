from pathlib import Path

from langchain.tools import tool
from langchain_community.document_loaders import PyMuPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

PDF_PATH = Path(__file__).resolve().parents[1] / "rag_document" / "Quill_Generation_Protocol_2026.pdf"


async def create_rag_(pdf_path: str | Path):
    loader = PyMuPDFLoader(str(pdf_path))
    docs = loader.load()
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=400,
        chunk_overlap=100,
        length_function=len,
        separators=[
            "</h1>", "</h2>", "</h3>",
            "</p>", "</ol>", "</li>",
            "\n\n", "\n", " ",
        ],
    )
    split_documents = text_splitter.split_documents(docs)

    embeddings = OpenAIEmbeddings()
    vectorstore = FAISS.from_documents(documents=split_documents, embedding=embeddings)

    return vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 3},
    )


@tool
async def get_retrieved_elements(query: str) -> list:
    """Quill 프로토콜 PDF에서 쿼리와 유사한 HTML 태그/스타일 조각을 검색해 반환합니다."""
    if not PDF_PATH.exists():
        return []

    retriever = await create_rag_(PDF_PATH)
    return retriever.invoke(query)


using_tools = [get_retrieved_elements]
