"""기존 룰베이스 LangGraph 흐름 (주제문 → 부정문 → 편집) 진입 도구들.

2026-05-30 이후 통합 그래프에서 *기본 도구 카탈로그에서 제외*.
이유: dispatcher (Claude Haiku 4.5) 자유 대화가 동일 분석을 더 빠르고 자연스럽게 처리.

코드는 보존 — 다음 중 어느 결정이든 가능:
- 캡스톤 시연 시 "rule-based + agent 두 모드" 비교 데모로 활용
- 향후 explicit UI 버튼으로 트리거하는 경로로 복귀
- 또는 별도 PR 에서 완전 삭제

복귀 방법: 각 도구 파일을 `chatbot/agents/tools/` 직속으로 다시 옮기고
`chatbot/agents/tools/__init__.py` 의 TOOLS 리스트에 추가 + `dispatcher_agent.py` 의
system prompt 와 키워드 게이트 복원.
"""
