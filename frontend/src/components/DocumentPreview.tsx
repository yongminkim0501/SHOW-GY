import { useState } from 'react';
import { FiFileText } from 'react-icons/fi';

const previews = {
  'AI SUMMARY': [
    {
      label: '핵심 요약',
      source: '신규 가입 절차를 다섯 단계에서 세 단계로 줄이기로 했습니다. 모바일에서 먼저 적용하고, 이후 웹으로 확대합니다.',
      result: '가입 절차를 5단계에서 3단계로 줄이고 모바일에 먼저 적용합니다.',
    },
    {
      label: '일정',
      source: '시안은 3월 12일까지 확정합니다. 사용성 테스트는 3월 15일에 진행하고, 결과는 3월 18일에 공유합니다.',
      result: '3/12 시안 확정 → 3/15 사용성 테스트 → 3/18 결과 공유',
    },
    {
      label: '담당자',
      source: '지난번 논의한 대로 지우가 가입 화면을 설계합니다. 민준은 테스트를 진행하고 결과 보고서를 작성합니다.',
      result: '지우는 가입 화면 설계, 민준은 테스트 진행과 결과 보고를 맡습니다.',
    },
  ],
  'TEAM RULES': [
    { label: '제목', source: '서비스 개선 회의', result: '제목에 회의 날짜를 넣어주세요. 예시  3월 8일 서비스 개선 회의' },
    { label: '담당자', source: '가입 화면 시안을 3월 12일까지 확정합니다.', result: '담당자가 빠졌어요. 시안을 확정할 사람을 명시해주세요.' },
    { label: '기한', source: '민준이 사용성 테스트 결과를 공유합니다.', result: '공유 날짜가 빠졌어요. 결과를 전달할 기한을 적어주세요.' },
  ],
  'AI FEEDBACK': [
    { label: '간결하게', source: '가입 단계의 수를 줄이는 방향으로 진행하기로 결정했습니다.', result: '가입 단계를 줄이기로 했습니다.' },
    { label: '구체적으로', source: '다음 주 중으로 테스트 결과를 팀에 공유할 예정입니다.', result: '3월 18일에 테스트 결과를 팀에 공유합니다.' },
    { label: '능동형으로', source: '테스트 결과 보고서가 민준에 의해 작성됩니다.', result: '민준이 테스트 결과 보고서를 작성합니다.' },
  ],
};

export type PreviewKind = keyof typeof previews;

export default function DocumentPreview({ kind }: { kind: PreviewKind }) {
  const [selected, setSelected] = useState(0);
  const options = previews[kind];
  const sample = options[selected];
  const heading = kind === 'AI SUMMARY' ? 'AI 요약' : kind === 'TEAM RULES' ? '규칙 검토' : '수정 제안';

  return (
    <section className="doc-preview" aria-label={heading + ' 예시'}>
      <div className="preview-file">
        <FiFileText aria-hidden="true" size={20} />
        <strong>서비스 개선 회의록.pdf</strong>
        <span>예시 문서</span>
      </div>
      <div className="preview-options" role="group" aria-label={heading + ' 기준'}>
        {options.map(({ label }, i) => (
          <button key={label} aria-pressed={selected === i} onClick={() => setSelected(i)}>
            {label}
          </button>
        ))}
      </div>
      <div aria-live="polite" aria-atomic="true">
        <p className="preview-source">{sample.source}</p>
        <div className="preview-result">
          <strong><span aria-hidden="true">✳</span> {heading}</strong>
          <p>{sample.result}</p>
        </div>
      </div>
    </section>
  );
}
