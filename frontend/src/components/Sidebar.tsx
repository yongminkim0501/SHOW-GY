import { FiClock, FiFolder, FiTrash2, FiSidebar } from "react-icons/fi";
import { Dispatch, SetStateAction } from "react";

type LibraryMenu = "recent" | "my-drive" | "trash";

interface SidebarProps {
  activeMenu: LibraryMenu;
  setActiveMenu: (menu: LibraryMenu) => void;
  open: boolean;
  setOpen: Dispatch<SetStateAction<boolean>>;
}

export default function Sidebar({
  activeMenu,
  setActiveMenu,
  open,
  setOpen,
}: SidebarProps) {
  return (
    <>
      <button
        className="sidebar-toggle"
        aria-label="보관함 메뉴" aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <FiSidebar />
      </button>

      <aside hidden={!open} className={`library-sidebar ${open ? "open" : "closed"}`}>
        <nav className="sidebar-nav">
          <button
            className={`nav-item ${activeMenu === "recent" ? "active" : ""}`}
            onClick={() => setActiveMenu("recent")}
          >
            <FiClock />최근 문서
          </button>

          <button
            className={`nav-item ${activeMenu === "my-drive" ? "active" : ""}`}
            onClick={() => setActiveMenu("my-drive")}
          >
            <FiFolder />전체 문서
          </button>

          <button
            className={`nav-item ${activeMenu === "trash" ? "active" : ""}`}
            onClick={() => setActiveMenu("trash")}
          >
            <FiTrash2 />휴지통
          </button>
        </nav>
      </aside>
    </>
  );
}