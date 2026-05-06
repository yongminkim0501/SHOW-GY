'use client';

import { sumCounter, estimateHistogramQuantile, type MetricSample } from '@/lib/metrics-parser';

interface Props {
  samples: MetricSample[];
}

function Card({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-lg border bg-white px-4 py-3">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-1 text-2xl font-bold">{value}</div>
      {sub && <div className="text-xs text-gray-400">{sub}</div>}
    </div>
  );
}

export function StatsCards({ samples }: Props) {
  const total = sumCounter(samples, 'request_count_total');
  const total5xx = ['500', '502', '503', '504'].reduce(
    (acc, s) => acc + sumCounter(samples, 'request_count_total', { status: s }),
    0,
  );
  const total4xx = ['400', '401', '403', '404', '422'].reduce(
    (acc, s) => acc + sumCounter(samples, 'request_count_total', { status: s }),
    0,
  );
  const p95Sec = estimateHistogramQuantile(samples, 'request_duration_seconds', 0.95);
  const p95Ms = p95Sec * 1000;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      <Card label="총 호출" value={total.toLocaleString()} />
      <Card
        label="5xx (서버 에러)"
        value={total5xx.toLocaleString()}
        sub={total > 0 ? `${((total5xx / total) * 100).toFixed(2)}%` : undefined}
      />
      <Card
        label="4xx (클라이언트 에러)"
        value={total4xx.toLocaleString()}
        sub={total > 0 ? `${((total4xx / total) * 100).toFixed(2)}%` : undefined}
      />
      <Card label="p95 latency" value={`${p95Ms.toFixed(0)}ms`} />
    </div>
  );
}
