# show-gy-admin 현황

> 최종 업데이트: 2026-04-15 | 브랜치: `temp/0412`

## 기술 스택
- Next.js (app router) + TypeScript + Tailwind CSS
- Grafana iframe 임베드
- /metrics 텍스트 파싱 (자체 챗봇 메트릭)

## 4개 탭 구성

| 탭 | 컴포넌트 | 설명 |
|---|---|---|
| API 모니터링 | `MonitorDashboard.tsx` | WebSocket 실시간 API 로그 (미구현 — WebSocket 엔드포인트 없음) |
| 인프라 Grafana | `GrafanaDashboard.tsx` | Grafana iframe 임베드 |
| 챗봇 분석 | `ChatbotAnalytics.tsx` | /metrics 텍스트 파싱으로 prompt_call_count 등 표시 |
| 프롬프트/모델 설정 | `SystemConfig.tsx` | 프롬프트/모델/검색/인프라 정적 표시 |

## 알려진 이슈
- API 모니터링 탭: WebSocket(`ws://localhost:8000/admin/ws/monitor`) 연결 → 백엔드에 해당 엔드포인트 없음 → 항상 disconnected
- 대안: Prometheus polling으로 전환 권장

## 환경변수
```
NEXT_PUBLIC_BACKEND_METRICS_URL — 백엔드 /metrics URL
NEXT_PUBLIC_GRAFANA_URL — Grafana 대시보드 URL
```

## 실행
```bash
npm run dev    # localhost:3000 (또는 3001)
npm run build  # 프로덕션 빌드
```
