'use client';

import { useMemo } from 'react';
import { useApiPolling } from '@/hooks/useApiPolling';
import { adminFetch, fetchMetricsText } from '@/lib/admin-api';
import { parsePrometheus, type MetricSample } from '@/lib/metrics-parser';
import { StatsCards } from './StatsCards';
import { ResponseTimeChart } from './ResponseTimeChart';
import { LogTable } from './LogTable';

interface RecentCallsResponse {
  status: string;
  count: number;
  data: Array<{
    id: string;
    ts: string;
    method: string;
    path: string;
    query: string;
    status_code: string;
    duration_ms: string;
    user_id: string;
    client_ip: string;
  }>;
}

export default function MonitorDashboard() {
  const metricsState = useApiPolling<MetricSample[]>(
    async () => parsePrometheus(await fetchMetricsText()),
    5000,
  );

  const callsState = useApiPolling<RecentCallsResponse>(
    () => adminFetch<RecentCallsResponse>('/api/v1/admin/recent-calls?limit=200'),
    5000,
  );

  const errorMessage = useMemo(() => {
    const errs: string[] = [];
    if (metricsState.error) errs.push(`/metrics: ${metricsState.error.message}`);
    if (callsState.error) errs.push(`/recent-calls: ${callsState.error.message}`);
    return errs.length ? errs.join(' · ') : null;
  }, [metricsState.error, callsState.error]);

  return (
    <div className="space-y-4">
      {errorMessage && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          {errorMessage}
        </div>
      )}
      <StatsCards samples={metricsState.data ?? []} />
      <ResponseTimeChart samples={metricsState.data ?? []} />
      <LogTable calls={callsState.data?.data ?? []} lastUpdated={callsState.lastUpdated} />
    </div>
  );
}
