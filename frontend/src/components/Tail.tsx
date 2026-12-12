import { Link } from 'react-router-dom';
import { FiArrowUpRight } from 'react-icons/fi';

export default function Tail() {
  return (
    <footer className="tail">
      <div className="tail-content">
        <span>© 2026 SHOW-GY</span>
        <Link to="/showgy">프로젝트와 팀 소개 <FiArrowUpRight /></Link>
      </div>
    </footer>
  );
}
