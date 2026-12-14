import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import type Quill from 'quill';
import { useLocation, useParams, useNavigate } from 'react-router-dom';
import { Group, Panel, Separator, usePanelRef } from "react-resizable-panels";
import { FiArrowLeft, FiMessageSquare, FiX, FiCheck, FiDownload, FiMaximize, FiSave, FiCheckCircle, FiSend } from "react-icons/fi";
import { useMediaQuery } from "react-responsive";
import 'quilljs-markdown/dist/quilljs-markdown-common-style.css';
import 'quill/dist/quill.snow.css';
import "quill-mention/dist/quill.mention.css";
import Layout from '../components/Layout';
import Chatbot from '../helper/chatbot/Chatbot';
import Feedback from '../helper/Feedback';
import Search from '../helper/Search';
import '../styles/design.css';
import '../styles/animations.css';
import "../assets/font/font.css";
import '../styles/summary.css';
import { renderKatexHtml } from "./mathBlot";
import { convertAllTableSyntax } from "./table/parseTableSyntax";
import { ensureAllColGroups } from "./table/tableHelpers";
import { useQuillInit } from "./hooks/useQuillInit";
import { applyMarkdown } from "./utils/markdown";
import { normalizeTableHtml } from "./utils/normalizeTableHtml";
import { exportPdf } from "./utils/pdf";
import { Q } from "./setupQuill";
import { Delta } from "quill";
import { useEditorSave } from "./hooks/useEditorSave";
import EditorToolbar from "./EditorToolbar";
import { getDocumentById, editDocument, getApprovedDocuments, evaluateDocument, getLeaderStyle, submitDocument } from '../apis/documentApi';
import type { LeaderStyleResponse } from '../apis/documentApi';
import type {
  FormatHints,
  PdfStyleHint,
  ChatbotFeedbackItem,
  ChatbotReferenceSource,
} from '../helper/chatbot/chatbot.types';

export default function Center() {
  const location = useLocation();
  return <DocumentEditor key={location.key} />;
}

