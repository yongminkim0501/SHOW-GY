import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import 'quill/dist/quill.snow.css';
import '../styles/design.css';
import '../styles/animations.css';
import '../styles/summary.css';
import { FiUploadCloud } from 'react-icons/fi';

import showgy from '../assets/image/showgy.png';

import Layout from '../components/Layout';
import { getTeamInfo } from '../apis/cooperation';
import { summarizeDocuments } from '../apis/documentApi';

interface TeamOption {
  team_id: string;
  team_name: string;
}

export default function Summary() {
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [userNickname, setUserNickname] = useState<string>('사용자');
  const [teamOptions, setTeamOptions] = useState<TeamOption[]>([]);
  const [selectedTeam, setSelectedTeam] = useState<string>('');
  const [mode, setMode] = useState<'summary' | 'draft'>('summary');
  const [draft, setDraft] = useState('');
  const [attachments, setAttachments] = useState<{file: File; type: string}[]>([]);
  const [loadingSample, setLoadingSample] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const DOC_TYPE_OPTIONS: { value: string; label: string }[] = [
    { value: 'general', label: '일반' },
    { value: 'template', label: '양식' },
    { value: 'paper', label: '논문' },
    { value: 'meeting', label: '회의록' },
    { value: 'official_report', label: '공문·보고서' },
  ];
  const [isUploading, setIsUploading] = useState(false);
  const [isTeamLoading, setIsTeamLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string>('');
  const didFetchRef = useRef(false);

  {/*사용자 정보 로드*/}
  useEffect(() => {
    const userStr = localStorage.getItem('user');
    if (userStr) {
      try {
        const user = JSON.parse(userStr);
        setUserNickname(user.nickname || user.name || '사용자');
      } catch (e) {
        setUserNickname('사용자');
      }
    }
  }, []);

  {/*팀 선택*/}
  useEffect(() => {
    if (didFetchRef.current) return;
    didFetchRef.current = true;

    const fetchTeamInfo = async () => {
      setIsTeamLoading(true);
      try {
        const res = await getTeamInfo();

        const teams = Array.isArray(res.data) ? res.data : [];
        setTeamOptions(teams);

        const saved = localStorage.getItem("team_name");
        if (saved && teams.some(t => t.team_name === saved)) {
          setSelectedTeam(saved);
        } else if (teams.length > 0) {
          // 팀이 있는데 저장된 선택이 없거나 더 이상 유효하지 않으면 첫 팀으로
          setSelectedTeam(teams[0].team_name);
          localStorage.setItem("team_name", teams[0].team_name);
        } else {
          // 팀 0개: 빈 값. UI 가 팀 없음 안내로 분기
          setSelectedTeam("");
          localStorage.removeItem("team_name");
        }
      } catch (err) {
        setErrorMessage("팀 정보를 불러오지 못했습니다.");
      } finally {
        setIsTeamLoading(false);
      }
    };

    fetchTeamInfo();
  }, []);

  {/*팀 선택 핸들러*/}
  const handleTeamChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    const newTeamName = e.target.value;
    setSelectedTeam(newTeamName);
    localStorage.setItem("team_name", newTeamName);
  };

  {/*파일 관련 코드*/}
  const isAcceptedFile = (file: File) => {
    const allowed = ['.pdf', '.doc', '.docx', '.txt', '.md'];
    const name = file.name.toLowerCase();
    return allowed.some((ext) => name.endsWith(ext));
  };

  const appendFiles = (files: File[], type = 'general') => {
    const accepted = files.filter(isAcceptedFile);
    const rejected = files.filter(f => !isAcceptedFile(f)).map(f => f.name);
    setErrorMessage(rejected.length ? '지원하지 않는 파일 형식: ' + rejected.join(', ') : '');
    setAttachments(previous => {
      const next = [...previous];
      for (const file of accepted) {
        if (!next.some(a => a.file.name === file.name && a.file.size === file.size)) {
          next.push({file, type});
        }
      }
      return next;
    });
  };

  // 서비스 제공 샘플 양식 — public/templates/ 의 PDF 를 fetch 해 File 로 만들어 'template' 으로 추가
  const SAMPLE_TEMPLATES = [
    { file: 'template-meeting.pdf', label: '회의록 양식' },
    { file: 'template-report.pdf', label: '결과 보고서' },
    { file: 'template-proposal.pdf', label: '아이디어 제안서' },
    { file: 'template-project.pdf', label: '프로젝트 기획서' },
  ];

  const addSampleTemplate = async (fileName: string, label: string) => {
    setLoadingSample(true);
    try {
      const res = await fetch(`/templates/${fileName}`);
      if (!res.ok) throw new Error('not found');
      const blob = await res.blob();
      const file = new File([blob], `${label}.pdf`, { type: 'application/pdf' });
      appendFiles([file], 'template');
    } catch {
      setErrorMessage('샘플 양식을 불러오지 못했습니다.');
    } finally {
      setLoadingSample(false);
    }
  };

  const busy = isUploading || loadingSample;
  const summarize = mode === 'summary';
  const handleSearch = async () => {
    if (busy) return;
    if (!summarize) {
      if (!draft.trim()) return setErrorMessage('작성할 문서 내용을 입력해주세요.');
      navigate('/summary/center', { state: { draftText: draft } });
      return;
    }
    if (!attachments.length) return setErrorMessage('요약할 파일을 첨부해주세요.');
    if (!selectedTeam) return setErrorMessage('팀을 선택해주세요.');
    setIsUploading(true);
    setErrorMessage('');
    try {
      const res = await summarizeDocuments({
        team_name: selectedTeam,
        query: searchQuery.trim() || '문서의 핵심 내용을 요약해주세요.',
        files: attachments.map(a => a.file),
        doc_types: attachments.map(a => a.type),
      });
      localStorage.removeItem('uploadedDocument');
      navigate(`/summary/center/${res.data.document_id}`);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 404 && typeof detail === 'string' && detail.includes('팀')) {
        setErrorMessage('소속된 팀이 없어 문서 업로드에 실패했습니다. 팀에 가입한 뒤 다시 시도해주세요.');
      } else if (typeof detail === 'string') {
        setErrorMessage(detail);
      } else {
        setErrorMessage('요약 생성에 실패했습니다.');
      }
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <Layout activeMenu="summary">
      <div className="summary-container">
        {isTeamLoading ? <p role="status">팀 정보 불러오는 중…</p> :
          !teamOptions.length && errorMessage ? (
            <div className="library-state" role="alert">{errorMessage}
              <button className="sg-action" onClick={() => window.location.reload()}>다시 시도</button>
            </div>
          ) : teamOptions.length === 0 ? (
          <div className="summary-team-selector">
            <div className="summary-team-prompt">
              <img src={showgy} alt="showgy" className="summary-team-avatar" />
              <div className="summary-team-bubble">
                소속된 팀이 없어 이용할 수 없어요. 팀을 생성하거나 참여해주세요.
              </div>
            </div>
            <div className="summary-team-select-wrap">
              <button
                type="button"
                className="summary-team-select"
                onClick={() => navigate('/mypage')}
                style={{ cursor: 'pointer', textAlign: 'center', fontWeight: 600 }}
              >
                팀 생성 / 참여하러 가기
              </button>
            </div>
          </div>
        ) : (
          <main className="summary-work">
            <span className="sg-eyebrow">WORKSPACE</span>
            <div className="summary-head">
              <h1>{userNickname}님의 문서 작업</h1>
              <select className="summary-team-select" value={selectedTeam} onChange={handleTeamChange}
                disabled={busy} aria-label="팀 선택">
                {teamOptions.map(team => <option key={team.team_id}>{team.team_name}</option>)}
              </select>
            </div>
            <div className="summary-modes">
              {(['summary', 'draft'] as const).map(key => (
                <button key={key} disabled={busy} aria-pressed={mode === key}
                  onClick={() => { setMode(key); setErrorMessage(''); }}>
                  {key === 'summary' ? 'AI 문서 요약' : '직접 작성'}
                </button>
              ))}
            </div>
            {summarize && <>
              <input hidden type="file" ref={fileInput} disabled={busy} multiple
                accept=".pdf,.doc,.docx,.txt,.md" onChange={e => {
                  appendFiles(Array.from(e.target.files || []));
                  e.target.value = '';
                }} />
              <button className="summary-drop" disabled={busy} onClick={() => fileInput.current?.click()}
                onDragOver={e => e.preventDefault()} onDrop={e => {
                  e.preventDefault();
                  if (!busy) appendFiles(Array.from(e.dataTransfer.files));
                }}>
                <FiUploadCloud size={32} color="var(--sg-accent)" aria-hidden="true" />
                파일을 선택하거나 여기에 놓으세요
                <small>PDF · DOC · DOCX · TXT · MD</small>
              </button>
              {attachments.map(({file, type}, idx) => (
                <div className="summary-file" key={file.name + ':' + file.size}>
                  <span title={file.name}>{file.name}</span>
                  <select value={type} disabled={busy} aria-label={file.name + ' 문서 유형'}
                    onChange={e => setAttachments(attachments.map((a, i) =>
                      idx === i ? {...a, type: e.target.value} : a))}>
                    {DOC_TYPE_OPTIONS.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                  </select>
                  <button disabled={busy} aria-label={file.name + ' 제거'}
                    onClick={() => setAttachments(attachments.filter((_, i) => i !== idx))}>×</button>
                </div>
              ))}
              <details className="summary-samples">
                <summary>샘플 양식 추가</summary>
                {SAMPLE_TEMPLATES.map(t => <button key={t.file} disabled={busy}
                  onClick={() => addSampleTemplate(t.file, t.label)}>+ {t.label}</button>)}
              </details>
            </>}
            <label htmlFor="summary-text">{summarize ? '요약 요청 (선택)' : '문서 내용'}</label>
            <textarea id="summary-text" className="summary-text-input" disabled={isUploading}
              rows={summarize ? 4 : 9} value={summarize ? searchQuery : draft}
              placeholder={summarize ? '비워두면 핵심 내용을 요약합니다.' : '내용을 입력하거나 붙여넣으세요.'}
              onChange={e => {
                (summarize ? setSearchQuery : setDraft)(e.target.value);
                setErrorMessage('');
              }} />
            {!summarize && <small>직접 작성한 문서는 보관함에 자동 저장되지 않습니다. 편집 후 PDF로 내려받으세요.</small>}
            {errorMessage && <p role="alert" className="sg-error">{errorMessage}</p>}
            {busy && <p role="status">{isUploading ? '요약 생성 중… 1~2분 정도 걸릴 수 있어요.' : '양식 불러오는 중…'}</p>}
            <button className="sg-action" disabled={busy} onClick={handleSearch}>
              {summarize ? '요약 생성하기' : '편집기 열기'}
            </button>
          </main>
        )}
      </div>
    </Layout>
  );
}
