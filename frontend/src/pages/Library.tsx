import { FiPlus } from 'react-icons/fi';
import { useNavigate } from 'react-router-dom';
import Sidebar from '../components/Sidebar';
import '../styles/design.css';
import '../styles/library.css';
import { useEffect, useState } from 'react';
import Alldocument from '../library/Alldocument';
import Recent from '../library/Recent';
import Trash from '../library/Trash';
import Layout from '../components/Layout';

type LibraryMenu = 'recent' | 'my-drive' | 'trash';

export default function Library() {
  const navigate = useNavigate();
  const [activeMenu, setActiveMenu] = useState<LibraryMenu>('recent');
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 768);
  const [isMobile, setIsMobile] = useState(() => window.innerWidth <= 768);

  {/* 모바일 여부 체크 */}
  useEffect(() => {
    const onResize = () => {
      const mobile = window.innerWidth <= 768;
      setIsMobile(mobile);
      setSidebarOpen(!mobile);
    };
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  return (
    <Layout activeMenu="library">
      <div className="library-container">
        <div className={`library-layout ${sidebarOpen ? "sidebar-open" : "sidebar-closed"}`}>
          {isMobile ? (
            <nav className="library-tabs" aria-label="문서 분류">
              {(['recent','my-drive','trash'] as const).map((menu, i) =>
                <button key={menu} aria-pressed={activeMenu === menu} onClick={() => setActiveMenu(menu)}>
                  {['최근 문서','전체 문서','휴지통'][i]}
                </button>)}
            </nav>
          ) : (
            <Sidebar
              activeMenu={activeMenu}
              setActiveMenu={setActiveMenu}
              open={sidebarOpen}
              setOpen={setSidebarOpen}
            />
          )}
          <main className="library-main">
            <div className="library-heading">
              <h1>{activeMenu === 'recent' ? '최근 문서' : activeMenu === 'my-drive' ? '전체 문서' : '휴지통'}</h1>
              <button className="work-primary" onClick={() => navigate('/summary')}><FiPlus />새 문서</button>
            </div>
            {activeMenu === 'my-drive' ? (
              <Alldocument />
            ) : activeMenu === 'recent' ? (
              <Recent />
            ) : activeMenu === 'trash' ? (
              <Trash />
            ) : (
              <>
              </>
            )}
          </main>
        </div>
      </div>
    </Layout>
  );
}