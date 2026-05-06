'use client';

import { useApiPolling } from '@/hooks/useApiPolling';
import { fetchMetricsText } from '@/lib/admin-api';
import { parsePrometheus, estimateHistogramQuantile } from '@/lib/metrics-parser';

function Card({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-lg border bg-white px-4 py-3">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-1 text-2xl font-bold">{value}</div>
      {sub && <div className="text-xs text-gray-400">{sub}</div>}
    </div>
  );
}

export default function ChatbotAnalytics() {
  const { data: samples, error } = useApiPolling(
    async () => parsePrometheus(await fetchMetricsText()),
    5000,
  );

  if (error) {
    return <div className="text-red-600 text-sm">메트릭 조회 실패: {error.message}</div>;
  }
  if (!samples) {
    return <div className="text-gray-500 text-sm">로딩...</div>;
  }

  // 챗봇 path prefix로 필터
  const chatbotSamples = samples.filter(
    (s) => s.name === 'request_count_total' && (s.labels.path || '').includes('/chatbot'),
  );
  const chatbotTotal = chatbotSamples.reduce((acc, s) => acc + s.value, 0);
  const chatbot5xx = chatbotSamples
    .filter((s) => s.labels.status?.startsWith('5'))
    .reduce((acc, s) => acc + s.value, 0);
  const p95Sec = estimateHistogramQuantile(samples, 'request_duration_seconds', 0.95);
  const p95Ms = p95Sec * 1000;

  // 경로별 빈도 top 5
  const byPath = new Map<string, number>();
  for (const s of chatbotSamples) {
    const path = s.labels.path || '?';
    byPath.set(path, (byPath.get(path) || 0) + s.value);
  }
  const topPaths = [...byPath.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-3">
        <Card label="챗봇 호출 총합" value={chatbotTotal.toLocaleString()} />
        <Card
          label="챗봇 5xx"
          value={chatbot5xx.toLocaleString()}
          sub={chatbotTotal > 0 ? `${((chatbot5xx / chatbotTotal) * 100).toFixed(2)}%` : undefined}
        />
        <Card label="전체 p95 (참조)" value={`${p95Ms.toFixed(0)}ms`} />
      </div>

      <div className="rounded-lg border bg-white p-4">
        <h3 className="text-sm font-semibold mb-2">챗봇 엔드포인트 호출 빈도 Top 5</h3>
        <table className="w-full text-xs">
          <thead className="text-gray-500">
            <tr>
              <th className="text-left py-1">경로</th>
              <th className="text-right py-1">호출 수</th>
            </tr>
          </thead>
          <tbody>
            {topPaths.length === 0 ? (
              <tr>
                <td colSpan={2} className="text-center py-3 text-gray-400">
                  챗봇 호출 데이터 없음
                </td>
              </tr>
            ) : (
              topPaths.map(([path, count]) => (
                <tr key={path} className="border-t">
                  <td className="py-1.5 font-mono">{path}</td>
                  <td className="py-1.5 text-right font-mono">{count.toLocaleString()}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-gray-400">
        * 모델별 latency / 토큰 사용량 / 에러 분류는 Phase 3에서 추가됩니다.
      </p>
    </div>
  );
}
