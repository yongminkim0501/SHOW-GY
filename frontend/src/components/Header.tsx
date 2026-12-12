import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import '../styles/design.css';
import logo from '../assets/image/logo.png';

interface HeaderProps {
  activeMenu?: 'home' | 'summary' | 'library' | 'login' | 'mypage' | 'showgy';
}

export default function Header({ activeMenu = 'home' }: HeaderProps) {
  const [nickname, setNickname] = useState('');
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
    nickname ? ['mypage', '/mypage', nickname + '님'] : ['login', '/login', '로그인'],
  ];

  return (
    <header className="header" onKeyDown={e => {
      if (e.key === 'Escape') setOpen(false);
    }} onBlur={e => {
      if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
    }}>
      <div className="header-inner">
        <Link className="brand" to="/" aria-label="SHOW-GY 홈" onClick={() => setOpen(false)}>
          <img src={logo} alt="" className="brand-logo" />
          <span className="brand-text">SHOW-GY</span>
        </Link>
        <button className="menu-toggle" aria-controls="site-menu" aria-expanded={open}
          aria-label={open ? '메뉴 닫기' : '메뉴 열기'} onClick={() => setOpen(!open)}>☰</button>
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
      </div>
    </header>
  );
}
