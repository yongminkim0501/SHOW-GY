import re

# 1. 번호 리스트 패턴
_NUMBERED = re.compile(r"^\s*(?:\d+[\.\)]|[IVXLCDM]+[\.\)]|[a-zA-Z][\.\)])\s*")

# 2. 괄호 패턴
_PAREN = re.compile(r"\([^)\n]*\)")

# 3. 인용구 패턴
_QUOTE = re.compile(r"(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|“[^”]*”|‘[^’]*’)", re.DOTALL)

# 4. 불렛 포인트 패턴
_BULLET = re.compile(r"^\s*[-*•◦‣]\s+")