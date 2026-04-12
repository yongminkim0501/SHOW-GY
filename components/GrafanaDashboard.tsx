'use client';

import { useState } from 'react';

const GRAFANA_BASE = process.env.NEXT_PUBLIC_GRAFANA_URL || 'http://localhost:3000';

const panels = [
  { title: 'EC2 CPU / 메모리', panelId: 1 },
  { title: 'Backend API 요청수 / 응답시간', panelId: 3 },
  { title: 'AI 서버 응답시간', panelId: 5 },
  { title: '사용자별 요청수', panelId: 7 },
  { title: 'API 엔드포인트별 호출수', panelId: 8 },
  { title: 'MariaDB 커넥션 / QPS', panelId: 13 },
  { title: 'Redis 메모리 / 처리량', panelId: 15 },
  { title: '디스크 / 네트워크', panelId: 17 },
];

export function GrafanaDashboard() {
  const [timeRange, setTimeRange] = useState('1h');

  const embedUrl = (panelId: number) =>
    `${GRAFANA_BASE}/d-solo/show-gy-main/show-gy-monitoring?orgId=1&panelId=${panelId}&from=now-${timeRange}&to=now&theme=light`;

  return (
    <div className="container mx-auto p-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-gray-700">인프라 모니터링</h2>
          <p className="text-gray-500 text-sm mt-1">Prometheus + Grafana 기반 EC2 인스턴스 실시간 모니터링</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm text-gray-500">기간:</span>
          {['15m', '1h', '6h', '24h', '7d'].map((t) => (
            <button
              key={t}
              onClick={() => setTimeRange(t)}
              className={`px-3 py-1 text-xs rounded-md ${
                timeRange === t ? 'bg-gray-900 text-white' : 'bg-white border border-gray-200 text-gray-600 hover:bg-gray-50'
              }`}
            >
              {t}
            </button>
          ))}
          <a
            href={`${GRAFANA_BASE}/d/show-gy-main`}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-2 px-3 py-1 text-xs bg-blue-50 text-blue-700 border border-blue-200 rounded-md hover:bg-blue-100"
          >
            Grafana 전체 대시보드
          </a>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {panels.map((panel) => (
          <div key={panel.panelId} className="bg-white rounded-lg border border-gray-200 overflow-hidden">
            <div className="px-4 py-2 border-b border-gray-100">
              <h3 className="text-sm font-medium text-gray-600">{panel.title}</h3>
            </div>
            <iframe
              src={embedUrl(panel.panelId)}
              width="100%"
              height="250"
              frameBorder="0"
              className="bg-white"
            />
          </div>
        ))}
      </div>

      <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 text-sm text-amber-800">
        <strong>설정 필요:</strong> Grafana가 실행 중이어야 iframe이 표시됩니다.
        <code className="ml-1 bg-amber-100 px-1 rounded">NEXT_PUBLIC_GRAFANA_URL</code> 환경변수로 Grafana 주소를 지정하세요.
      </div>
    </div>
  );
}
