import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import '../styles/design.css';
import { FiSun, FiMoon, FiMenu, FiX } from 'react-icons/fi';

interface HeaderProps {
  activeMenu?: 'home' | 'summary' | 'library' | 'login' | 'mypage' | 'showgy';
}

export default function Header({ activeMenu = 'home' }: HeaderProps) {
  const [nickname, setNickname] = useState('');
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark');
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const load = () => {
      try {
        const user = JSON.parse(localStorage.getItem('user') || 'null');
        setNickname(user ? user.nickname || user.name || '사용자' : '');
      } catch {
        setNickname('');
      }
    };
    load();
    const events = ['storage', 'userLogin', 'userLogout'];
    events.forEach(event => window.addEventListener(event, load));
    return () => events.forEach(event => window.removeEventListener(event, load));
  }, []);

  const items = [
    ['home', '/', '홈'],
    ['summary', '/summary', '문서요약'],
    ['library', '/library', '문서보관함'],
    ['showgy', '/showgy', '팀 소개'],
  ];

  return (
    <header className="header" data-home={activeMenu === 'home'} onKeyDown={e => {
      if (e.key === 'Escape') setOpen(false);
    }} onBlur={e => {
      if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
    }}>
      <div className="header-inner">
        <Link className="brand" to="/" aria-label="SHOW-GY 홈" onClick={() => setOpen(false)}>
          show<span>.</span>gy<b aria-hidden="true">✳</b>
        </Link>
        <button className="menu-toggle" aria-controls="site-menu" aria-expanded={open}
          aria-label={open ? '메뉴 닫기' : '메뉴 열기'} onClick={() => setOpen(!open)}>{open ? <FiX size={21} /> : <FiMenu size={21} />}</button>
        <nav id="site-menu" aria-label="주 메뉴" className={open ? 'menu is-open' : 'menu'}>
          {items.map(([key, path, label]) => {
            const loginRequired = !nickname && (key === 'library' || key === 'summary');
            return (
              <Link key={key} to={loginRequired ? '/login' : path}
                state={loginRequired ? { from: path } : undefined}
                aria-current={key === activeMenu ? 'page' : undefined}
                onClick={() => setOpen(false)}>{label}</Link>
            );
          })}
        </nav>
        <div className="header-actions">
          <Link to={nickname ? '/mypage' : '/login'} onClick={() => setOpen(false)}>
            {nickname ? nickname + '님' : '로그인'}
          </Link>
          <button aria-label={dark ? '라이트 모드' : '다크 모드'} onClick={() => {
            const theme = dark ? 'light' : 'dark';
            document.documentElement.dataset.theme = theme;
            localStorage.setItem('showgy-theme', theme);
            setDark(!dark);
          }}>{dark ? <FiSun size={19} /> : <FiMoon size={19} />}</button>
        </div>
      </div>
    </header>
  );
}
