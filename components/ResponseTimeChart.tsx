'use client';

import { useEffect, useState } from 'react';
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts';
import { estimateHistogramQuantile, type MetricSample } from '@/lib/metrics-parser';

interface Props {
  samples: MetricSample[];
}

interface Point {
  t: string;
  p50: number;
  p95: number;
}

const MAX_POINTS = 60; // 5초 × 60 = 5분 윈도우

export function ResponseTimeChart({ samples }: Props) {
  const [series, setSeries] = useState<Point[]>([]);

  useEffect(() => {
    if (samples.length === 0) return;
    const p50 = estimateHistogramQuantile(samples, 'request_duration_seconds', 0.5) * 1000;
    const p95 = estimateHistogramQuantile(samples, 'request_duration_seconds', 0.95) * 1000;
    const t = new Date().toLocaleTimeString('ko-KR', { hour12: false });
    setSeries((prev) => {
      const next = [...prev, { t, p50, p95 }];
      return next.slice(-MAX_POINTS);
    });
  }, [samples]);

  return (
    <div className="rounded-lg border bg-white p-4">
      <h3 className="text-sm font-semibold mb-2">응답 시간 추세 (최근 {MAX_POINTS} 포인트, ms)</h3>
      <div style={{ width: '100%', height: 200 }}>
        <ResponsiveContainer>
          <LineChart data={series}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="t" tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Line type="monotone" dataKey="p50" stroke="#3b82f6" dot={false} name="p50" />
            <Line type="monotone" dataKey="p95" stroke="#ef4444" dot={false} name="p95" />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
