// The animated elements are owned by React. The walkthrough controller only
// changes presentation attributes while scrolling or switching examples.
export default function FeatureScenes() {
  return (
    <>
      <div className="scene-run">
        <div className="chapter scene" id="format">
          <div className="explain">
            <em>01　양식 기반 작성</em>
            <h2>
              여러 자료를 모아
              <br />
              우리 팀 양식으로
            </h2>
            <p>
              내용을 담은 자료와 보고서 양식을 따로 지정하세요. 회의록, 결과 보고서, 아이디어 제안서, 프로젝트
              기획서 양식도 준비돼 있어요.
            </p>
            <div className="choices" role="group" aria-label="양식 기반 작성 예시">
              <button aria-pressed="true">파일 선택</button>
              <button aria-pressed="false">초안 완성</button>
            </div>
          </div>
          <div className="art demo walk">
            <svg className="joins" viewBox="0 0 100 20" preserveAspectRatio="none" aria-hidden="true">
              <defs>
                <g id="paths">
                  <path pathLength="1" d="M19 0v5Q19 10 24 10H44Q50 10 50 16V20" />
                  <path pathLength="1" d="M50 0V20" />
                  <path pathLength="1" d="M81 0v5Q81 10 76 10H56Q50 10 50 16V20" />
                </g>
              </defs>
              <use href="#paths" />
              <use href="#paths" />
            </svg>
            <div className="inputs">
              <div className="source-file">
                <svg
                  viewBox="0 0 24 28"
                  aria-hidden="true"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinejoin="round"
                >
                  <path d="M4 2h10l7 7v17H4z" fill="var(--preview-bg)" />
                  <path d="M14 2v7h7M8 14h9M8 19h6" />
                </svg>
                회의 메모.txt<span>내용</span>
              </div>
              <div className="source-file">
                <svg
                  viewBox="0 0 24 28"
                  aria-hidden="true"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinejoin="round"
                >
                  <path d="M4 2h10l7 7v17H4z" fill="var(--preview-bg)" />
                  <path d="M14 2v7h7M8 14h9M8 19h6" />
                </svg>
                사용성 조사.pdf<span>내용</span>
              </div>
              <div className="source-file">
                <svg
                  viewBox="0 0 24 28"
                  aria-hidden="true"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinejoin="round"
                >
                  <path d="M4 2h10l7 7v17H4z" fill="var(--preview-bg)" />
                  <path d="M14 2v7h7M8 14h9M8 19h6" />
                </svg>
                주간 보고서.pdf<span>양식</span>
              </div>
            </div>
            <div className="paper draft">
              <small>주간 보고서　/　초안</small>
              <h3>회원가입 개선 프로젝트</h3>
              <div className="skeleton" aria-hidden="true">
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
              </div>
              <div className="fact">
                <b>결정 사항</b>가입 절차 간소화
              </div>
              <div className="fact">
                <b>개선 목표</b>5단계 → 3단계
              </div>
              <div className="fact">
                <b>다음 일정</b>3월 15일 테스트
              </div>
            </div>
            <span className="status">
              <svg
                className="tick"
                viewBox="0 0 20 20"
                aria-hidden="true"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="m3 10 5 5 9-10" />
              </svg>
              초안 완성
            </span>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene flip" id="read">
          <div className="explain">
            <em>02　문서 편집과 PDF</em>
            <h2>
              표와 수식도
              <br />
              한곳에서 편집해요
            </h2>
            <p>
              직접 글을 쓰거나 요약한 초안을 열어 표와 수식을 편집하세요. 글꼴과 페이지 여백을 맞춘 뒤 PDF로
              저장할 수 있어요.
            </p>
            <div className="choices" role="group" aria-label="문서 편집과 PDF 예시">
              <button aria-pressed="true">편집하기</button>
              <button aria-pressed="false">PDF 저장 예시</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="paper export">
              <div className="view editor">
                <small>문서 편집기　/　직접 작성</small>
                <h3>가입 단계별 분석</h3>
                <div className="tools">
                  제목 <b>B</b> <span className="tag">표 삽입</span> 𝑓(x)　여백
                </div>
                <div className="table">
                  <span>항목</span>
                  <span>기존</span>
                  <span>변경</span>
                  <span>가입 단계</span>
                  <span>5단계</span>
                  <span>3단계</span>
                </div>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
                <svg className="cursor" viewBox="0 0 24 26" aria-hidden="true">
                  <path d="M2 2v20l6-5 4 8 5-3-4-7h9z" fill="#222" stroke="white" strokeWidth="1.5" />
                </svg>
              </div>
              <div className="view print">
                <b>PDF</b>
                <small>서비스 기획팀　 /　03.12</small>
                <h3>가입 단계별 분석</h3>
                <div className="metric">
                  기존<i></i>5단계
                </div>
                <div className="metric">
                  변경<i></i>3단계
                </div>
                <div className="table">
                  <span>항목</span>
                  <span>기존</span>
                  <span>변경</span>
                  <span>가입 단계</span>
                  <span>5단계</span>
                  <span>3단계</span>
                </div>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
              </div>
              <div className="scanner" aria-hidden="true"></div>
            </div>
            <span className="status">↓　가입 단계별 분석.pdf</span>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene" id="team">
          <div className="explain">
            <em>03　팀 스타일</em>
            <h2>
              승인된 문서에서
              <br />
              팀의 기준을 찾아요
            </h2>
            <p>
              팀장이 승인한 문서에 쌓인 문체와 서식 정보를 활용해요. 프로젝트에 참여한 팀원은 챗봇에 팀장
              스타일로 수정을 요청할 수 있어요.
            </p>
            <div className="choices" role="group" aria-label="팀 스타일 예시">
              <button aria-pressed="true">승인 문서</button>
              <button aria-pressed="false">스타일 적용</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="approval">
              <small>
                <svg
                  className="tick"
                  viewBox="0 0 20 20"
                  aria-hidden="true"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="m3 10 5 5 9-10" />
                </svg>
                팀장 승인　/　2월 프로젝트 보고서
              </small>
              <span className="tag">합니다체</span>
              <span className="tag">날짜 명시</span>
              <span className="tag">담당자 명시</span>
            </div>
            <div className="paper writing">
              <small>3월 프로젝트 보고서</small>
              <h3>시안 공유 일정</h3>
              <div className="original">
                <span>
                  다음 주<i></i>
                </span>{' '}
                시안 공유{' '}
                <span>
                  예정<i></i>
                </span>
              </div>
              <div className="revision">
                <b>3월 12일에 </b>
                <b>기획팀이 </b>시안<b>을 </b>공유<b>합니다.</b>
              </div>
            </div>
            <span className="status">
              <svg
                className="tick"
                viewBox="0 0 20 20"
                aria-hidden="true"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="m3 10 5 5 9-10" />
              </svg>
              팀 스타일 적용
            </span>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene flip" id="bot">
          <div className="explain">
            <em>04　SHOW-BOT</em>
            <h2>
              말로 고치고
              <br />
              다시 되돌려요
            </h2>
            <p>
              문서에 질문하고 외부 검색으로 참고자료를 찾아보세요. 제안을 본문에 적용한 뒤 변경점을 물어보거나
              직전 수정을 되돌릴 수 있어요.
            </p>
            <div className="choices" role="group" aria-label="SHOW-BOT 예시">
              <button aria-pressed="true">수정 요청</button>
              <button aria-pressed="false">변경 내용</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="conversation">
              <div className="request">
                <span>일정을 날짜순으로 정리해 줘.</span>
              </div>
              <div className="answer-line">
                <b>SHOW-BOT</b>
                <i aria-hidden="true">•••</i>
                <span>일정 세 건을 정리했어요.</span>
              </div>
            </div>
            <div className="agenda" aria-label="주요 일정">
              <div className="agenda-row">
                <time>3월 18일</time>결과 보고
              </div>
              <div className="agenda-row">
                <time>3월 12일</time>시안 공유
              </div>
              <div className="agenda-row">
                <time>3월 15일</time>사용성 테스트
              </div>
            </div>
            <button className="status undo" type="button">
              ↶　직전 수정 되돌리기
            </button>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene" id="rules">
          <div className="explain">
            <em>05　팀 작성 규칙</em>
            <h2>
              지나치기 쉬운
              <br />
              표현까지 짚어줘요
            </h2>
            <p>
              팀장이 금칙어와 피해야 할 문맥을 정해 두면 AI가 문서를 점검해요. 표시된 문장을 읽고 유지할지
              수정할지 결정하세요.
            </p>
            <div className="choices" role="group" aria-label="팀 작성 규칙 예시">
              <button aria-pressed="true">표현 확인</button>
              <button aria-pressed="false">수정 예시</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="paper proof">
              <small>팀 작성 규칙　/　허위·과장 표현</small>
              <h3>가입 절차 개선 효과</h3>
              <div className="excerpt">
                가입 문제를{' '}
                <span className="flag">
                  완벽하게
                  <svg aria-hidden="true" viewBox="0 0 100 42" preserveAspectRatio="none">
                    <path pathLength="1" d="M68 6C32 -1 3 7 3 22S40 40 66 37C109 33 107 8 69 5L49 4" />
                  </svg>
                </span>{' '}
                해결하고
                <br />
                <span className="flag">
                  모든 사용자
                  <svg aria-hidden="true" viewBox="0 0 100 42" preserveAspectRatio="none">
                    <path pathLength="1" d="M68 6C32 -1 3 7 3 22S40 40 66 37C109 33 107 8 69 5L49 4" />
                  </svg>
                </span>
                가 만족하게 됩니다.
              </div>
              <div className="note">
                <div>
                  <b>확인이 필요한 표현 2개</b>만족도를 뒷받침할 근거가 있나요?
                </div>
                <div>
                  <b>수정 제안</b>가입 절차를 <strong>5단계에서 3단계로</strong> 줄였습니다.
                </div>
              </div>
            </div>
            <span className="status summary">✓　측정 가능한 내용으로 수정</span>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene flip" id="check">
          <div className="explain">
            <em>06　문서 평가</em>
            <h2>
              제출 전에
              <br />
              승인본과 비교해요
            </h2>
            <p>
              팀에서 승인한 문서를 비교 기준으로 선택하세요. 평가 결과를 확인하고 제출 전에 부족한 부분을
              다듬을 수 있어요.
            </p>
            <div className="choices" role="group" aria-label="문서 평가 예시">
              <button aria-pressed="true">비교 기준</button>
              <button aria-pressed="false">평가 예시</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="compare">
              <div className="paper">
                <small>작성 중</small>
                <b>3월 프로젝트 보고서</b>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
              </div>
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M3 8h17l-4-4M21 16H4l4 4" />
              </svg>
              <div className="paper">
                <small>최근 승인본</small>
                <b>2월 프로젝트 보고서</b>
                <div className="sheet-line"></div>
                <div className="sheet-line"></div>
              </div>
            </div>
            <div className="paper findings">
              <h3>제출 전 확인 사항</h3>
              <div className="criterion">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="10" stroke="var(--preview-line)" />
                  <path pathLength="1" d="m7 12 3.5 3.5L17 9" />
                </svg>
                <strong>문서 구성</strong>
                <span>주요 항목 일치</span>
              </div>
              <div className="criterion">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="10" stroke="var(--preview-line)" />
                  <path pathLength="1" d="m7 12 3.5 3.5L17 9" />
                </svg>
                <strong>문장 끝맺음</strong>
                <span>합니다체 사용</span>
              </div>
              <div className="criterion">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <circle cx="12" cy="12" r="10" stroke="var(--preview-line)" />
                  <path pathLength="1" d="M12 7v6m0 3v.2" />
                </svg>
                <strong>일정 표기</strong>
                <span>담당자 확인 필요</span>
              </div>
            </div>
            <span className="status summary">3개 항목 중 1개 보완 필요</span>
          </div>
        </div>
      </div>
      <div className="scene-run">
        <div className="chapter scene" id="archive">
          <div className="explain">
            <em>07　승인과 보관</em>
            <h2>
              검토 요청부터
              <br />
              최종 승인까지
            </h2>
            <p>
              팀장에게 제출하고 반려 사유를 확인해 다시 제출하세요. 보관함에서 최근 문서와 승인 상태를 찾고
              휴지통에서 문서를 복구할 수 있어요.
            </p>
            <div className="choices" role="group" aria-label="승인과 보관 예시">
              <button aria-pressed="true">반려 사유</button>
              <button aria-pressed="false">문서 보관함</button>
            </div>
          </div>
          <div className="art demo walk">
            <div className="paper review">
              <small>팀장 검토　/　반려 사유</small>
              <h3>3월 프로젝트 보고서</h3>
              <div className="revision">사용성 테스트를 담당할 팀을 적어 주세요.</div>
              <div className="owner">
                담당 팀<b>서비스 기획팀</b>
              </div>
              <div className="seal">
                <b>승인</b>
              </div>
            </div>
            <div className="filing">
              <div className="folder">
                <h3>
                  <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                    <path d="M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v1H2zM2 11h20v7a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z" />
                  </svg>
                  문서 보관함
                </h3>
                <div className="record">
                  3월 프로젝트 보고서<span>승인 완료</span>
                </div>
                <div className="record">
                  4월 프로젝트 보고서<span>검토 대기</span>
                </div>
                <div className="record">
                  5월 프로젝트 보고서<span>작성 중</span>
                </div>
              </div>
            </div>
            <span className="status">✓　승인 문서 보관 완료</span>
          </div>
        </div>
      </div>
    </>
  );
}
