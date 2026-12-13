import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FiArrowLeft, FiArrowRight, FiArrowUpRight, FiCheck, FiFileText, FiMessageCircle } from 'react-icons/fi';
import Layout from '../components/Layout';
import DocumentPreview from '../components/DocumentPreview';
import '../styles/home.css';

const features = [
  {
    label: 'AI SUMMARY', title: '긴 문서도', accent: '핵심만 한눈에.',
    description: '회의록부터 보고서까지, 필요한 부분을 골라 요약하세요.',
    action: '문서 요약 시작하기', path: '/summary', heading: '원하는 관점으로 요약하기',
    detail: '파일을 여러 개 올리고 예산, 일정 등 비교할 기준을 지정할 수 있어요.',
  },
  {
    label: 'TEAM RULES', title: '함께 쓴 문서에', accent: '하나의 기준을.',
    description: '팀의 작성 규칙을 정하고 검토할 내용을 공유하세요.',
    action: '팀 관리하기', path: '/mypage', heading: '팀의 작성 규칙 맞추기',
    detail: '팀을 만들고 문서 형식과 표현에 관한 기준을 구성원과 공유하세요.',
  },
  {
    label: 'AI FEEDBACK', title: '다시 읽는 문서에', accent: '새로운 시선을.',
    description: '보관함에서 문서를 열고 AI에게 수정할 부분을 물어보세요.',
    action: '문서보관함 열기', path: '/library', heading: '피드백과 함께 다듬기',
    detail: '편집기에서 챗봇과 대화하고 피드백과 참고자료를 확인하세요.',
  },
] as const;

function Example({ index }: { index: number }) {
  return (
    <div aria-hidden="true" className={'example-cover example-' + index}>
      <div className="example-sheet">
        {index === 0 && <>
          <strong><FiFileText /> 주간 회의록.pdf</strong>
          <i /><i /><i />
          <div className="example-note">✳ &nbsp; 핵심 요약</div>
        </>}
        {index === 1 && <>
          <strong>팀 문서 작성 규칙</strong>
          {['제목에 회의 날짜 표기', '담당자와 기한 명시', '참고자료 출처 표시'].map(rule =>
            <span key={rule}><FiCheck />{rule}</span>)}
        </>}
        {index === 2 && <>
          <strong><FiMessageCircle /> AI 피드백</strong>
          <del>다음 주 중으로 공유합니다.</del>
          <div className="example-note">금요일까지 공유합니다.</div>
        </>}
      </div>
    </div>
  );
}

export default function Home() {
  const [index, setIndex] = useState(0);
  const current = features[index];
  const navigate = useNavigate();
  const start = (path: string) => {
    if (localStorage.getItem('user')) navigate(path);
    else navigate('/login', { state: { from: path } });
  };

  return (
    <Layout activeMenu="home">
      <main>
        <section className="home-intro" aria-label="서비스 소개">
          <div className="sg-shell intro-content">
            <div aria-live="polite" aria-atomic="true">
              <span className="sg-eyebrow"><i />SHOW-GY &nbsp;/&nbsp; {current.label}</span>
              <h1>{current.title}<br /><span>{current.accent}</span></h1>
              <p>{current.description}</p>
              <button className="sg-action hero-start" onClick={() => start(current.path)}>
                {current.action} <FiArrowRight aria-hidden="true" />
              </button>
            </div>
            <DocumentPreview key={current.label} kind={current.label} />
            <div className="intro-controls">
              <div className="intro-dots">
                {features.map((feature, i) => (
                  <button key={feature.label} aria-label={feature.heading} aria-pressed={index === i}
                    onClick={() => setIndex(i)} />
                ))}
              </div>
              <div className="intro-arrows">
                <button aria-label="이전 슬라이드" onClick={() => setIndex((index + features.length - 1) % features.length)}><FiArrowLeft /></button>
                <button aria-label="다음 슬라이드" onClick={() => setIndex((index + 1) % features.length)}><FiArrowRight /></button>
              </div>
            </div>
          </div>
        </section>
        <section className="sg-shell home-section">
          <div className="home-heading">
            <div><span className="sg-eyebrow">HOW TO USE</span><h2>문서를 다루는 세 가지 방법</h2></div>
            <button onClick={() => start('/library')}>문서보관함 <FiArrowRight /></button>
          </div>
          <div className="feature-grid">
            {features.map((feature, i) => (
              <button key={feature.label} className="feature-link" onClick={() => start(feature.path)}>
                <Example index={i} />
                <span className="sg-eyebrow">0{i + 1} &nbsp;/&nbsp; {feature.label}</span>
                <strong>{feature.heading} <FiArrowUpRight /></strong>
                <p>{feature.detail}</p>
              </button>
            ))}
          </div>
        </section>
        <section className="sg-shell home-section partners">
          <div className="home-heading">
            <div><span className="sg-eyebrow">ABOUT SHOW-GY</span><h2>함께 만든 사람들</h2></div>
            <Link to="/showgy">팀 소개 <FiArrowUpRight /></Link>
          </div>
          <div className="partner-grid">
            <div><h3>한양대학교 ERICA</h3><p>소프트웨어융합대학 · 경기도 안산시 상록구 한양대학로 55</p></div>
            <div><h3>롯데이노베이트</h3><p>산학 연계 협력 기업 · 서울특별시 금천구 가산디지털2로 179</p></div>
          </div>
          <a href="mailto:showgy0706@gmail.com">showgy0706@gmail.com</a>
        </section>
      </main>
    </Layout>
  );
}
