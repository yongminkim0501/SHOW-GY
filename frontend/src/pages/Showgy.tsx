import { useLayoutEffect } from 'react';
import { Link } from 'react-router-dom';
import Header from '../components/Header';
import '../styles/information.css';

import sukjae from '../assets/image/Suckjae.jpeg';
import yongmin from '../assets/image/Yongmin.jpeg';
import chaewoo from '../assets/image/Chaewoo.jpeg';
import sungchul from '../assets/image/sungchul.jpeg';
import wonjun from '../assets/image/Wonjun.jpeg';
import gaeun from '../assets/image/Gaeun.jpeg';
import hyojin from '../assets/image/Hyojin.jpeg';

const members = [
  { name: '임석재', role: '팀 멘토', field: '롯데이노베이트', image: sukjae },
  { name: '김용민', role: '팀장 · 백엔드 개발', field: '컴퓨터과학', image: yongmin },
  { name: '이채우', role: 'AI 모델 학습', field: '컴퓨터과학', image: chaewoo },
  { name: '박성철', role: '프론트엔드 개발', field: '수리데이터과학', image: sungchul },
  { name: '황원준', role: '백엔드 개발', field: '수리데이터과학', image: wonjun },
  { name: '이가은', role: 'AI 모델 학습', field: '인공지능', image: gaeun },
  { name: '김효진', role: '프론트엔드 개발', field: '수리데이터과학', image: hyojin },
];

export default function Showgy() {
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  return (
    <div className="team-page">
      <Header activeMenu="showgy" />
      <main>
        <div className="team-intro">
          <span>팀 소개</span>
          <h1>SHOW-GY를 만든 사람들</h1>
          <p>한양대학교 ERICA 학생 여섯 명과 롯데이노베이트 멘토가 함께 만들었어요.</p>
        </div>
        <ul className="team-members" aria-label="팀 구성원">
          {members.map(({ name, role, field, image }) => (
            <li key={name}>
              <div className="team-portrait">
                <img src={image} alt="" />
              </div>
              <h2>{name}</h2>
              <p>{role}</p>
              <span>{field}</span>
            </li>
          ))}
        </ul>
      </main>
      <footer>
        <div>
          <strong>© 2026 SHOW-GY</strong>
          <span>(15588) 경기도 안산시 상록구 한양대학로 55</span>
        </div>
        <Link to="/">메인으로 돌아가기 →</Link>
      </footer>
    </div>
  );
}
