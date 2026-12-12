import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getRecentDocuments, moveToTrash } from '../apis/documentApi';
import type { DocumentListItem } from '../apis/types';

export default function Recent() {
  const [documents, setDocuments] = useState<DocumentListItem[]>([]);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setStatus('loading');
    getRecentDocuments().then(({ data }) => {
      if (!active) return;
      setDocuments(Array.isArray(data) ? data : []);
      setStatus('ready');
    }).catch(() => {
      if (active) setStatus('error');
    });
    return () => { active = false; };
  }, [attempt]);

  const remove = async (doc: DocumentListItem) => {
    if (!window.confirm(`"${doc.title}" 문서를 휴지통으로 이동하시겠어요?`)) return;
    setError('');
    try {
      await moveToTrash({ document_id: String(doc.id) });
      setDocuments(prev => prev.filter(item => item.id !== doc.id));
    } catch {
      setError('휴지통으로 이동하지 못했습니다. 다시 시도해주세요.');
    }
  };

  if (status === 'loading') return <div className="library-state" role="status">최근 문서 불러오는 중…</div>;
  if (status === 'error') return (
    <div className="library-state" role="alert">
      최근 문서를 불러오지 못했습니다.
      <button className="sg-action" onClick={() => setAttempt(n => n + 1)}>다시 시도</button>
    </div>
  );
  if (!documents.length) return (
    <div className="library-state">
      <h1>아직 최근 문서가 없어요</h1>
      <Link className="sg-action" to="/summary">문서 요약 시작하기</Link>
    </div>
  );

  return (
    <section className="recent-docs">
      <h1>최근 문서</h1>
      {error && <p className="sg-error" role="alert">{error}</p>}
      <ul>
        {documents.map(doc => (
          <li key={doc.id}>
            <Link to={`/summary/center/${doc.id}`}>
              <strong>{doc.title || '제목 없음'}</strong>
              <span>{doc.team_name || doc.team_id} · {doc.team_leader}</span>
              <span>{doc.access_at && new Date(doc.access_at).toLocaleDateString('ko-KR')}</span>
            </Link>
            <button aria-label={doc.title + ' 휴지통으로 이동'} onClick={() => remove(doc)}>휴지통으로 이동</button>
          </li>
        ))}
      </ul>
    </section>
  );
}
