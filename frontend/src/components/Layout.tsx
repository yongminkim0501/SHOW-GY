import Header from "./Header";
import Tail from "./Tail";

interface LayoutProps {
  beforeNavigate?: () => Promise<boolean>;
  activeMenu?: "home" | "summary" | "library" | "login" | "mypage" | "showgy";
  children: React.ReactNode;
}

function Layout({
  beforeNavigate,
  activeMenu = "home",
  children,
}: LayoutProps) {
  return (
    <div className={activeMenu === "home" || activeMenu === "showgy" ? "layout" : "layout workspace"}>
      <Header beforeNavigate={beforeNavigate} activeMenu={activeMenu} />
      {children}
      <Tail />
    </div>
  );
}

export default Layout;