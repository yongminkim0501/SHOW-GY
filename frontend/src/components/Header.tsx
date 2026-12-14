import { useNavigate } from 'react-router-dom';
import { useState, useEffect } from 'react';
import '../styles/design.css';
import logo from '../assets/image/logo.png';

interface HeaderProps {
  beforeNavigate?: () => Promise<boolean>;
  activeMenu?: 'home' | 'summary' | 'library' | 'login' | 'mypage' | 'showgy';
}

{/*헤더 컴포넌트*/}
function Header({
  beforeNavigate,
  activeMenu = 'home',
}: HeaderProps) {
  {/*라우터 네비게이션 훅*/}
  const route = useNavigate();
  const navigate = async (path: string) => {
    if (!beforeNavigate || await beforeNavigate()) route(path);
  };
  {/*사용자 닉네임 상태*/}
  const [userNickname, setUserNickname] = useState<string | null>(null);
  {/*모바일 메뉴 열림 상태*/}
  const [mobileOpen, setMobileOpen] = useState(false);

  {/*공통 가드: 로그인(닉네임)만 확인 (토큰은 쿠키로 서버가 검증)*/}
  const requireAuth = (nextPath: string) => {
    if (!userNickname) {
      console.warn("[AUTH] blocked: no user");
      alert("로그인이 필요한 페이지입니다");
      navigate("/login");
      setMobileOpen(false);
      return;
    }
    navigate(nextPath);
    setMobileOpen(false);
  };

  {/*사용자 정보 로드*/}
  useEffect(() => {
    const loadUser = () => {
      const userStr = localStorage.getItem('user');
      if (userStr) {
        try {
          const user = JSON.parse(userStr);
          setUserNickname(user.nickname || user.name || '사용자');
          return;
        } catch (e) {
        }
      }
      setUserNickname(null);
    };
    loadUser();
    window.addEventListener('storage', loadUser);
    window.addEventListener('userLogin', loadUser as EventListener);
    return () => {
      window.removeEventListener('storage', loadUser);
      window.removeEventListener('userLogin', loadUser as EventListener);
    };
  }, []);

  if (activeMenu === "home") {
    const jump = (id: string) => document.getElementById(id)?.scrollIntoView();
    return (
      <nav id="top" aria-label="주 메뉴">
        <button className="intro-brand" onClick={() => jump('top')}>SHOW-GY</button>
        <div className="intro-features">
          <button onClick={() => jump('format')}>양식 작성</button>
          <button onClick={() => jump('bot')}>AI 편집</button>
          <button onClick={() => jump('check')}>문서 평가</button>
          <button onClick={() => jump('archive')}>승인과 보관</button>
          <button className="pill" onClick={() => jump('device')}>사용법 보기 ↓</button>
        </div>
        <div className="intro-account">
          <button onClick={() => requireAuth('/summary')}>문서 작성</button>
          <button onClick={() => requireAuth('/library')}>보관함</button>
          <button onClick={() => navigate(userNickname ? '/mypage' : '/login')}
            aria-label={userNickname ? "마이페이지" : "로그인"}>
            {userNickname ? userNickname + "님" : "로그인"}
          </button>
        </div>
      </nav>
    );
  }

  if (activeMenu !== "showgy") {
    return (
      <header className="work-header">
        <nav aria-label="주 메뉴">
          <button className="work-brand" onClick={() => navigate("/")} aria-label="SHOW-GY 홈">
            SHOW-GY
          </button>
          <button aria-current={activeMenu === "summary" ? "page" : undefined} onClick={() => requireAuth("/summary")}>
            문서 작성
          </button>
          <button aria-current={activeMenu === "library" ? "page" : undefined} onClick={() => requireAuth("/library")}>
            보관함
          </button>
          <button className="work-account" aria-current={activeMenu === "mypage" || activeMenu === "login" ? "page" : undefined}
            onClick={() => userNickname ? requireAuth("/mypage") : navigate("/login")} aria-label={userNickname ? "마이페이지" : "로그인"}>
            {userNickname ? userNickname + "님" : "로그인"}
          </button>
        </nav>
      </header>
    );
  }

  return (
    <div className="header">
      <div className="header-inner">
        <div className="brand" onClick={() => navigate('/showgy')} style={{ cursor: 'pointer' }}>
          <img src={logo} alt="SHOW-GY Logo" className="brand-logo" />
          <span className="brand-text">SHOW-GY</span>
        </div>

        <div className="menu">
          <div style={{ position: 'relative' }}>
            <div className="menu-home" onClick={() => navigate('/')}>
              HOME
            </div>
          </div>

          <div style={{ position: 'relative' }}>
            <div className="menu-summary" onClick={() => requireAuth("/summary")}>
              문서요약
            </div>
          </div>

          <div style={{ position: 'relative' }}>
            <div className="menu-library" onClick={() => requireAuth("/library")}>
              문서보관함
            </div>
          </div>

          <div style={{ position: 'relative' }}>
            <div
              className="menu-login"
              onClick={() => (userNickname ? requireAuth("/mypage") : navigate("/login"))}
            >
              {userNickname ? `${userNickname}님` : "로그인"}
            </div>
          </div>
        </div>

        <button
          className="menu-toggle"
          onClick={() => setMobileOpen(v => !v)}
          aria-label="메뉴 열기"
        >
          ☰
        </button>

      </div>
      
      {mobileOpen && (
        <div className="mobile-menu">
          <div className="mobile-menu-item" onClick={() => { navigate('/'); setMobileOpen(false); }}>HOME</div>
          <div className="mobile-menu-item" onClick={() => requireAuth("/summary")}>
            문서요약
          </div>
          <div className="mobile-menu-item" onClick={() => requireAuth("/library")}>
            문서보관함
          </div>
          <div
            className="mobile-menu-item"
            onClick={() => (userNickname ? requireAuth("/mypage") : navigate("/login"))}
          >
            {userNickname ? `${userNickname}님` : "로그인"}
          </div>
        </div>
      )}

    </div>
  );
}

export default Header;