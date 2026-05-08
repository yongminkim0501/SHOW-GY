'use client';

import { useApiPolling } from '@/hooks/useApiPolling';
import { adminFetch } from '@/lib/admin-api';

interface RoutingSnapshot {
  status: string;
  data: {
    routing: Record<string, { backend: string; model: string }>;
    env: {
      LLM_PROVIDER: string;
      MODEL_BACKEND_DEFAULT: string;
      has_groq_key: boolean;
      has_openai_key: boolean;
      has_google_key: boolean;
    };
  };
}

function backendBadge(backend: string): string {
  switch (backend) {
    case 'gemini':
      return 'bg-blue-100 text-blue-700';
    case 'openai':
      return 'bg-green-100 text-green-700';
    case 'groq':
      return 'bg-purple-100 text-purple-700';
    case 'internal':
      return 'bg-gray-100 text-gray-700';
    default:
      return 'bg-yellow-100 text-yellow-700';
  }
}

function KeyChip({ label, present }: { label: string; present: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium ${
        present ? 'bg-emerald-100 text-emerald-700' : 'bg-red-100 text-red-700'
      }`}
    >
      {present ? '●' : '○'} {label}
    </span>
  );
}

export default function SystemConfig() {
  const { data, error, lastUpdated } = useApiPolling<RoutingSnapshot>(
    () => adminFetch<RoutingSnapshot>('/api/v1/admin/routing-snapshot'),
    60_000,
  );

  if (error) {
    return (
      <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
        라우팅 조회 실패: {error.message}
      </div>
    );
  }
  if (!data) {
    return <div className="text-gray-500 text-sm">로딩...</div>;
  }

  const env = data.data.env;
  const routing = data.data.routing;

  return (
    <div className="space-y-4">
      <div className="rounded-lg border bg-white p-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">환경</h3>
          {lastUpdated && (
            <span className="text-xs text-gray-500">
              {lastUpdated.toLocaleTimeString('ko-KR', { hour12: false })} 갱신 (60초 주기)
            </span>
          )}
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-gray-500">LLM_PROVIDER</dt>
          <dd className="font-mono">{env.LLM_PROVIDER}</dd>
          <dt className="text-gray-500">MODEL_BACKEND_DEFAULT</dt>
          <dd className="font-mono">{env.MODEL_BACKEND_DEFAULT}</dd>
        </dl>
        <div className="mt-3 flex flex-wrap gap-2">
          <KeyChip label="GROQ_API_KEY" present={env.has_groq_key} />
          <KeyChip label="OPENAI_API_KEY" present={env.has_openai_key} />
          <KeyChip label="GOOGLE_API_KEY" present={env.has_google_key} />
        </div>
      </div>

      <div className="rounded-lg border bg-white">
        <h3 className="px-4 py-2 text-sm font-semibold border-b">Task별 모델 라우팅</h3>
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-600 text-xs">
            <tr>
              <th className="px-4 py-2 text-left">Task</th>
              <th className="px-4 py-2 text-left">Backend</th>
              <th className="px-4 py-2 text-left">Model</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(routing).map(([task, info]) => (
              <tr key={task} className="border-t">
                <td className="px-4 py-1.5 font-mono">{task}</td>
                <td className="px-4 py-1.5">
                  <span className={`rounded px-2 py-0.5 text-xs font-medium ${backendBadge(info.backend)}`}>
                    {info.backend}
                  </span>
                </td>
                <td className="px-4 py-1.5 font-mono text-xs">{info.model}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-gray-400">
        * 프롬프트 카탈로그 / 변경 이력 / 엔트로픽 이득 측정은 Phase 3에서 추가됩니다.
      </p>
    </div>
  );
}
