import markdown
import re
from bs4 import BeautifulSoup, NavigableString

def markdown_to_html(md_text: str) -> str:
    # mdx_math가 표 내부 수식을 잘 놓치므로, 확장 기능을 유지하되 설정을 보강합니다.
    extensions = ['extra', 'tables', 'mdx_math', 'nl2br']
    return markdown.markdown(md_text, extensions=extensions)

def html_to_delta(html_content: str) -> dict:
    soup = BeautifulSoup(html_content, 'html.parser')
    ops = []

    def parse_node(node, current_attributes=None):
        if current_attributes is None:
            current_attributes = {}

        for child in node.children:
            if isinstance(child, NavigableString):
                text = str(child)
                # [핵심] 만약 HTML에 변환되지 않은 $수식$이 남아있다면 여기서 직접 formula로 분리
                parts = re.split(r'(\$.*?\$)', text)
                for part in parts:
                    if part.startswith('$') and part.endswith('$'):
                        formula_content = part.strip('$')
                        ops.append({"insert": {"formula": formula_content}})
                    elif part:
                        ops.append({"insert": part, "attributes": current_attributes.copy()})
            
            # (기존 span.math 또는 script 처리 로직 유지)
            elif (child.name == 'span' and 'math' in child.get('class', [])) or \
                 (child.name == 'script' and 'math/tex' in child.get('type', '')):
                formula_content = child.get_text().strip('$')
                ops.append({"insert": {"formula": formula_content}})

            elif child.name == 'table':
                ops.append({"insert": "\n[Table Start]\n", "attributes": {"bold": True}})
                for row in child.find_all('tr'):
                    cols = row.find_all(['td', 'th'])
                    # 각 셀 내부를 다시 재귀적으로 파싱하여 수식 추출
                    for i, col in enumerate(cols):
                        parse_node(col, current_attributes)
                        if i < len(cols) - 1:
                            ops.append({"insert": " | "})
                    ops.append({"insert": "\n"})
                ops.append({"insert": "[Table End]\n", "attributes": {"bold": True}})
            
            # ... (이하 생략: strong, h1 등 기존 로직 동일) ...
            elif child.name in ['strong', 'b']:
                new_attrs = current_attributes.copy(); new_attrs['bold'] = True
                parse_node(child, new_attrs)
            elif child.name in ['h1', 'h2', 'h3']:
                parse_node(child, current_attributes)
                ops.append({"insert": "\n", "attributes": {"header": int(child.name[1])}})
            elif child.name in ['p', 'br']:
                parse_node(child, current_attributes)
                ops.append({"insert": "\n"})

    parse_node(soup)
    return {"ops": ops}