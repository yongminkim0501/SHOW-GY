'use client';

interface CallEntry {
  id: string;
  ts: string;
  method: string;
  path: string;
  query: string;
  status_code: string;
  duration_ms: string;
  user_id: string;
  client_ip: string;
}

interface Props {
  calls: CallEntry[];
  lastUpdated: Date | null;
}

function statusColor(status: string): string {
  const code = parseInt(status, 10);
  if (code >= 500) return 'text-red-600';
  if (code >= 400) return 'text-orange-600';
  if (code >= 300) return 'text-blue-600';
  return 'text-green-600';
}

function formatDuration(ms: string): string {
  const n = parseFloat(ms);
  if (!Number.isFinite(n)) return '-';
  if (n < 1000) return `${n.toFixed(0)}ms`;
  return `${(n / 1000).toFixed(2)}s`;
}

function formatTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString('ko-KR', { hour12: false });
  } catch {
    return iso;
  }
}

export function LogTable({ calls, lastUpdated }: Props) {
  return (
    <div className="rounded-lg border bg-white">
      <div className="flex items-center justify-between px-4 py-2 border-b">
        <h3 className="text-sm font-semibold">최근 API 호출 ({calls.length}건)</h3>
        {lastUpdated && (
          <span className="text-xs text-gray-500">
            {lastUpdated.toLocaleTimeString('ko-KR', { hour12: false })} 갱신
          </span>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="bg-gray-50 text-gray-600">
            <tr>
              <th className="px-3 py-2 text-left">시간</th>
              <th className="px-3 py-2 text-left">메소드</th>
              <th className="px-3 py-2 text-left">경로</th>
              <th className="px-3 py-2 text-right">상태</th>
              <th className="px-3 py-2 text-right">소요</th>
              <th className="px-3 py-2 text-left">사용자</th>
              <th className="px-3 py-2 text-left">IP</th>
            </tr>
          </thead>
          <tbody>
            {calls.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-gray-400">
                  로그 없음 (5초 후 자동 갱신)
                </td>
              </tr>
            ) : (
              calls.map((c) => (
                <tr key={c.id} className="border-t">
                  <td className="px-3 py-1.5 font-mono">{formatTime(c.ts)}</td>
                  <td className="px-3 py-1.5 font-mono">{c.method}</td>
                  <td className="px-3 py-1.5 font-mono">
                    {c.path}
                    {c.query && <span className="text-gray-400">?{c.query}</span>}
                  </td>
                  <td className={`px-3 py-1.5 text-right font-mono ${statusColor(c.status_code)}`}>
                    {c.status_code}
                  </td>
                  <td className="px-3 py-1.5 text-right font-mono">{formatDuration(c.duration_ms)}</td>
                  <td className="px-3 py-1.5">{c.user_id || '-'}</td>
                  <td className="px-3 py-1.5 font-mono text-gray-500">{c.client_ip || '-'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