function DocumentEditor() {
  const compact = useMediaQuery({ maxWidth: 820 });
  const location = useLocation();
  const { documentId: paramDocumentId } = useParams<{ documentId: string }>();
  const navigate = useNavigate();
  const botPanel = usePanelRef();
  const [botOpen, setBotOpen] = useState(false);
  const insertRef = useRef<((command: "table" | "math") => void) | null>(null);
  const fontSize = 16;
  const [botMounted, setBotMounted] = useState(false);
  const [activeTab, setActiveTab] = useState<'chat' | 'feedback' | 'reference'>('chat');
  const editorRef = useRef<HTMLDivElement | null>(null);
  const quillRef = useRef<Quill | null>(null);
  const suppressRef = useRef(false);

  const [margins, setMargins] = useState({ top: 71, bottom: 71, left: 83, right: 83 });
  const [draftMargins, setDraftMargins] = useState<typeof margins | null>(null);
  const documentContainerRef = useRef<HTMLDivElement | null>(null);
  const draftText = (location.state as any)?.draftText as string | null;
  
  const uploadErrorMessage = (location.state as any)?.uploadErrorMessage as string | null;
  // 원본 doc id를 documentId로 잡으면, 복사본 생성 후 setDocumentId(copyId) 시점에
  // [documentId] 의존 cleanup이 원본 id로 releaseEditing PATCH를 보내서 원본 status를
  // 'pending'으로 잘못 바꿔버린다. 결과: waitForExtraction이 'pending'을 보고 폴링 진입 →
  // 로딩 화면이 60초 이상 멈춤. copy id가 결정된 뒤에만 documentId를 세팅한다.
  const [documentId, setDocumentId] = useState<number | undefined>(undefined);
  // 현재 화면의 doc 이 작업본인지 식별 — null/undefined 이면 원본
  const [docSourceId, setDocSourceId] = useState<number | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [documentTitle, setDocumentTitle] = useState<string>("");
  const [isLoadingDoc, setIsLoadingDoc] = useState<boolean>(!!paramDocumentId);
  const [loadError, setLoadError] = useState<string>('');
  // 팀장(승인자) 누적 스타일 — 문서 로드 시 한 번 가져와서 PDF 내보내기에 사용
  const [leaderStyle, setLeaderStyle] = useState<LeaderStyleResponse["data"]>(null);
  // 사용자가 마진을 직접 조정했는지 — 조정했으면 leader style로 덮어쓰지 않음
  const userOverrodeMarginsRef = useRef(false);

  // 챗봇이 push하는 사이드 패널 데이터 (탭 전환에도 보존)
  const [feedbackItems, setFeedbackItems] = useState<ChatbotFeedbackItem[]>([]);
  const [referenceSources, setReferenceSources] = useState<ChatbotReferenceSource[]>([]);
  // apply 후 강제 리렌더용 — 챗봇에 전달되는 deltaDocument 스냅샷을 갱신해 재평가가 최신 본문을 채점하게 함
  const [, setDocVersion] = useState(0);

  // 평가 관련 state
  const [showEvalModal, setShowEvalModal] = useState(false);
  const [approvedDocs, setApprovedDocs] = useState<Array<{ id: number; title: string; approver_id: string; register_date: string | null }>>([]);
  const [selectedRefId, setSelectedRefId] = useState<number | undefined>();
  const [evalResult, setEvalResult] = useState<any>(null);
  const [isEvaluating, setIsEvaluating] = useState(false);

  const [tablePlus, setTablePlus] = useState<null | {
    top: number;
    left: number;
    w: number;
    h: number;
  }>(null);
  const hoveredTableRef = useRef<HTMLTableElement | null>(null);

  const [mathOpen, setMathOpen] = useState(false);
  const mathOpenRef = useRef(false);
  const [mathTex, setMathTex] = useState("");
  const [mathPos, setMathPos] = useState({ top: 0, left: 0 });
  const mathTargetElRef = useRef<HTMLElement | null>(null);
  const mathPrevTexRef = useRef<string>("");
  const mathInputRef = useRef<HTMLTextAreaElement | null>(null);
  const tableApiRef = useRef<{
    addRow?: (where: "above" | "below") => void;
    addCol?: (where: "left" | "right") => void;
    refresh?: () => void;
  }>({});

  {/* URL 파라미터로 문서 로드 (업로드/Library 모두 동일한 흐름) */}
  useEffect(() => {
    if (!paramDocumentId) return;
    let cancelled = false;

    const applyDocToEditor = async (doc: any) => {
      const quill = quillRef.current;
      if (!quill) return;

      // delta_document가 있으면 우선 사용 (편집 서식 보존)
      if (doc.extracted_data?.delta_document?.ops) {
        quill.setContents(doc.extracted_data.delta_document);
        // setContents는 source='api'라 useQuillInit의 text-change 핸들러가 ::table 변환을 안 함 → 명시 호출
        convertAllTableSyntax(quill);
        // 표 colgroup 즉시 확정 — 첫 hover 때 auto→fixed 스냅 방지.
        requestAnimationFrame(() => ensureAllColGroups(quill.root as HTMLElement));
      }
      // [DISABLED 2026-05-06] visual_html 분기 — 백엔드 비주얼 파이프라인 비활성화로 미사용.
      // 재활성화 시 아래 블록 주석 해제 + 백엔드 run_extraction_pipeline의 2-b 블록도 함께 활성화.
      // spec: docs/superpowers/specs/2026-05-06-pdf-visual-fidelity-design.md
      //
      // else if (typeof doc.extracted_data?.visual_html === 'string' && doc.extracted_data.visual_html.trim()) {
      //   suppressRef.current = true;
      //   quill.setText('');
      //   quill.clipboard.dangerouslyPasteHTML(doc.extracted_data.visual_html);
      //   setTimeout(() => (suppressRef.current = false), 0);
      // }
      else if (doc.extracted_data?.text) {
        suppressRef.current = true;
        await applyMarkdown(quill, doc.extracted_data.text, suppressRef);
      }
    };

    // 종료 판정 헬퍼 — polling을 끊어도 되는 상태인지 검사.
    // 텍스트 *또는 delta_document* 가 있으면 사용자가 볼 수 있는 상태 → 종료.
    // (summarize 흐름은 text 없이 delta_document 만 있는 경우가 있음 — 그때도 종료해야 무한 polling 회피)
    // 그 외엔 명시적 완료/실패 상태만 종료.
    const isDoneStatus = (res: any): boolean => {
      const status = res?.data?.status;
      const extracted = res?.data?.extracted_data;
      const hasText = !!extracted?.text;
      const hasDelta = !!extracted?.delta_document &&
        (Array.isArray(extracted.delta_document?.ops)
          ? extracted.delta_document.ops.length > 0
          : true);
      if (hasText || hasDelta) return true;
      if (status === 'completed' || status === 'editing' || status === 'approved' || status === 'pending') return true;
      if (status === 'failed' || status === 'ocr_process') return true;
      return false;
    };

    const waitForExtraction = async (id: number, maxAttempts = 120): Promise<any> => {
      // 1) 캐시 hit 시 즉시 반환 — 뒤로가기/재진입 케이스에서 polling 0번
      const firstRes = await getDocumentById(id, { staleMs: 60_000 });
      if (isDoneStatus(firstRes)) return firstRes;

      // 2) 미완료면 polling (max 2분, 1.5초 간격) — 학술 논문 OCR이 30~60초 걸려서 필요
      for (let i = 0; i < maxAttempts; i++) {
        if (cancelled) throw new Error('cancelled');
        const res = await getDocumentById(id, { force: true });
        if (isDoneStatus(res)) return res;
        await new Promise(r => setTimeout(r, 1500));
      }
      if (cancelled) throw new Error('cancelled');
      return await getDocumentById(id, { force: true });
    };

    const loadDocument = async () => {
      setIsLoadingDoc(true);
      setLoadError('');
      try {
        // 1. 추출 완료 대기
        const initialRes = await waitForExtraction(Number(paramDocumentId));
        if (cancelled) return;

        // 2. start-editing (복사본 생성)
        let targetId = Number(paramDocumentId);
        try {
          const editRes = await editDocument({ document_id: paramDocumentId! });
          if (editRes?.data?.copy_document_id) {
            targetId = editRes.data.copy_document_id;
            const copyRes = await getDocumentById(targetId);
            if (cancelled) return;
            setDocumentId(copyRes.data.id);
            setDocSourceId(copyRes.data.source_document_id ?? null);
            setDocumentTitle(copyRes.data.title || '');
            await applyDocToEditor(copyRes.data);
          } else {
            setDocumentId(initialRes.data.id);
            setDocSourceId(initialRes.data.source_document_id ?? null);
            setDocumentTitle(initialRes.data.title || '');
            await applyDocToEditor(initialRes.data);
          }
        } catch (editErr) {
          // start-editing 실패해도 원본은 로드
          setDocumentId(initialRes.data.id);
          setDocSourceId(initialRes.data.source_document_id ?? null);
          setDocumentTitle(initialRes.data.title || '');
          await applyDocToEditor(initialRes.data);
        }
      } catch (e) {
        if (cancelled) return;
        console.error('문서 로드 실패:', e);
        setLoadError('문서를 불러올 수 없습니다.');
      } finally {
        if (!cancelled) setIsLoadingDoc(false);
      }
    };

    loadDocument();
    return () => { cancelled = true; };
  }, [paramDocumentId]);

  {/* 팀장(승인자) 누적 스타일 자동 로드 — PDF 내보내기 / 챗봇 hint에 사용 */}
  useEffect(() => {
    if (!documentId) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await getLeaderStyle(documentId);
        if (cancelled) return;
        if (res.has_data && res.data) {
          setLeaderStyle(res.data);
          // 사용자가 마진을 직접 조정하지 않았으면 팀장 마진으로 자동 적용
          if (!userOverrodeMarginsRef.current && res.data.margins) {
            setMargins(res.data.margins);
          }
        }
      } catch (err) {
        // 누적 데이터 없음 (404 등) — 사용자 기본값 유지
      }
    })();
    return () => { cancelled = true; };
  }, [documentId]);


  useQuillInit({
    editorRef, quillRef, insertRef, setTablePlus, hoveredTableRef, tableApiRef,
    mathOpenRef, mathTargetElRef, mathPrevTexRef, mathInputRef,
    setMathTex, setMathPos, setMathOpen,
  });

  const ready = !isLoadingDoc && !loadError && !uploadErrorMessage;
  const saves = useEditorSave({
    editor: quillRef, documentId, ready, title: documentTitle, setTitle: setDocumentTitle,
    draftKey: !paramDocumentId ? location.key : undefined, initialText: draftText ?? undefined,
  });

  useEffect(() => {
    const q = quillRef.current;
    if (!q) return;
    q.enable(ready && !isSubmitting);
    const sync = () => { if (botOpen) setDocVersion(v => v + 1); };
    q.on('text-change', sync);
    return () => {
      q.off('text-change', sync);
      CSS.highlights?.delete('sg-feedback');
    };
  }, [ready, isSubmitting, botOpen]);

  {/* 페이지 여백 설정 패널 열기/닫기 */ }
  useEffect(() => {
    if (!draftMargins) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDraftMargins(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [draftMargins]);

  {/* 탭 전환 후 chat으로 돌아올 때 스크롤 복구 (display:none → block reflow 문제) */ }
  useEffect(() => {
    if (activeTab !== 'chat') return;
    // 다음 프레임에서 채팅 컨테이너의 스크롤을 맨 아래로
    requestAnimationFrame(() => {
      const chatContainer = document.querySelector('.panel-chat-container') as HTMLElement | null;
      if (chatContainer) {
        chatContainer.scrollTop = chatContainer.scrollHeight;
      }
    });
  }, [activeTab, botOpen]);

  {/* 업로드 오류 메시지 표시 */ }
  useEffect(() => {
    if (!uploadErrorMessage) return;
    const quill = quillRef.current;
    if (!quill) return;
    void applyMarkdown(quill, uploadErrorMessage, suppressRef);
  }, [uploadErrorMessage]);

  {/* 수학식 편집기 외부 클릭 시 닫기 */ }
  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (!mathOpen) return;
      const t = e.target as HTMLElement;
      if (t.closest(".sg-math-editor")) return;
      if (t.closest(".sg-math-block")) return;
      setMathOpen(false);
      mathOpenRef.current = false;
      mathTargetElRef.current = null;
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [mathOpen]);

  useEffect(() => {
    if (!mathOpen) return;

    let raf: number | null = null;

    const updateMathPos = () => {
      const el = mathTargetElRef.current;
      if (!el) return;

      const rect = el.getBoundingClientRect();

      setMathPos({
        top: rect.bottom + 10,
        left: rect.left,
      });
    };

    const schedule = () => {
      if (raf !== null) cancelAnimationFrame(raf);
      raf = requestAnimationFrame(updateMathPos);
    };

    schedule();

    window.addEventListener("scroll", schedule, { passive: true, capture: true });
    window.addEventListener("resize", schedule, { passive: true, capture: true });

    const roTarget =
      documentContainerRef.current ??
      document.querySelector(".doc-pane") ??
      document.querySelector(".center-split-root");

    const ro = roTarget ? new ResizeObserver(schedule) : null;
    if (ro && roTarget) ro.observe(roTarget);

    return () => {
      window.removeEventListener("scroll", schedule, true);
      window.removeEventListener("resize", schedule, true);
      if (ro) ro.disconnect();
      if (raf !== null) cancelAnimationFrame(raf);
    };
  }, [mathOpen]);

  {/* 패널 콘텐츠 렌더링 — 3개 모두 항상 mount하고 display로 토글
       (탭 전환 시 챗봇 대화 내역 초기화 방지) */ }
  const renderPanelContent = () => {
    {
      const quill = quillRef.current;

      const currentDocumentText = quill?.getText() ?? '';
      const topicId = quill?.root.querySelector('h1,h2,h3')?.textContent?.trim() ?? '';
      const deltaDocument = quill ? quill.getContents() : undefined;

      const handleFinalEdit = (
        delta: { ops: any[] },
        removedSentences?: string[],
        editedSentences?: Array<{ original: string; edited_sentence: string }>,
        formatHints?: FormatHints,
        pdfStyleHint?: PdfStyleHint,
      ) => {
        if (!quill) return;

        // surgical 편집: 삭제할 문장을 원본에서 찾아서 제거
        if (removedSentences && removedSentences.length > 0) {
          const fullText = quill.getText();
          // 뒤에서부터 삭제해야 앞쪽 index가 밀리지 않음
          const positions: Array<{ idx: number; len: number }> = [];
          for (const sentence of removedSentences) {
            const trimmed = sentence.trim();
            if (!trimmed) continue;
            const idx = fullText.indexOf(trimmed);
            if (idx !== -1) {
              positions.push({ idx, len: trimmed.length });
            }
          }
          positions.sort((a, b) => b.idx - a.idx); // 뒤에서부터
          for (const { idx, len } of positions) {
            quill.deleteText(idx, len);
          }

          // 빈 줄 정리: 번호만 남은 줄("4. ", "8.") 또는 공백만 있는 줄 제거
          let cleaned = quill.getText();
          const lines = cleaned.split('\n');
          const emptyLineIndices: Array<{ start: number; len: number }> = [];
          let cursor = 0;
          for (const line of lines) {
            const stripped = line.trim();
            // 빈 줄, 번호만 남은 줄 (예: "4.", "8. ", "10.")
            if (stripped === '' || /^\d+\.\s*$/.test(stripped) || /^[-•]\s*$/.test(stripped)) {
              emptyLineIndices.push({ start: cursor, len: line.length + 1 }); // +1 for \n
            }
            cursor += line.length + 1;
          }
          // 뒤에서부터 제거
          for (let i = emptyLineIndices.length - 1; i >= 0; i--) {
            const { start, len } = emptyLineIndices[i];
            if (start < quill.getLength()) {
              quill.deleteText(start, Math.min(len, quill.getLength() - start));
            }
          }
        }

        // surgical 편집: 수정할 문장을 원본에서 찾아서 교체
        if (editedSentences && editedSentences.length > 0) {
          for (const edit of editedSentences) {
            const fullText = quill.getText();
            const orig = edit.original?.trim();
            const replacement = edit.edited_sentence?.trim();
            if (!orig || !replacement) continue;
            const idx = fullText.indexOf(orig);
            if (idx !== -1) {
              quill.deleteText(idx, orig.length);
              quill.insertText(idx, replacement);
            }
          }
        }

        // fallback: surgical 정보 없으면 전체 Delta 교체
        if ((!removedSentences || removedSentences.length === 0) &&
            (!editedSentences || editedSentences.length === 0) &&
            delta.ops.length > 0) {
          quill.setContents(delta as any);
          convertAllTableSyntax(quill);
        }

        // 팀장 스타일 적용 트리거 — formatHints를 Quill 전체에 즉시 적용
        if (formatHints && Object.keys(formatHints).length > 0) {
          const length = quill.getLength();
          if (length > 0) {
            const attrs: Record<string, any> = {};
            if (formatHints.font) attrs.font = formatHints.font;
            // line-height/indent는 Quill 표준 attribute가 아니라 지원 폰트 한정
            if (Object.keys(attrs).length > 0) {
              quill.formatText(0, length, attrs);
            }
          }
        }

        // PDF 스타일 hint — 마진/페이지 크기는 PDF 내보내기 시 자동 적용되도록
        // leaderStyle state에 반영 (사용자가 마진을 override하지 않은 경우만)
        if (pdfStyleHint && pdfStyleHint.margins && !userOverrodeMarginsRef.current) {
          setMargins(pdfStyleHint.margins);
        }
      };


      // Keep feedback outside the document Delta so clearing it preserves author formatting.
      const handleClearHighlight = () => { CSS.highlights?.delete('sg-feedback'); };
      const handleHighlight = (sentences: string[]) => {
        if (!quill || !CSS.highlights) return;
        const highlight = new Highlight();
        const text = quill.getContents().ops.map(op =>
          typeof op.insert === 'string' ? op.insert : '\uFFFC'
        ).join('');
        for (const sentence of sentences) {
          const match = sentence.trim();
          if (!match) continue;
          for (let index = text.indexOf(match); index >= 0; index = text.indexOf(match, index + match.length)) {
            const [start, from, end, to] = quill.selection.rangeToNative({ index, length: match.length });
            if (!start || !end) continue;
            const range = new Range();
            range.setStart(start, from);
            range.setEnd(end, to);
            highlight.add(range);
          }
        }
        CSS.highlights.set('sg-feedback', highlight);
      };

      // 챗봇이 직전 제안을 적용한 '보완된 전체 문서'를 받아 Quill 에 통째로 반영.
      // LLM 응답이 plain text 또는 약한 markdown 이므로 applyMarkdown 으로 일관되게 렌더링.
      const handleApplyDocument = (revisedDocument: string) => {
        if (!quill || !revisedDocument) return;
        // 부정문 하이라이트 잔류 방지 (같은 클로저 안의 handler 직접 호출)
        handleClearHighlight();
        // undo(되돌리기)는 *원본 HTML*(previous_document)을 복원한다. 이걸 마크다운 파서에 넣으면
        // 태그가 깨져 양식이 풀리므로, HTML 로 보이면 마크다운 변환 없이 그대로 붙여 서식 보존.
        const looksLikeHtml = /<\/?(p|h[1-6]|ul|ol|li|div|table|tr|td|strong|em|b|i|br|span)\b/i.test(revisedDocument);
        if (looksLikeHtml) {
          suppressRef.current = true;
          quill.setText("");
          // 표 정규화 — thead/th 를 단일 tbody+td 로 평탄화해 헤더가 분리되지 않게.
          quill.clipboard.dangerouslyPasteHTML(normalizeTableHtml(revisedDocument));
          // 표 colgroup 즉시 확정 — hover 시점 auto→fixed 스냅(레이아웃 점프) 방지.
          requestAnimationFrame(() => ensureAllColGroups(quill.root as HTMLElement));
          setTimeout(() => { suppressRef.current = false; }, 0);
          setDocVersion((v) => v + 1);
          return;
        }
        // apply(마크다운) 결과는 applyMarkdown 으로 렌더. 완료 후 강제 리렌더 →
        // renderPanelContent 의 deltaDocument(quill.getContents())가 최신 본문으로 갱신.
        void applyMarkdown(quill, revisedDocument, suppressRef).then(() => setDocVersion((v) => v + 1));
      };

      return (
        <>
          <div style={{
            display: activeTab === 'chat' ? 'flex' : 'none',
            flexDirection: 'column',
            height: '100%',
            overflow: 'hidden',
          }}>
            <Chatbot
              documentId={documentId}
              documentText={currentDocumentText}
              topicId={topicId}
              deltaDocument={deltaDocument}
              onFinalEdit={handleFinalEdit}
              onHighlight={handleHighlight}
              onClearHighlight={handleClearHighlight}
              onFeedback={setFeedbackItems}
              onReferences={setReferenceSources}
              onApplyDocument={handleApplyDocument}
            />
          </div>
          <div style={{ display: activeTab === 'feedback' ? 'block' : 'none', height: '100%' }}>
            <Feedback items={feedbackItems} />
          </div>
          <div style={{ display: activeTab === 'reference' ? 'block' : 'none', height: '100%' }}>
            <Search sources={referenceSources} />
          </div>
        </>
      );
    }
  };

  {/* PDF 내보내기 */ }
  const handleExportPdf = async () => {
    const quill = quillRef.current;
    if (!quill) return;
    // 팀장 누적 폰트가 있으면 PDF에도 적용 (Quill 키 → CSS family는 pdf.ts에서 매핑)
    const leaderFont = leaderStyle?.fontFamily || null;
    // 기본 이름은 현재 문서 제목(확장자 제거)에서 가져오고, 사용자가 prompt로 수정 가능
    const defaultName = (documentTitle || '').replace(/\.[a-zA-Z0-9]{1,8}$/, '').trim() || 'document';
    const input = window.prompt('내보낼 PDF 파일 이름을 입력하세요 (.pdf 자동 추가)', defaultName);
    if (input === null) return;  // 사용자 취소
    const finalName = input.trim() || defaultName;
    await exportPdf(quill, margins, fontSize, leaderFont, finalName);
  };

  {/* 문서 평가하기 */ }
  const handleOpenEval = async () => {
    if (!documentId) return;
    setShowEvalModal(true);
    setEvalResult(null);
    try {
      const res = await getApprovedDocuments(documentId);
      setApprovedDocs(res.data || []);
      setSelectedRefId(res.default_ref_id || undefined);
    } catch (e) {
      console.error('승인 문서 목록 조회 실패:', e);
      setApprovedDocs([]);
    }
  };

  const handleEvaluate = async () => {
    if (!documentId) return;
    setIsEvaluating(true);
    try {
      if (!await saves.beforeLeave()) { setShowEvalModal(false); return; }
      const res = await evaluateDocument(documentId, selectedRefId);
      setEvalResult(res);
    } catch (e: any) {
      setEvalResult({ status: 'error', message: e?.response?.data?.detail || '평가 요청 실패' });
    } finally {
      setIsEvaluating(false);
    }
  };


  const submit = async () => {
    if (!documentId || isSubmitting || !confirm('팀장에게 검토를 위해 제출하시겠습니까?')) return;
    setIsSubmitting(true);
    try {
      if (!await saves.save()) return;
      const result = await submitDocument(documentId);
      if (result.status === 'success') saves.markSubmitted();
      alert(result.message || '제출되었습니다.');
    } catch (error: any) {
      alert(error?.response?.data?.message || '제출에 실패했습니다.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const closeMath = (apply: boolean) => {
    const q = quillRef.current;
    const el = mathTargetElRef.current;
    if (apply && q && el && q.root.contains(el) && mathTex !== mathPrevTexRef.current) {
      const index = q.getIndex(Q.find(el));
      // quilljs-markdown needs an active editor selection during user deletions.
      q.focus({ preventScroll: true });
      q.updateContents(new Delta().retain(index).delete(1).insert({ 'sg-math-block': { tex: mathTex } }), 'user');
      q.setSelection(index + 1, 0, 'silent');
    }
    setMathOpen(false);
    mathOpenRef.current = false;
    mathTargetElRef.current = null;
  };

  const status = {
    loading: loadError || (uploadErrorMessage ? '업로드 실패' : '불러오는 중'),
    dirty: '저장 전', saving: '저장 중…', invalid: '제목을 입력하세요',
    saved: documentId ? '저장됨' : '이 탭에 저장됨', error: '저장 실패',
  }[saves.state];
  const disabled = !ready || isSubmitting;
  const backPath = paramDocumentId ? '/library' : '/summary';

  return (
    <Layout activeMenu="summary" beforeNavigate={saves.beforeLeave}>
      <div className="center-split-root">
        <div className="editor-bars">
          <div className="editor-actions">
            <button aria-label={paramDocumentId ? '보관함으로' : '문서 작성으로'}
              onClick={async () => { if (await saves.beforeLeave()) navigate(backPath); }}>
              <FiArrowLeft />
            </button>
            <div className="editor-name">
              <input aria-label="문서 제목" value={documentTitle} disabled={disabled} maxLength={200}
                placeholder="제목 없는 문서" onChange={e => saves.rename(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) quillRef.current?.focus(); }} />
              <span role="status" data-save={saves.state}>{saves.state === 'saved' && <FiCheck />}{status}</span>
            </div>
            <div className="editor-commands">
              <button disabled={disabled || saves.state === 'saving'} onClick={saves.save} aria-label="저장" title="저장 (⌘/Ctrl + S)">
                <FiSave /><span>{saves.state === 'error' ? '다시 저장' : '저장'}</span>
              </button>
              <button disabled={disabled} onClick={handleExportPdf} title="PDF 내보내기" aria-label="PDF 내보내기"><FiDownload /><span>PDF</span></button>
              <button disabled={disabled} onClick={() => setDraftMargins(margins)} title="페이지 여백" aria-label="페이지 여백"><FiMaximize /><span>여백</span></button>
              {documentId && <button disabled={disabled} onClick={handleOpenEval} title="문서 평가" aria-label="문서 평가"><FiCheckCircle /><span>평가</span></button>}
              {documentId && docSourceId != null && <button disabled={disabled} onClick={submit} title="팀장에게 검토 요청" aria-label="제출">
                <FiSend /><span>{isSubmitting ? '제출 중…' : '제출'}</span>
              </button>}
            </div>
            <button className="bot-toggle" aria-expanded={botOpen} aria-controls="editor-bot" onClick={() => {
              if (botOpen) botPanel.current?.collapse();
              else botPanel.current?.resize(compact ? "42%" : Math.min(400, Math.max(310, window.innerWidth * 0.28)));
            }}><FiMessageSquare />SHOW-BOT</button>
          </div>
          <EditorToolbar editor={quillRef.current} disabled={disabled} insert={command => insertRef.current?.(command)} />
        </div>
        <Group orientation={compact ? "vertical" : "horizontal"} className="center-split-group">
          <Panel minSize="35%" className="pane pane-center">
            <div className="doc-pane">
              <div ref={documentContainerRef} className="doc-pane-inner">
                <div
                  className="center-document"
                  style={{
                    // Scale only the on-screen page margins. The PDF uses the original values.
                    padding: [margins.top, margins.right, margins.bottom, margins.left]
                      .map(value => `${value * (compact ? 0.35 : 1)}px`).join(' '),
                    position: 'relative',
                  }}
                >
                  <div ref={editorRef} className="document-input" />
                  {(isLoadingDoc || loadError) && (
                    <div
                      style={{
                        position: 'absolute', inset: 0, background: 'rgba(255,255,255,0.92)',
                        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
                        zIndex: 100, gap: 12,
                      }}
                    >
                      {loadError ? (
                        <p style={{ color: '#dc2626', fontSize: 14 }}>{loadError}</p>
                      ) : (
                        <>
                          <div
                            style={{
                              width: 40, height: 40, border: '3px solid #e5e7eb',
                              borderTop: '3px solid #4f46e5', borderRadius: '50%',
                              animation: 'spin 0.8s linear infinite',
                            }}
                          />
                          <p style={{ color: '#6b7280', fontSize: 13 }}>문서 불러오는 중...</p>
                          <style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
                        </>
                      )}
                    </div>
                  )}
                  {tablePlus && (
                    <>
                      {/* 열 추가(오른쪽) */}
                      <div
                        className="sg-table-plus sg-table-plus--col"
                        style={{
                          top: tablePlus.top + tablePlus.h / 2 - 32,
                          left: tablePlus.left + tablePlus.w + 10,
                        }}
                        onMouseDown={(e) => {
                          e.preventDefault();
                          tableApiRef.current.addCol?.("right");
                          requestAnimationFrame(() => tableApiRef.current.refresh?.());
                        }}
                        title="열 추가"
                      >
                        +
                      </div>

                      {/* 행 추가(아래) */}
                      <div
                        className="sg-table-plus sg-table-plus--row"
                        style={{
                          top: tablePlus.top + tablePlus.h + 10,
                          left: tablePlus.left + tablePlus.w / 2 - 32,
                        }}
                        onMouseDown={(e) => {
                          e.preventDefault();
                          tableApiRef.current.addRow?.("below");
                          requestAnimationFrame(() => tableApiRef.current.refresh?.());
                        }}
                        title="행 추가"
                      >
                        +
                      </div>
                    </>
                  )}

                  {mathOpen && createPortal(
                    <div className="sg-math-editor" role="dialog" aria-label="수식 편집"
                      style={{ top: `clamp(12px, ${mathPos.top}px, 100dvh - 240px)`,
                               left: `clamp(12px, ${mathPos.left}px, 100vw - 572px)` }}>
                      <div className="math-preview" dangerouslySetInnerHTML={{ __html: renderKatexHtml(mathTex) }} />
                      <textarea ref={mathInputRef} className="sg-math-textarea" aria-label="수식 입력"
                        placeholder="LaTeX 수식 입력" value={mathTex} onChange={e => setMathTex(e.target.value)}
                        onKeyDown={e => {
                          if (e.nativeEvent.isComposing) return;
                          if (e.key === 'Escape') closeMath(false);
                          if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); closeMath(true); }
                        }} />
                      <div className="sg-math-actions">
                        <button className="sg-math-btn ghost" onClick={() => closeMath(false)}>취소</button>
                        <button className="sg-math-btn" onClick={() => closeMath(true)}>적용</button>
                      </div>
                    </div>,
                    document.body
                  )}
                </div>
              </div>
            </div>
          </Panel>

          <Separator className="resize-handle" />

          <Panel panelRef={botPanel} collapsible collapsedSize={0} defaultSize={0}
            minSize={compact ? "30%" : 300} maxSize="55%" onResize={({ inPixels }) => {
              if (inPixels > 0) setBotMounted(true);
              setBotOpen(inPixels > 0);
            }}
            className="pane pane-right">
            <div className="right-pane" id="editor-bot" aria-hidden={!botOpen}>
              <div className="panel-tabs">
                {(['chat', 'feedback', 'reference'] as const).map((tab, index) => (
                  <button key={tab} className={`panel-tab ${activeTab === tab ? 'active' : ''}`}
                    aria-pressed={activeTab === tab} onClick={() => setActiveTab(tab)}>
                    {['SHOW-BOT', '피드백', '참고자료'][index]}
                  </button>
                ))}
                <button aria-label="SHOW-BOT 닫기" onClick={() => botPanel.current?.collapse()}><FiX /></button>
              </div>
              <div className="right-pane-body">
                {botMounted && renderPanelContent()}
              </div>
            </div>
          </Panel>

        </Group>

        {draftMargins && (
          <div
            className="margin-modal-overlay"
            onClick={() => setDraftMargins(null)}
          >
            <div
              className="margin-modal" role="dialog" aria-label="페이지 여백" aria-modal="true"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="margin-modal-head">
                <div className="margin-modal-title">페이지 여백</div>
                <button
                  type="button"
                  className="margin-modal-close"
                  onClick={() => setDraftMargins(null)}
                  aria-label="닫기"
                >
                  ×
                </button>
              </div>

              <form onSubmit={e => {
                e.preventDefault();
                userOverrodeMarginsRef.current = true;
                setMargins(draftMargins);
                setDraftMargins(null);
              }}>
                <div className="margin-modal-grid">
                  {(['top', 'bottom', 'left', 'right'] as const).map((side, i) => (
                    <label key={side}>
                      {['위', '아래', '왼쪽', '오른쪽'][i]}
                      <input type="number" required defaultValue={draftMargins[side]} min={0} max={250}
                        onChange={e => setDraftMargins({ ...draftMargins, [side]: Number(e.target.value) })} />
                      px
                    </label>
                  ))}
                </div>
                <div className="margin-modal-actions">
                  <button type="button" className="margin-modal-close-btn" onClick={() => setDraftMargins(null)}>취소</button>
                  <button type="submit" className="margin-modal-apply">적용</button>
                </div>
              </form>
            </div>
          </div>
        )}
      </div>

      {/* 문서 평가 모달 */}
      {showEvalModal && createPortal(
        <div
          style={{
            position: 'fixed', inset: 0, zIndex: 9999,
            background: 'rgba(0,0,0,0.4)', display: 'flex',
            alignItems: 'center', justifyContent: 'center',
          }}
          onClick={() => setShowEvalModal(false)}
        >
          <div
            style={{
              color: '#172136', background: '#fff', borderRadius: 12, padding: '28px 32px',
              width: 'min(92vw, 480px)', maxHeight: '90dvh', overflow: 'auto', boxSizing: 'border-box', boxShadow: '0 8px 32px rgba(0,0,0,0.18)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3 style={{ margin: '0 0 18px', fontSize: 18 }}>문서 평가</h3>

            <div style={{ marginBottom: 16 }}>
              <label style={{ display: 'block', marginBottom: 6, fontWeight: 600, fontSize: 13 }}>
                레퍼런스 문서 (비교 기준)
              </label>
              {approvedDocs.length === 0 ? (
                <p style={{ color: '#999', fontSize: 13 }}>팀에 승인된 문서가 없습니다.</p>
              ) : (
                <select
                  value={selectedRefId || ''}
                  onChange={(e) => setSelectedRefId(Number(e.target.value))}
                  style={{
                    width: '100%', padding: '8px 10px', borderRadius: 6,
                    border: '1px solid #ddd', fontSize: 13,
                  }}
                >
                  {approvedDocs.map((doc) => (
                    <option key={doc.id} value={doc.id}>
                      {doc.title} ({doc.register_date?.split('T')[0] || '날짜 없음'})
                    </option>
                  ))}
                </select>
              )}
              {approvedDocs.length > 0 && (
                <p style={{ color: '#888', fontSize: 11, marginTop: 4 }}>
                  기본값: 가장 최근 승인된 문서
                </p>
              )}
            </div>

            <div style={{ display: 'flex', gap: 10, marginBottom: 16 }}>
              <button
                onClick={handleEvaluate}
                disabled={isEvaluating || approvedDocs.length === 0}
                style={{
                  flex: 1, padding: '10px 0', borderRadius: 8, border: 'none',
                  background: approvedDocs.length === 0 ? '#ccc' : '#0055ff',
                  color: '#fff', fontWeight: 600, fontSize: 14, cursor: 'pointer',
                }}
              >
                {isEvaluating ? '평가 중...' : '평가 실행'}
              </button>
              <button
                onClick={() => setShowEvalModal(false)}
                style={{
                  padding: '10px 20px', borderRadius: 8, border: '1px solid #ddd',
                  background: '#fff', fontSize: 14, cursor: 'pointer',
                }}
              >
                닫기
              </button>
            </div>

            {evalResult && (
              <div style={{
                background: evalResult.status === 'error' ? '#fef2f2' : '#f0fdf4',
                borderRadius: 8, padding: '14px 16px', fontSize: 13,
              }}>
                {evalResult.status === 'error' ? (
                  <p style={{ color: '#dc2626', margin: 0 }}>{evalResult.message}</p>
                ) : (
                  <>
                    <p style={{ margin: '0 0 6px', fontWeight: 600, color: '#166534' }}>
                      {evalResult.message || '평가 완료'}
                    </p>
                    <p style={{ margin: 0, color: '#555', fontSize: 12 }}>
                      레퍼런스: 문서 #{evalResult.data?.ref_document_id} / 평가 대상: 문서 #{evalResult.data?.inp_document_id}
                    </p>
                  </>
                )}
              </div>
            )}
          </div>
        </div>,
        document.body
      )}
    </Layout>
  );
}

