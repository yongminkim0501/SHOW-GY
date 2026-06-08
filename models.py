# show-gy-backend/models.py
from sqlalchemy.sql import func
from sqlalchemy import Column, BOOLEAN, JSON, TIMESTAMP, DateTime
from sqlalchemy.dialects.mysql import INTEGER, VARCHAR
from datetime import datetime
import os
if os.getenv("ENV", "local") == "production":
    from database.mariadb_session import Base
else:
    from database.local_develop_session import Base

class User(Base):
    __tablename__ = "user"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    user_id = Column(VARCHAR(20), nullable=False, unique=True) # 중복 방지를 위한 unique 추가 권장
    hashed_pw = Column(VARCHAR(72), nullable=False)
    nickname = Column(VARCHAR(20), nullable=True)
    last_name = Column(VARCHAR(8), nullable=False)
    first_name = Column(VARCHAR(20), nullable=False)
    email = Column(VARCHAR(50), nullable=False, unique=True)
    register_date = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

class Team(Base):
    __tablename__ = "team"
    team_id = Column(VARCHAR(20), nullable=False, primary_key=True)
    team_name = Column(VARCHAR(20), nullable=False)
    register_date = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

class UserTeam(Base):
    __tablename__ = "userteam"
    team_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    user_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    leader = Column(BOOLEAN, nullable=False)

class TeamJoinRequest(Base):
    """팀 가입 신청 큐. UserTeam 과 별개 테이블로 두어 기존 데이터에 영향 없음.
    - status: 'pending' | 'approved' | 'rejected'
    - PK=(team_id, user_id) → 같은 사용자의 같은 팀 중복 신청은 UPSERT로 최신 1건만 유지
    - 승인 시 UserTeam 으로 옮겨지고 status='approved' 로 갱신 (이력 보관 목적)
    """
    __tablename__ = "team_join_request"
    team_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    user_id = Column(VARCHAR(20), primary_key=True, nullable=False, index=True)
    status = Column(VARCHAR(10), nullable=False, default="pending")
    requested_at = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)
    resolved_at = Column(TIMESTAMP, nullable=True)

class Document(Base):
    __tablename__ = "document"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    title = Column(VARCHAR(255), nullable=False)
    file_path = Column(VARCHAR(500), nullable=False)
    extension = Column(VARCHAR(10), nullable=False)
    # status: pending | editing | completed | submitted | approved | rejected | failed | ocr_process | vector_failed | profile_failed
    status = Column(VARCHAR(20), default="pending")
    # 팀장이 반려(reject)할 때 입력한 사유 — 작성자(팀원)가 보관함에서 확인. 재제출/승인 시 None 으로 초기화.
    reject_reason = Column(VARCHAR(500), nullable=True)
    extracted_data = Column(JSON, nullable=True)
    is_delete = Column(BOOLEAN, nullable=False, default=False)
    # 승인 누적 모델 B: 같은 source의 활성 승인본은 1개. 새 승인 발생 시 이전 활성본은 is_archived=True 로 숨김.
    # 라이브러리/approved-list는 기본적으로 is_archived=False 만 노출.
    is_archived = Column(BOOLEAN, nullable=False, default=False)
    source_document_id = Column(INTEGER(unsigned=True), nullable=True)  # 원본 문서 ID (복사본일 경우)
    register_date = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

# 관계 정의 테이블 
class DocumentRelation(Base):
    __tablename__ = "document_relation"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    document_id = Column(INTEGER, nullable=False, index=True)
    team_id = Column(VARCHAR(20), nullable=False, index=True)
    creator_id = Column(VARCHAR(20), nullable=False, index=True)
    approver_id = Column(VARCHAR(20), nullable=True, index=True)

# 승인자 선호도 누적 테이블
class ApproverPreference(Base):
    __tablename__ = "approver_preference"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    approver_id = Column(VARCHAR(20), nullable=False, unique=True, index=True)
    accumulated_data = Column(JSON, nullable=True) 
    total_approved_count = Column(INTEGER, default=0)
    last_updated = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

class PDFDocumentMetaData(Base):
    __tablename__ = "document_metadata"
    document_id = Column(INTEGER(unsigned=True), primary_key=True) # document 등록 시, 해당 테이블도 같이 저장한다고 가정
    meta_data = Column(JSON, nullable=True) # 이 부분에 PDF Plumber를 통하여 추출한 데이터를 통으로 저장
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class BanWord(Base):
    __tablename__ = "ban_word"
    approver_id = Column(VARCHAR(20), primary_key= True,nullable=True, index=True)  # 구별을 위해
    ban_word_list = Column(JSON, nullable=False, default=list)

class BanContext(Base):
    __tablename__ = "ban_context"
    approver_id = Column(VARCHAR(20), primary_key = True, nullable=True, index=True) #
    ban_context = Column(JSON, nullable=False)

class ChatbotSession(Base):
    __tablename__ = "chatbot_session"
    id = Column(VARCHAR(255), primary_key=True, nullable=False)  # thread_id (u:...|d:...|s:...)
    user_id = Column(VARCHAR(20), nullable=False)
    document_id = Column(VARCHAR(50), nullable=True)
    title = Column(VARCHAR(50), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class ChatMessage(Base):
    __tablename__ = "chatbot_message"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    session_id = Column(VARCHAR(255), nullable=False, index=True)  # ChatbotSession.id. SQLite 호환으로 PK에서 제거
    role = Column(BOOLEAN, nullable=False)  # True => user, False => chatbot
    raw_content = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class AllTrashDocument(Base):
    __tablename__ = "trash_document"
    user_id = Column(VARCHAR(20), primary_key=True, nullable=False)
    document_id = Column(INTEGER(unsigned=True), primary_key=True, nullable=False)

class RecentDocument(Base):
    __tablename__ = "recent_document"
    user_id = Column(VARCHAR(20), primary_key=True, nullable=False)
    document_id = Column(INTEGER(unsigned=True), primary_key=True, nullable=False)
    accessed_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now() # 접근 시간은 계속해서 업데이트
    )

class DocumentProfile(Base):
    """문서 스타일 프로파일 — evaluator의 build_profile() 결과를 저장"""
    __tablename__ = "document_profile"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    document_id = Column(INTEGER(unsigned=True), nullable=False, unique=True, index=True)
    profile_data = Column(JSON, nullable=False)      # build_profile() 전체 결과
    version = Column(VARCHAR(20), nullable=True)      # 프로파일 스키마 버전 (e.g. "v1.0.0")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ProfileImage(Base):
    __tablename__ = "profile_image"
    user_id = Column(VARCHAR(20), primary_key=True,nullable=False)
    profile_file_path = Column(VARCHAR(500), nullable=True)