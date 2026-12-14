import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getRecentDocuments, moveToTrash } from '../apis/documentApi';
import garbage from '../assets/icons/Garbage.png';
import { FiFileText, FiChevronLeft, FiChevronRight } from 'react-icons/fi';

interface RecentFile {
	id: number;
	name: string;
	date: string;
	team: string;
}

interface RecentProjectRow {
	id: number;
	projectName: string;
	updatedAt: string;
	teamName: string;
	leader: string;
}

export default function Recent() {
	const navigate = useNavigate();
	const gallRef = useRef<HTMLDivElement | null>(null);
	const [recentFiles, setRecentFiles] = useState<RecentFile[]>([]);
	const [recentProjects, setRecentProjects] = useState<RecentProjectRow[]>([]);
	const [isLoading, setIsLoading] = useState(true);

	useEffect(() => {
		const fetchRecent = async () => {
			try {
				const res = await getRecentDocuments();
				const docs = Array.isArray(res.data) ? res.data : [];
				setRecentFiles(docs.map((doc: any) => ({
					id: doc.id,
					name: doc.title,
					date: doc.access_at ? new Date(doc.access_at).toLocaleDateString('ko-KR') : '',
					team: doc.team_name || doc.team_id,
				})));
				setRecentProjects(docs.map((doc: any) => ({
					id: doc.id,
					projectName: doc.title,
					updatedAt: doc.access_at ? new Date(doc.access_at).toLocaleDateString('ko-KR') : '',
					// team_name(표시명) 우선, 없으면 team_id(코드)로 폴백
					teamName: doc.team_name || doc.team_id,
					leader: doc.team_leader,
				})));
			} catch (e) {
				console.error('최근 문서 조회 실패:', e);
			} finally {
				setIsLoading(false);
			}
		};
		fetchRecent();
	}, []);

	const top10 = recentFiles.slice(0, 10);

  const scrollCards = (direction: number) => {
    const rail = gallRef.current;
    if (rail) rail.scrollBy({ left: direction * rail.clientWidth });
  };

	const handleDocumentClick = (docId: number) => {
		navigate(`/summary/center/${docId}`);
	};

	const handleMoveToTrash = async (fileId: number, fileName: string, e: React.MouseEvent) => {
		// 행 클릭 navigation이 발화하지 않도록 stopPropagation
		e.stopPropagation();
		if (!window.confirm(`"${fileName}" 문서를 휴지통으로 이동하시겠어요?`)) return;
		try {
			await moveToTrash({ document_id: String(fileId) });
			setRecentProjects(prev => prev.filter(f => f.id !== fileId));
			setRecentFiles(prev => prev.filter(f => f.id !== fileId));
		} catch (err) {
			console.error('휴지통 이동 실패:', err);
			window.alert('휴지통 이동에 실패했습니다. 잠시 후 다시 시도해주세요.');
		}
	};

	if (isLoading) {
		return <div className="carousel-root"><p className="carousel-title">로딩 중...</p></div>;
	}

	if (recentFiles.length === 0) {
		return (
			<div className="carousel-root">
				<p className="carousel-title">최근 작업한 문서가 없습니다</p>
			</div>
		);
	}

	return (
		<div className="carousel-root">
      <div className="recent-rail" ref={gallRef}>
        {top10.map(file => (
          <button className="recent-card" key={file.id} onClick={() => handleDocumentClick(file.id)}>
            <FiFileText aria-hidden />
            <strong>{file.name}</strong>
            <span>{file.team} · {file.date}</span>
          </button>
        ))}
      </div>
      <div className="recent-heading">
        <h2>문서 목록</h2>
        {top10.length > 1 && <div className={top10.length <= 2 ? "rail-controls narrow" : top10.length <= 4 ? "rail-controls medium" : "rail-controls"}>
          <button aria-label="이전 문서" onClick={() => scrollCards(-1)}><FiChevronLeft /></button>
          <button aria-label="다음 문서" onClick={() => scrollCards(1)}><FiChevronRight /></button>
        </div>}
      </div>
			<div className="recent-table">
				<div className="recent-table-header">
					<div className="recent-table-col">프로젝트명</div>
					<div className="recent-table-col">수정 날짜</div>
					<div className="recent-table-col">팀명</div>
					<div className="recent-table-col">팀장</div>
					<div className="recent-table-col" style={{ textAlign: 'center' }}>삭제</div>
				</div>
				<div className="recent-table-body">
					{recentProjects.map((row) => (
						<div
							key={row.id}
							className="recent-table-row"
							onClick={() => handleDocumentClick(row.id)}
							style={{ cursor: 'pointer' }}
						>
							<div className="recent-table-cell recent-table-project">{row.projectName}</div>
							<div className="recent-table-cell">{row.updatedAt}</div>
							<div className="recent-table-cell">{row.teamName}</div>
							<div className="recent-table-cell">{row.leader}</div>
							<div className="recent-table-cell" style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', overflow: 'visible' }}>
								<button
									type="button"
									onClick={(e) => handleMoveToTrash(row.id, row.projectName, e)}
									aria-label={`${row.projectName} 휴지통으로 이동`}
									title="휴지통으로 이동"
									style={{
										background: 'transparent',
										border: 'none',
										padding: 4,
										cursor: 'pointer',
										display: 'flex',
										alignItems: 'center',
										justifyContent: 'center',
										borderRadius: 4,
										opacity: 0.7,
									}}
									onMouseEnter={(e) => { (e.currentTarget as HTMLButtonElement).style.opacity = '1'; (e.currentTarget as HTMLButtonElement).style.background = 'rgba(255,255,255,0.08)'; }}
									onMouseLeave={(e) => { (e.currentTarget as HTMLButtonElement).style.opacity = '0.7'; (e.currentTarget as HTMLButtonElement).style.background = 'transparent'; }}
								>
									<img src={garbage} alt="" style={{ width: 18, height: 18 }} />
								</button>
							</div>
						</div>
					))}
				</div>
			</div>
		</div>
	);
}
