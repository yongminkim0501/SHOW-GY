import { useLayoutEffect, useRef } from 'react';
import { FiArrowUpRight, FiGithub } from 'react-icons/fi';
import Header from '../components/Header';
import DeviceGuide from './intro/DeviceGuide';
import FeatureScenes from './intro/FeatureScenes';
import PageContents from './intro/PageContents';
import { attachWalkthroughs } from './intro/walkthroughs';
import '../styles/intro.css';

function jump(id: string) {
  document.getElementById(id)?.scrollIntoView();
}

export default function Home() {
  const root = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
    return attachWalkthroughs(root.current!);
  }, []);

  return (
    <main id="atlas" ref={root}>
      <div className="reading" aria-hidden="true" />
      <Header activeMenu="home" />
      <div className="cover">
        <h1>
          우리 팀의 방식으로
          <br />
          문서 작성을 더 쉽게
        </h1>
        <p>여러 자료를 한 장의 보고서로, 초안부터 팀 승인까지.</p>
        <div className="fan" aria-hidden="true">
          <div className="sheet left">
            <b>3월 프로젝트 보고서</b>
            <div className="bars">
              <i></i>
              <i></i>
              <i></i>
              <i></i>
              <i></i>
            </div>
            <div className="lines"></div>
          </div>
          <div className="sheet right">
            <b>모바일 사용성 조사</b>
            <div className="lines"></div>
            <div className="donut"></div>
          </div>
          <div className="sheet front">
            <small>SHOW-GY　 /　 AI 요약</small>
            <b>서비스 개선 회의록</b>
            <div className="lines"></div>
            <mark>가입 절차를 세 단계로 줄이기로 했어요.</mark>
            <div className="lines"></div>
          </div>
        </div>
      </div>

      <PageContents />
      <FeatureScenes />
      <DeviceGuide desktop />
      <DeviceGuide />
      <div className="pipeline" id="ai">
        <em>SHOW-GY 기술</em>
        <h2>
          자료를 읽고, 초안을 쓰고,
          <br />
          대화로 다듬어요
        </h2>
        <p>
          Gemini와 Claude가 문서별 분석과 통합 요약을 맡아요.
          <br />
          챗봇은 LangChain과 LangGraph로 검색과 수정 요청을 처리해요.
        </p>
        <div className="route">
          <div>
            <small>01　Gemini</small>
            <b>자료 분석</b>양식과 본문 구분
          </div>
          <span>→</span>
          <div>
            <small>02　Claude</small>
            <b>초안 작성</b>여러 문서의 내용 통합
          </div>
          <span>→</span>
          <div>
            <small>03　SHOW-BOT</small>
            <b>대화형 편집</b>검색과 수정 제안
          </div>
        </div>
      </div>
      <footer id="about">
        <div className="footline">
          <div className="footer-credit">
            <strong>SHOW-GY</strong>
            <span>© 2026 SHOW-GY</span>
            <p>
              2026.06 <span>HANYANG UNIV - ERICA</span> 졸업 프로젝트를 기준으로 디자인 개선과 기능 개선 작업 중{' '}
              <span>(2026.12.13~)</span>
            </p>
          </div>
          <div className="footer-actions">
            <a href="https://github.com/yongminkim0501/SHOW-GY/tree/feat/ui-renewal#readme"
              target="_blank" rel="noopener noreferrer" aria-label="GitHub에서 프로젝트 소개 보기 (새 탭)">
              <FiGithub aria-hidden="true" /> GitHub <FiArrowUpRight aria-hidden="true" />
            </a>
            <button onClick={() => jump('top')}>맨 위로 ↑</button>
          </div>
        </div>
      </footer>
    </main>
  );
}
