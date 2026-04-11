import re
import uuid
from html import escape
from typing import Any, Dict, List

from bs4 import BeautifulSoup

from schemas.schema import ChatRequest


def _new_node_id() -> str:
    return f"node_{uuid.uuid4().hex[:8]}"


def delta_ops_to_plain_text(ops: List[Dict[str, Any]] | None) -> str:
    if not ops:
        return ""

    parts: list[str] = []
    for op in ops:
        if not isinstance(op, dict):
            continue
        inserted = op.get("insert")
        if isinstance(inserted, str):
            parts.append(inserted)
        elif isinstance(inserted, dict):
            parts.append("\uFFFC")
    return "".join(parts)


def delta_ops_to_html(ops: List[Dict[str, Any]] | None, *, fallback_text: str = "") -> str:
    plain_text = delta_ops_to_plain_text(ops).strip("\n")
    if not plain_text:
        plain_text = (fallback_text or "").strip()

    if not plain_text:
        return '<div class="ql-editor"><p><br></p></div>'

    paragraphs: list[str] = []
    for raw_line in plain_text.splitlines():
        line = raw_line.rstrip()
        if not line:
            paragraphs.append("<p><br></p>")
            continue
        paragraphs.append(f"<p>{escape(line)}</p>")

    if not paragraphs:
        paragraphs.append("<p><br></p>")

    return f'<div class="ql-editor">{"".join(paragraphs)}</div>'


def parse_html_to_tree(html_content: str) -> List[Dict[str, Any]]:
    if not html_content:
        return []

    soup = BeautifulSoup(html_content, "html.parser")
    element = soup.find("div", class_="ql-editor") or soup.body or soup

    def formal_parse(elem) -> list[dict]:
        local_blocks: list[dict] = []
        if not hasattr(elem, "contents"):
            return local_blocks

        for child in elem.children:
            if child.name is None:
                continue

            if child.name in ["ul", "ol"]:
                local_blocks.append(
                    {
                        "id": _new_node_id(),
                        "type": child.name,
                        "children": formal_parse(child),
                    }
                )
                continue

            inner_content = ""
            sub_blocks: list[dict] = []
            for grandchild in child.contents:
                if getattr(grandchild, "name", None) in ["ul", "ol"]:
                    sub_blocks = formal_parse(grandchild)
                else:
                    inner_content += str(grandchild)

            block = {
                "id": _new_node_id(),
                "type": child.name,
                "content": inner_content.strip(),
            }
            if sub_blocks:
                block["children"] = sub_blocks
            local_blocks.append(block)

        return local_blocks

    return formal_parse(element)


def tree_to_plain_text(tree: List[Dict[str, Any]] | None) -> str:
    if not tree:
        return ""

    texts: list[str] = []

    def walk(nodes: List[Dict[str, Any]]):
        for node in nodes:
            if not isinstance(node, dict):
                continue
            content = node.get("content", "") or ""
            cleaned = re.sub(r"<br\s*/?>", " ", content)
            cleaned = re.sub(r"<[^>]+>", "", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if cleaned:
                texts.append(cleaned)
            children = node.get("children", [])
            if isinstance(children, list):
                walk(children)

    walk(tree)
    return "\n".join(texts)


def html_to_plain_text(html_content: str) -> str:
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def normalize_request_document(request: ChatRequest) -> Dict[str, Any]:
    if request.doc and request.doc.delta:
        delta_dict = request.doc.delta.model_dump()
        plain_text = delta_ops_to_plain_text(request.doc.delta.ops)
        if not plain_text and request.doc.text_preview:
            plain_text = request.doc.text_preview
        html = delta_ops_to_html(request.doc.delta.ops, fallback_text=request.doc.text_preview or "")
        tree = parse_html_to_tree(html)
        if not plain_text:
            plain_text = tree_to_plain_text(tree)
        return {
            "source": "delta",
            "original_delta": delta_dict,
            "plain_text": plain_text,
            "html": html,
            "tree": tree,
            "sentence_list": [line for line in plain_text.splitlines() if line.strip()],
        }

    html = request.document or ""
    tree = request.json_document or parse_html_to_tree(html)
    plain_text = tree_to_plain_text(tree) or html_to_plain_text(html)
    return {
        "source": "legacy",
        "original_delta": request.doc.delta.model_dump() if request.doc and request.doc.delta else None,
        "plain_text": plain_text,
        "html": html,
        "tree": tree,
        "sentence_list": [line for line in plain_text.splitlines() if line.strip()],
    }
