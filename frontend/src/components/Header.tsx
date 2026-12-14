import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import '../styles/design.css';

interface HeaderProps {
  beforeNavigate?: () => Promise<boolean>;
  activeMenu?: 'home' | 'summary' | 'library' | 'login' | 'mypage' | 'showgy';
}

function readNickname(): string | null {
  try {
    const stored = localStorage.getItem('user');
    if (!stored) return null;
    const user = JSON.parse(stored);
    return user.nickname || user.name || '사용자';
  } catch {
    return null;
  }
}

export default function Header({ beforeNavigate, activeMenu = 'home' }: HeaderProps) {
  const route = useNavigate();
  const [userNickname, setUserNickname] = useState(readNickname);

  useEffect(() => {
    const loadUser = () => setUserNickname(readNickname());
    window.addEventListener('storage', loadUser);
    window.addEventListener('userLogin', loadUser);
    window.addEventListener('userLogout', loadUser);
    return () => {
      window.removeEventListener('storage', loadUser);
      window.removeEventListener('userLogin', loadUser);
      window.removeEventListener('userLogout', loadUser);
    };
  }, []);

  async function navigate(path: string) {
    if (!beforeNavigate || (await beforeNavigate())) route(path);
  }

  function requireAuth(nextPath: string) {
    if (!userNickname) {
      alert('로그인이 필요한 페이지입니다');
      return navigate('/login');
    }
    return navigate(nextPath);
  }

  function goHome() {
    if (activeMenu === 'home') document.getElementById('top')?.scrollIntoView();
    else navigate('/');
  }

  return (
    <header id="top" className="work-header">
      <nav aria-label="주 메뉴">
        <button className="work-brand" onClick={goHome} aria-label="SHOW-GY 홈">
          SHOW-GY
        </button>
        <button aria-current={activeMenu === 'summary' ? 'page' : undefined} onClick={() => requireAuth('/summary')}>
          문서 작성
        </button>
        <button aria-current={activeMenu === 'library' ? 'page' : undefined} onClick={() => requireAuth('/library')}>
          보관함
        </button>
        <button
          className="work-account"
          aria-current={activeMenu === 'mypage' || activeMenu === 'login' ? 'page' : undefined}
          onClick={() => navigate(userNickname ? '/mypage' : '/login')}
          aria-label={userNickname ? '마이페이지' : '로그인'}
        >
          {userNickname ? userNickname + '님' : '로그인'}
        </button>
      </nav>
    </header>
  );
}
