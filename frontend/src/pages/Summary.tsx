import { useState, useEffect, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import 'quill/dist/quill.snow.css';
import '../styles/design.css';
import '../styles/animations.css';
import '../styles/summary.css';
import { FiArrowRight, FiPaperclip, FiX, FiUsers, FiFileText, FiBarChart2, FiFeather, FiCalendar, FiPlus, FiCheck } from 'react-icons/fi';

import Layout from '../components/Layout';
import { getTeamInfo } from '../apis/cooperation';
import { summarizeDocuments } from '../apis/documentApi';

interface TeamOption {
  team_id: string;
  team_name: string;
}

export default function Summary() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [userNickname, setUserNickname] = useState<string>('사용자');
  const [teamOptions, setTeamOptions] = useState<TeamOption[]>([]);
  const [selectedTeam, setSelectedTeam] = useState<string>('');
  const [attachments, setAttachments] = useState<{file: File; type: string}[]>([]);
  const uploadedFiles = attachments.map(item => item.file);
  const docTypes = attachments.map(item => item.type);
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
  const fileInput = useRef<HTMLInputElement>(null);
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

  const appendFiles = (incoming: FileList | File[], type = 'general') => {
    if (isUploading) return;
    const arr = Array.from(incoming);
    const accepted: File[] = [];
    const rejected: string[] = [];
    for (const f of arr) {
      if (isAcceptedFile(f)) accepted.push(f);
      else rejected.push(f.name);
    }
    if (rejected.length > 0) {
      setErrorMessage(`지원하지 않는 파일 형식: ${rejected.join(', ')} (.pdf, .doc, .docx, .txt, .md)`);
    } else {
      setErrorMessage('');
    }
    setAttachments(prev => {
      const next = [...prev];
      for (const file of accepted) {
        if (!next.some(item => item.file.name === file.name && item.file.size === file.size)) {
          next.push({file, type});
        }
      }
      return next;
    });
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      appendFiles(e.target.files);
      // input value 초기화 — 같은 파일 재선택 가능하도록
      e.target.value = '';
    }
  };

  // 서비스 제공 샘플 양식 — public/templates/ 의 PDF 를 fetch 해 File 로 만들어 'template' 으로 추가
  const SAMPLE_TEMPLATES = [
    { file: 'template-meeting.pdf', label: '회의록 양식', Icon: FiFileText },
    { file: 'template-report.pdf', label: '결과 보고서', Icon: FiBarChart2 },
    { file: 'template-proposal.pdf', label: '아이디어 제안서', Icon: FiFeather },
    { file: 'template-project.pdf', label: '프로젝트 기획서', Icon: FiCalendar },
  ];

  const addSampleTemplate = async (fileName: string, label: string) => {
    try {
      const res = await fetch(`/templates/${fileName}`);
      if (!res.ok) throw new Error('not found');
      const blob = await res.blob();
      const file = new File([blob], `${label}.pdf`, { type: 'application/pdf' });
      appendFiles([file], 'template');
    } catch {
      setErrorMessage('샘플 양식을 불러오지 못했습니다.');
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      appendFiles(e.dataTransfer.files);
    }
  };

  const handleFileRemove = (index: number) => {
    setAttachments(prev => prev.filter((_, i) => i !== index));
  };

  const handleDocTypeChange = (index: number, type: string) => {
    setAttachments(prev => prev.map((item, i) => i === index ? {...item, type} : item));
  };

  {/*텍스트 입력 핸들러*/}
  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setSearchQuery(e.target.value);
    e.target.style.height = 'auto';
    const maxHeight = 135;
    e.target.style.height = `${Math.min(e.target.scrollHeight, maxHeight)}px`;
    setErrorMessage('');
  };

  const handleSearch = async () => {
    const hasFiles = uploadedFiles.length > 0;
    const trimmedQuery = searchQuery.trim();

    if (!hasFiles && !trimmedQuery) {
      setErrorMessage('파일을 업로드하거나 문서 내용을 입력해주세요.');
      return;
    }
    if (!selectedTeam) {
      setErrorMessage('소속된 팀이 없어 이용할 수 없습니다. 팀을 생성하거나 참여해주세요.');
      return;
    }
    setIsUploading(true);
    setErrorMessage('');
    try {
      if (hasFiles) {
        // 파일이 있으면 무조건 요약 엔드포인트로 — query 가 비었으면 백엔드 기본 동작 수행
        if (!trimmedQuery) {
          setErrorMessage('요약 관점을 입력해주세요. (예: "예산 관련 부분만 정리해줘")');
          setIsUploading(false);
          return;
        }
        const res = await summarizeDocuments({
          team_name: selectedTeam,
          query: trimmedQuery,
          files: uploadedFiles,
          doc_types: docTypes,
        });
        localStorage.removeItem('uploadedDocument');
        navigate(`/summary/center/${res.data.document_id}`);
      } else {
        // 파일 없이 텍스트만 입력한 경우 — 기존 draftText 흐름 유지 (직접 입력 모드)
        navigate('/summary/center', { state: { draftText: trimmedQuery } });
      }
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
      <main className="compose">
        {isTeamLoading ? <p role="status">팀을 불러오고 있어요.</p> : !teamOptions.length ? (
          <div className="compose-empty">
            <h1>먼저 팀을 선택해 주세요</h1>
            <p>{errorMessage || "새 팀을 만들거나 초대받은 팀에 참여하면 문서를 작성할 수 있어요."}</p>
            <button className="work-primary" onClick={() => navigate('/mypage')}>팀 만들기 또는 참여하기 <FiArrowRight /></button>
          </div>
        ) : (
          <>
            <div className="compose-top">
              <div>
                <p>{userNickname}님의 작업 공간</p>
                <h1>어떤 문서를 작성할까요?</h1>
              </div>
              <label className="team-choice">
                <FiUsers aria-hidden />
                <select aria-label="팀 선택" value={selectedTeam} onChange={handleTeamChange} disabled={isUploading}>
                  {teamOptions.map(team => <option key={team.team_id} value={team.team_name}>{team.team_name}</option>)}
                </select>
              </label>
            </div>
            <div className="composer" onDragOver={handleDragOver} onDrop={handleDrop}>
              {attachments.map(({file, type}, idx) => (
                <div key={file.name + file.size} className="attachment">
                  <FiFileText aria-hidden /><span title={file.name}>{file.name}</span>
                  <select aria-label={file.name + ' 문서 유형'} value={type} disabled={isUploading}
                    onChange={e => handleDocTypeChange(idx, e.target.value)}>
                    {DOC_TYPE_OPTIONS.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                  </select>
                  <button onClick={() => handleFileRemove(idx)} aria-label={file.name + ' 제거'} disabled={isUploading}><FiX /></button>
                </div>
              ))}
              <textarea autoFocus={!!location.state?.focusComposer} className="summary-text-input" rows={3}
                placeholder={attachments.length ? "어떻게 요약할까요? 예를 들어, 결정 사항과 다음 일정을 정리해 줘." : "내용을 직접 입력하거나 요약할 파일을 여기에 끌어다 놓으세요."}
                aria-label={attachments.length ? "요약 요청" : "문서 내용"} value={searchQuery}
                onChange={handleInputChange} disabled={isUploading} />
              {errorMessage && <p role="alert">{errorMessage}</p>}
              {isUploading && <p role="status">초안을 만들고 있어요. 최대 2분 정도 걸릴 수 있어요.</p>}
              <div className="compose-actions">
                <input ref={fileInput} id="summary-file-input" type="file" hidden disabled={isUploading}
                  onChange={handleFileChange} accept=".pdf,.doc,.docx,.txt,.md" multiple />
                <button className="attach" onClick={() => fileInput.current?.click()} disabled={isUploading}>
                  <FiPaperclip />파일 첨부
                </button>
                <button className="work-primary" onClick={handleSearch} disabled={isUploading}>
                  {isUploading ? '생성 중' : attachments.length ? '초안 만들기' : '편집기 열기'} <FiArrowRight />
                </button>
              </div>
            </div>
            <div className="compose-formats">
              <h2>기본 양식</h2>
              <p>선택한 양식은 첨부 파일에 추가돼요.</p>
              <div className="format-list">
                {SAMPLE_TEMPLATES.map(({file, label, Icon}) => {
                  const added = attachments.some(item => item.file.name === label + '.pdf');
                  return <button key={file} onClick={() => addSampleTemplate(file, label)} disabled={isUploading || added} className={added ? 'added' : ''}>
                    <Icon aria-hidden />{label}{added ? <FiCheck aria-label="추가됨" /> : <FiPlus aria-hidden />}
                  </button>;
                })}
              </div>
            </div>
          </>
        )}
      </main>
    </Layout>
  );
}
