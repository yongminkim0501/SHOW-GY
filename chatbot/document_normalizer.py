import json
import re
import uuid
from html import escape
from typing import Any, Dict, List

from bs4 import BeautifulSoup, Tag

from schemas.schema import ChatRequest

LINE_ATTR_KEYS = {"header", "list", "blockquote", "code-block", "align"}
SELF_CLOSING_TAGS = {"img", "br"}


def _new_node_id() -> str:
    return f"node_{uuid.uuid4().hex[:8]}"


def _normalize_attrs(raw_attrs: Any) -> Dict[str, Any]:
    return raw_attrs if isinstance(raw_attrs, dict) else {}


def _split_delta_attrs(raw_attrs: Any) -> tuple[Dict[str, Any], Dict[str, Any]]:
    attrs = _normalize_attrs(raw_attrs)
    line_attrs = {key: value for key, value in attrs.items() if key in LINE_ATTR_KEYS}
    inline_attrs = {key: value for key, value in attrs.items() if key not in LINE_ATTR_KEYS}
    return line_attrs, inline_attrs


def _render_html_attrs(attrs: Dict[str, Any] | None) -> str:
    if not attrs:
        return ""

    rendered: list[str] = []
    for key, value in attrs.items():
        if value in (None, False, ""):
            continue
        if value is True:
            rendered.append(key)
            continue
        rendered.append(f'{key}="{escape(str(value), quote=True)}"')

    if not rendered:
        return ""
    return " " + " ".join(rendered)


def _render_style(style_map: Dict[str, Any]) -> str:
    parts = [f"{key}: {value}" for key, value in style_map.items() if value not in (None, "")]
    return "; ".join(parts)


def _inline_style_from_attrs(attrs: Dict[str, Any]) -> Dict[str, Any]:
    style_map: Dict[str, Any] = {}
    if attrs.get("color"):
        style_map["color"] = attrs["color"]
    if attrs.get("font"):
        style_map["font-family"] = attrs["font"]
    if attrs.get("size"):
        style_map["font-size"] = attrs["size"]
    return style_map


def _wrap_inline_text(text: str, attrs: Dict[str, Any]) -> str:
    if not text:
        return ""

    rendered = escape(text)
    style = _render_style(_inline_style_from_attrs(attrs))
    if style:
        rendered = f'<span style="{escape(style, quote=True)}">{rendered}</span>'
    if attrs.get("underline"):
        rendered = f"<u>{rendered}</u>"
    if attrs.get("italic"):
        rendered = f"<em>{rendered}</em>"
    if attrs.get("bold"):
        rendered = f"<strong>{rendered}</strong>"
    if attrs.get("link"):
        href = escape(str(attrs["link"]), quote=True)
        rendered = f'<a href="{href}">{rendered}</a>'
    return rendered


def _embed_placeholder(inserted: Dict[str, Any]) -> str:
    if "image" in inserted:
        return "\uFFFC"
    if "sg-math-block" in inserted:
        return "\uFFFC"
    if "table" in inserted:
        return "\uFFFC"
    return "\uFFFC"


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
            parts.append(_embed_placeholder(inserted))
    return "".join(parts)


def _finalize_line(segments: List[str], line_attrs: Dict[str, Any]) -> Dict[str, Any]:
    inner_html = "".join(segments).strip()
    if not inner_html:
        inner_html = "<br>"

    align = line_attrs.get("align")
    style = _render_style({"text-align": align} if align else {})
    common_attrs: Dict[str, Any] = {"style": style} if style else {}

    if line_attrs.get("list"):
        list_type = "ordered" if str(line_attrs["list"]).lower() == "ordered" else "bullet"
        list_attrs = dict(common_attrs)
        list_attrs["data-list"] = list_type
        return {
            "kind": "list-item",
            "list_type": list_type,
            "attrs": list_attrs,
            "inner_html": inner_html,
        }

    if line_attrs.get("code-block"):
        return {
            "kind": "block",
            "tag": "pre",
            "attrs": common_attrs,
            "inner_html": f"<code>{inner_html}</code>",
        }

    if line_attrs.get("blockquote"):
        return {
            "kind": "block",
            "tag": "blockquote",
            "attrs": common_attrs,
            "inner_html": inner_html,
        }

    header = line_attrs.get("header")
    if header:
        try:
            level = max(1, min(int(header), 6))
        except (TypeError, ValueError):
            level = 1
        return {
            "kind": "block",
            "tag": f"h{level}",
            "attrs": common_attrs,
            "inner_html": inner_html,
        }

    return {
        "kind": "block",
        "tag": "p",
        "attrs": common_attrs,
        "inner_html": inner_html,
    }


def _render_special_embed(inserted: Dict[str, Any], attrs: Dict[str, Any]) -> Dict[str, Any]:
    if "image" in inserted:
        html_attrs = {"src": inserted.get("image", "")}
        return {"kind": "raw_html", "html": f"<img{_render_html_attrs(html_attrs)} />"}

    if "sg-math-block" in inserted:
        raw_value = inserted.get("sg-math-block")
        if isinstance(raw_value, str):
            visible_value = raw_value
            payload = raw_value
        else:
            payload = json.dumps(raw_value, ensure_ascii=False)
            visible_value = payload
        block_attrs = {
            "data-format": "sg-math-block",
            "data-value": payload,
        }
        return {
            "kind": "raw_html",
            "html": f'<div{_render_html_attrs(block_attrs)}><code>{escape(visible_value)}</code></div>',
        }

    if "table" in inserted:
        raw_value = inserted.get("table")
        if isinstance(raw_value, str) and "<table" in raw_value:
            return {"kind": "raw_html", "html": raw_value}

        payload = raw_value if isinstance(raw_value, str) else json.dumps(raw_value, ensure_ascii=False)
        block_attrs = {
            "data-format": "table",
            "data-value": payload,
        }
        return {
            "kind": "raw_html",
            "html": f'<div{_render_html_attrs(block_attrs)}>표 블록</div>',
        }

    payload = json.dumps(inserted, ensure_ascii=False)
    return {
        "kind": "raw_html",
        "html": f'<div data-format="unknown-embed" data-value="{escape(payload, quote=True)}">지원되지 않는 블록</div>',
    }


