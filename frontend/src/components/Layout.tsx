import Header from "./Header";
import Tail from "./Tail";

interface LayoutProps {
  beforeNavigate?: () => Promise<boolean>;
  activeMenu?: "home" | "summary" | "library" | "login" | "mypage";
  children: React.ReactNode;
}

function Layout({
  beforeNavigate,
  activeMenu = "home",
  children,
}: LayoutProps) {
  return (
    <div className={activeMenu === "home" ? "layout" : "layout workspace"}>
      <Header beforeNavigate={beforeNavigate} activeMenu={activeMenu} />
      {children}
      <Tail />
    </div>
  );
}

export default Layout;
