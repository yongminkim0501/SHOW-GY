'use client';

import { useState, useEffect } from 'react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

const AI_SERVER = process.env.NEXT_PUBLIC_AI_SERVER_URL || 'http://localhost:8001';

interface MetricEntry {
  name: string;
  labels: Record<string, string>;
  value: number;
}

function parsePrometheusText(text: string): MetricEntry[] {
  const entries: MetricEntry[] = [];
  for (const line of text.split('\n')) {
    if (line.startsWith('#') || !line.trim()) continue;
    const match = line.match(/^(\w+?)(?:\{(.+?)\})?\s+([\d.eE+-]+)$/);
    if (!match) continue;
    const [, name, labelsStr, value] = match;
    const labels: Record<string, string> = {};
    if (labelsStr) {
      for (const pair of labelsStr.split(',')) {
        const [k, v] = pair.split('=');
        if (k && v) labels[k.trim()] = v.replace(/"/g, '').trim();
      }
    }
    entries.push({ name, labels, value: parseFloat(value) });
  }
  return entries;
}

export function ChatbotAnalytics() {
  const [metrics, setMetrics] = useState<MetricEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const fetchMetrics = async () => {
    try {
      const res = await fetch(`${AI_SERVER}/metrics`);
      const text = await res.text();
      setMetrics(parsePrometheusText(text));
      setError('');
    } catch (e) {
      setError('AI 서버 메트릭 수집 실패. 서버가 실행 중인지 확인하세요.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchMetrics();
    const interval = setInterval(fetchMetrics, 10000);
    return () => clearInterval(interval);
  }, []);

  const getMetric = (name: string, labels?: Record<string, string>) =>
    metrics.filter((m) => {
      if (m.name !== name) return false;
      if (!labels) return true;
      return Object.entries(labels).every(([k, v]) => m.labels[k] === v);
    });

  const promptCalls = getMetric('chatbot_prompt_calls_total');
  const actionCounts = getMetric('chatbot_workflow_action_total');
  const searchEntropy = getMetric('chatbot_search_entropy');
  const configInfo = getMetric('chatbot_config_info');

  const totalActions = actionCounts.reduce((s, m) => s + m.value, 0);
  const totalPrompts = promptCalls.reduce((s, m) => s + m.value, 0);

  return (
    <div className="container mx-auto p-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-gray-700">챗봇 분석</h2>
          <p className="text-gray-500 text-sm mt-1">프롬프트/모델 사용 현황, 검색 엔트로피, 워크플로우 분석</p>
        </div>
        <button
          onClick={fetchMetrics}
          className="px-3 py-1.5 text-xs bg-white border border-gray-200 rounded-md hover:bg-gray-50"
        >
          새로고침
        </button>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">{error}</div>
      )}

      {/* 요약 카드 */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm text-gray-500">총 액션 수</CardTitle></CardHeader>
          <CardContent><p className="text-2xl font-bold">{totalActions}</p></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm text-gray-500">총 프롬프트 호출</CardTitle></CardHeader>
          <CardContent><p className="text-2xl font-bold">{totalPrompts}</p></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm text-gray-500">Heavy 모델</CardTitle></CardHeader>
          <CardContent><p className="text-sm font-mono">{configInfo.find(m => m.labels.heavy_model)?.labels.heavy_model || '-'}</p></CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2"><CardTitle className="text-sm text-gray-500">Light 모델</CardTitle></CardHeader>
          <CardContent><p className="text-sm font-mono">{configInfo.find(m => m.labels.light_model)?.labels.light_model || '-'}</p></CardContent>
        </Card>
      </div>

      {/* 액션별 호출수 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">워크플로우 액션별 호출수</CardTitle></CardHeader>
        <CardContent>
          {actionCounts.length === 0 ? (
            <p className="text-gray-400 text-sm">데이터 없음</p>
          ) : (
            <div className="space-y-2">
              {actionCounts.sort((a, b) => b.value - a.value).map((m, i) => (
                <div key={i} className="flex items-center gap-3">
                  <span className="text-sm font-mono w-48 text-gray-600">{m.labels.action}</span>
                  <div className="flex-1 bg-gray-100 rounded-full h-5 overflow-hidden">
                    <div
                      className="bg-blue-500 h-full rounded-full"
                      style={{ width: `${totalActions > 0 ? (m.value / totalActions) * 100 : 0}%` }}
                    />
                  </div>
                  <span className="text-sm font-semibold w-12 text-right">{m.value}</span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* 프롬프트별 호출수 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">프롬프트별 호출수 / 모델</CardTitle></CardHeader>
        <CardContent>
          {promptCalls.length === 0 ? (
            <p className="text-gray-400 text-sm">데이터 없음 (프롬프트 호출 시 수집됨)</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200">
                    <th className="text-left py-2 text-gray-500">프롬프트명</th>
                    <th className="text-left py-2 text-gray-500">모델</th>
                    <th className="text-right py-2 text-gray-500">호출수</th>
                  </tr>
                </thead>
                <tbody>
                  {promptCalls.sort((a, b) => b.value - a.value).map((m, i) => (
                    <tr key={i} className="border-b border-gray-50">
                      <td className="py-2 font-mono text-gray-700">{m.labels.prompt_name}</td>
                      <td className="py-2">
                        <span className="px-2 py-0.5 bg-purple-50 text-purple-700 rounded text-xs">
                          {m.labels.model_name}
                        </span>
                      </td>
                      <td className="py-2 text-right font-semibold">{m.value}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 검색 엔트로피 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">검색 엔트로피 (결과 분포 불확실성)</CardTitle></CardHeader>
        <CardContent>
          {searchEntropy.length === 0 ? (
            <p className="text-gray-400 text-sm">데이터 없음 (검색 실행 시 수집됨)</p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {searchEntropy.map((m, i) => (
                <div key={i} className="bg-gray-50 rounded-lg p-4">
                  <p className="text-xs text-gray-500 mb-1">{m.labels.engine}</p>
                  <p className="text-xl font-bold">{m.value.toFixed(4)}</p>
                  <p className="text-xs text-gray-400 mt-1">
                    {m.value < 1 ? '낮음 (결과 편중)' : m.value < 2 ? '보통' : '높음 (결과 분산)'}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
