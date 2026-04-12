'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

const PROMPTS = [
  { name: 'generate_main_topic_prompt', model: 'heavy (llama-3.3-70b)', purpose: '문서에서 주요 주제문 5개 추출' },
  { name: 'generate_query_prompt', model: 'light (llama-3.1-8b)', purpose: '검색 키워드 생성 (2-3단어 명사구)' },
  { name: 'decision_prompt', model: 'light (llama-3.1-8b)', purpose: '사용자 요청 라우팅 (MAIN_TOPIC / NEGATIVE / EDIT / EXCEPTION)' },
  { name: 'topic_prompt', model: 'light (llama-3.1-8b)', purpose: '문서에서 주제문/승인자 추출' },
  { name: 'google_search_prompt', model: 'light (llama-3.1-8b)', purpose: '크롤링 웹 데이터에서 정보 추출' },
  { name: 'negative_selection_prompt', model: 'heavy (llama-3.3-70b)', purpose: '주제에 맞지 않는 부정문 식별' },
  { name: 'edit_prompt', model: 'heavy (llama-3.3-70b)', purpose: '부정문 수정 (스타일 가이드 준수)' },
  { name: 'exception_handler_prompt', model: 'light (llama-3.1-8b)', purpose: '예외 상황 처리 (RESTART/EDIT/GENERAL)' },
  { name: 'html_response_template', model: '-', purpose: 'Quill 에디터용 HTML 마크업 생성' },
];

const MODELS = [
  { name: 'llama-3.3-70b-versatile', provider: 'Groq', role: 'Heavy (정밀 분석)', temp: 0, usage: '주제 추출, 부정문 분석, 문서 편집' },
  { name: 'llama-3.1-8b-instant', provider: 'Groq', role: 'Light (빠른 판단)', temp: 0, usage: '라우팅, 키워드 생성, 예외 처리' },
];

const SEARCH_ENGINES = [
  { name: 'Google Custom Search', apiKey: 'GOOGLE_SEARCH_API_KEY', purpose: 'URL 검색 (상위 5개)' },
  { name: 'Naver Search', apiKey: 'NAVER_CLIENT_ID', purpose: 'URL 검색 (상위 5개)' },
  { name: 'Jina Reader', apiKey: 'JINA_API_KEY', purpose: '웹 콘텐츠 크롤링' },
  { name: 'Jina Reranker v2', apiKey: 'JINA_API_KEY', purpose: '검색 결과 관련도 재정렬' },
];

const INFRA = [
  { component: 'Backend API', tech: 'FastAPI + Uvicorn', port: 7001, ec2: 'backend-ec2' },
  { component: 'AI Server', tech: 'FastAPI + LangGraph', port: 8001, ec2: 'ai-ec2' },
  { component: 'MariaDB', tech: 'MariaDB 10.x', port: 3306, ec2: 'mariadb-ec2' },
  { component: 'Redis', tech: 'Redis 7.x', port: 6379, ec2: 'redis-ec2' },
  { component: 'Vector DB', tech: 'FAISS (로컬 파일)', port: '-', ec2: 'ai-ec2' },
];

export function SystemConfig() {
  return (
    <div className="container mx-auto p-8 space-y-6">
      <h2 className="text-xl font-semibold text-gray-700">시스템 설정 현황</h2>

      {/* 모델 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">LLM 모델</CardTitle></CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 text-gray-500">모델명</th>
                <th className="text-left py-2 text-gray-500">Provider</th>
                <th className="text-left py-2 text-gray-500">역할</th>
                <th className="text-left py-2 text-gray-500">Temperature</th>
                <th className="text-left py-2 text-gray-500">사용처</th>
              </tr>
            </thead>
            <tbody>
              {MODELS.map((m) => (
                <tr key={m.name} className="border-b border-gray-50">
                  <td className="py-2 font-mono text-gray-800">{m.name}</td>
                  <td className="py-2"><span className="px-2 py-0.5 bg-green-50 text-green-700 rounded text-xs">{m.provider}</span></td>
                  <td className="py-2 text-gray-600">{m.role}</td>
                  <td className="py-2 text-gray-600">{m.temp}</td>
                  <td className="py-2 text-gray-500 text-xs">{m.usage}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* 프롬프트 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">프롬프트 목록 ({PROMPTS.length}개)</CardTitle></CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 text-gray-500">프롬프트명</th>
                <th className="text-left py-2 text-gray-500">모델</th>
                <th className="text-left py-2 text-gray-500">목적</th>
              </tr>
            </thead>
            <tbody>
              {PROMPTS.map((p) => (
                <tr key={p.name} className="border-b border-gray-50">
                  <td className="py-2 font-mono text-gray-800 text-xs">{p.name}</td>
                  <td className="py-2">
                    <span className={`px-2 py-0.5 rounded text-xs ${
                      p.model.includes('heavy') ? 'bg-orange-50 text-orange-700' :
                      p.model.includes('light') ? 'bg-blue-50 text-blue-700' :
                      'bg-gray-50 text-gray-500'
                    }`}>{p.model}</span>
                  </td>
                  <td className="py-2 text-gray-600 text-xs">{p.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* 검색 엔진 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">검색 엔진</CardTitle></CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 text-gray-500">엔진</th>
                <th className="text-left py-2 text-gray-500">API Key 환경변수</th>
                <th className="text-left py-2 text-gray-500">용도</th>
              </tr>
            </thead>
            <tbody>
              {SEARCH_ENGINES.map((s) => (
                <tr key={s.name} className="border-b border-gray-50">
                  <td className="py-2 text-gray-800">{s.name}</td>
                  <td className="py-2 font-mono text-xs text-gray-500">{s.apiKey}</td>
                  <td className="py-2 text-gray-600 text-xs">{s.purpose}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* 인프라 */}
      <Card>
        <CardHeader><CardTitle className="text-sm">인프라 구성</CardTitle></CardHeader>
        <CardContent>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200">
                <th className="text-left py-2 text-gray-500">컴포넌트</th>
                <th className="text-left py-2 text-gray-500">기술</th>
                <th className="text-left py-2 text-gray-500">포트</th>
                <th className="text-left py-2 text-gray-500">EC2</th>
              </tr>
            </thead>
            <tbody>
              {INFRA.map((i) => (
                <tr key={i.component} className="border-b border-gray-50">
                  <td className="py-2 font-semibold text-gray-800">{i.component}</td>
                  <td className="py-2 text-gray-600">{i.tech}</td>
                  <td className="py-2 font-mono text-gray-500">{i.port}</td>
                  <td className="py-2 text-gray-500 text-xs">{i.ec2}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
