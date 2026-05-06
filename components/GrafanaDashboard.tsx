'use client';

const GRAFANA_URL = process.env.NEXT_PUBLIC_GRAFANA_URL || '';

export default function GrafanaDashboard() {
  if (!GRAFANA_URL) {
    return (
      <div className="rounded-lg border bg-yellow-50 border-yellow-200 p-6">
        <h3 className="font-semibold text-yellow-900">Grafana 미설정</h3>
        <p className="mt-2 text-sm text-yellow-800">
          <code className="bg-yellow-100 px-1 rounded">NEXT_PUBLIC_GRAFANA_URL</code> 환경변수를 설정하면
          여기에 Grafana 대시보드가 임베드됩니다.
        </p>
        <p className="mt-2 text-xs text-yellow-700">
          예:{' '}
          <code className="bg-yellow-100 px-1 rounded">
            http://localhost:3001/d/&lt;dashboard-uid&gt;?theme=dark&amp;kiosk
          </code>
        </p>
      </div>
    );
  }

  return (
    <div className="rounded-lg border overflow-hidden bg-white" style={{ height: '80vh' }}>
      <iframe
        src={GRAFANA_URL}
        style={{ width: '100%', height: '100%', border: 'none' }}
        title="Grafana Dashboard"
      />
    </div>
  );
}