def _ops_to_blocks(ops: List[Dict[str, Any]] | None) -> List[Dict[str, Any]]:
    if not ops:
        return []

    blocks: list[dict[str, Any]] = []
    current_segments: list[str] = []

    for op in ops:
        if not isinstance(op, dict):
            continue

        inserted = op.get("insert")
        line_attrs, inline_attrs = _split_delta_attrs(op.get("attributes"))

        if isinstance(inserted, str):
            parts = inserted.split("\n")
            for idx, part in enumerate(parts):
                if part:
                    current_segments.append(_wrap_inline_text(part, inline_attrs))
                if idx < len(parts) - 1:
                    blocks.append(_finalize_line(current_segments, line_attrs))
                    current_segments = []
            continue

        if isinstance(inserted, dict):
            if current_segments:
                blocks.append(_finalize_line(current_segments, {}))
                current_segments = []
            blocks.append(_render_special_embed(inserted, inline_attrs))

    if current_segments:
        blocks.append(_finalize_line(current_segments, {}))

    return blocks


def _render_blocks_to_html(blocks: List[Dict[str, Any]]) -> str:
    if not blocks:
        return '<div class="ql-editor"><p><br></p></div>'

    html_parts = ['<div class="ql-editor">']
    open_list: str | None = None

    def close_list():
        nonlocal open_list
        if open_list:
            html_parts.append(f"</{open_list}>")
            open_list = None

    for block in blocks:
        kind = block.get("kind")

        if kind == "list-item":
            list_tag = "ol" if block.get("list_type") == "ordered" else "ul"
            if open_list != list_tag:
                close_list()
                html_parts.append(f"<{list_tag}>")
                open_list = list_tag
            html_parts.append(
                f'<li{_render_html_attrs(block.get("attrs"))}>{block.get("inner_html", "<br>")}</li>'
            )
            continue

        close_list()
        if kind == "raw_html":
            html_parts.append(block.get("html", ""))
            continue

        tag = block.get("tag", "p")
        html_parts.append(
            f'<{tag}{_render_html_attrs(block.get("attrs"))}>{block.get("inner_html", "<br>")}</{tag}>'
        )

    close_list()
    html_parts.append("</div>")
    return "".join(html_parts)


def delta_ops_to_html(ops: List[Dict[str, Any]] | None, *, fallback_text: str = "") -> str:
    blocks = _ops_to_blocks(ops)
    if blocks:
        return _render_blocks_to_html(blocks)

    plain_text = delta_ops_to_plain_text(ops).strip("\n")
    if not plain_text:
        plain_text = (fallback_text or "").strip()

    if not plain_text:
        return '<div class="ql-editor"><p><br></p></div>'

    paragraphs = []
    for raw_line in plain_text.splitlines():
        line = raw_line.rstrip()
        paragraphs.append(f"<p>{escape(line) if line else '<br>'}</p>")
    return f'<div class="ql-editor">{"".join(paragraphs)}</div>'


def _extract_tag_attrs(tag: Tag) -> Dict[str, Any] | None:
    attrs: Dict[str, Any] = {}
    for key, value in tag.attrs.items():
        if isinstance(value, list):
            attrs[key] = " ".join(str(item) for item in value)
        elif value is True:
            attrs[key] = True
        elif value not in (None, ""):
            attrs[key] = str(value)
    return attrs or None


def parse_html_to_tree(html_content: str) -> List[Dict[str, Any]]:
    if not html_content:
        return []

    soup = BeautifulSoup(html_content, "html.parser")
    element = soup.find("div", class_="ql-editor") or soup.body or soup

    def formal_parse(elem: Tag) -> List[Dict[str, Any]]:
        local_blocks: List[Dict[str, Any]] = []
        if not hasattr(elem, "contents"):
            return local_blocks

        for child in elem.children:
            if not isinstance(child, Tag):
                continue

            attrs = _extract_tag_attrs(child)
            block: Dict[str, Any] = {
                "id": _new_node_id(),
                "type": child.name,
            }
            if attrs:
                block["attrs"] = attrs

            if child.name in SELF_CLOSING_TAGS:
                block["content"] = ""
                local_blocks.append(block)
                continue

            if child.name in {"ul", "ol"}:
                block["children"] = formal_parse(child)
                local_blocks.append(block)
                continue

            inner_content = ""
            sub_blocks: List[Dict[str, Any]] = []
            for grandchild in child.contents:
                if isinstance(grandchild, Tag) and grandchild.name in {"ul", "ol"}:
                    sub_blocks.extend(formal_parse(grandchild))
                else:
                    inner_content += str(grandchild)

            if inner_content.strip():
                block["content"] = inner_content.strip()
            else:
                block["content"] = ""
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
