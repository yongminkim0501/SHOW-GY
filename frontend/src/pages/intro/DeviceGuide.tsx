import { useLayoutEffect, useRef, useState, type CSSProperties } from 'react';

const steps = [
  {
    title: '문서 모아보기',
    summary: '여러 파일을 한 번에 올려 보세요.',
    detail: '회의록과 보고서를 한곳에서 확인할 수 있어요.',
    heading: '이번 주 문서',
    lines: ['서비스 개선 회의록.pdf', '모바일 사용성 조사.pdf', '3월 프로젝트 보고서.pdf'],
  },
  {
    title: '핵심만 요약하기',
    summary: '궁금한 내용을 한 줄로 적어 보세요.',
    detail: '긴 회의록에서도 결정 사항과 일정을 골라 정리해요.',
    heading: 'AI 요약',
    lines: [
      '가입 절차를 5단계에서 3단계로 줄여요.',
      '3월 12일   가입 화면 시안 확정',
      '3월 15일   사용성 테스트 진행',
    ],
  },
  {
    title: 'AI 피드백 받기',
    summary: '모호한 표현을 찾아 더 명확하게 다듬어 보세요.',
    detail: '수정 전후를 비교하고 원하는 제안만 반영하세요.',
    heading: '표현 다듬기',
    lines: [
      '다음 주 중으로 공유합니다.',
      '3월 12일까지 시안을 공유합니다.',
      '기한과 대상을 구체적으로 적었어요.',
    ],
  },
  {
    title: '팀과 검토하기',
    summary: '팀의 작성 규칙을 확인하고 검토를 요청하세요.',
    detail: '제출한 문서의 진행 상황도 한눈에 보여요.',
    heading: '팀 검토',
    lines: ['서비스 개선 회의록', '작성 규칙 확인 완료', '서비스 기획팀에 검토 요청'],
  },
];

function moveToStep(id: string, step: number) {
  const story = document.getElementById(id)!;
  const distance = story.offsetHeight - story.querySelector('section')!.offsetHeight;
  const fraction = step ? (step + 0.38) / steps.length : 0;
  window.scrollTo(0, Math.round(story.offsetTop + distance * fraction));
  story.querySelectorAll<HTMLButtonElement>('.tab')[step].focus({ preventScroll: true });
}

export default function DeviceGuide({ desktop = false }: { desktop?: boolean }) {
  const id = desktop ? 'device' : 'mobile';
  const ref = useRef<HTMLDivElement>(null);
  const [active, setActive] = useState(0);

  useLayoutEffect(() => {
    const story = ref.current!;
    const section = story.querySelector('section')!;
    const stage = story.querySelector('article')!;
    function update() {
      const progress =
        (window.scrollY - story.offsetTop) / Math.max(1, story.offsetHeight - section.offsetHeight);
      setActive(Math.min(steps.length - 1, Math.max(0, Math.floor(progress * steps.length))));
    }
    function fit() {
      const small = matchMedia('(max-aspect-ratio: 9/10)').matches;
      const scale = Math.min(section.clientWidth / (small ? 390 : 1440), section.clientHeight / (small ? 815 : 960));
      stage.style.setProperty('--k', String(scale));
      update();
    }
    fit();
    window.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', fit);
    return () => {
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', fit);
    };
  }, []);

  function advance(index: number) {
    if (index < steps.length - 1) moveToStep(id, index + 1);
    else if (desktop) moveToStep('mobile', 0);
    else document.getElementById('ai')?.scrollIntoView();
  }

  const cards = (floating: boolean) =>
    steps.map(({ heading, lines }, index) => (
      <div
        key={heading}
        className={`card${floating ? ' float' : ''}${active === index ? ' active' : ''}`}
        style={{ '--n': index } as CSSProperties}
      >
        <strong>{heading}</strong>
        {lines.map((line) => (
          <div key={line}>{line}</div>
        ))}
      </div>
    ));

  return (
    <div className={desktop ? 'story computer' : 'story'} id={id} ref={ref}>
      <section>
        <article style={{ '--i': active } as CSSProperties}>
          <aside>
            <h1>
              {desktop ? (
                <>
                  긴 문서를 다루는 일,
                  <br />
                  이렇게 간단하게
                </>
              ) : (
                <>
                  모바일에서도
                  <br />
                  확인 가능해요
                </>
              )}
            </h1>
            {steps.map(({ title, summary, detail }, index) => (
              <div key={title} className={active === index ? 'item active' : 'item'}>
                <button
                  className="tab"
                  aria-expanded={active === index}
                  aria-controls={id + index}
                  onClick={() => moveToStep(id, index)}
                >
                  {title}
                </button>
                <div className="info" id={id + index} aria-hidden={active !== index}>
                  <p>
                    {summary}
                    <br />
                    {detail}
                  </p>
                  <button
                    className="next"
                    tabIndex={active === index ? 0 : -1}
                    onClick={() => advance(index)}
                  >
                    {index < steps.length - 1 ? '다음 단계' : desktop ? '모바일 보기' : 'AI 기술 보기'}
                    <b>→</b>
                  </button>
                </div>
              </div>
            ))}
          </aside>
          {desktop ? (
            <div className="monitor" aria-hidden="true">
              <div className="demo-workspace">
                <div className="sidebar">
                  <strong>SHOW-GY</strong>
                  {steps.map(({ title }, index) => (
                    <div className={active === index ? 'active' : ''} key={title}>
                      {title}
                    </div>
                  ))}
                  <small>서비스 기획팀</small>
                </div>
                <div className="desk">
                  <header>내 작업 공간</header>
                  <div className="stack">{cards(false)}</div>
                </div>
              </div>
              {cards(true)}
            </div>
          ) : (
            <div className="phone" aria-hidden="true">
              <div className="screen">
                <div className="stack">
                  <header>
                    SHOW-GY <small>서비스 기획팀</small>
                  </header>
                  {cards(false)}
                </div>
              </div>
              {cards(true)}
            </div>
          )}
        </article>
      </section>
    </div>
  );
}
