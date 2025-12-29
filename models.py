from sqlalchemy import (
    Column, BOOLEAN, UniqueConstraint, and_,
    ForeignKey, JSON

)
from sqlalchemy.dialects.mysql import (
    INTEGER, VARCHAR,TIMESTAMP
)

from datetime import datetime
#from database.mariadb_session import Base
from database.local_develop_session import Base

from sqlalchemy.orm import relationship

class User(Base):
    __tablename__ = "user"
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    user_id = Column(VARCHAR(20), nullable=False)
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
    team_id = Column(VARCHAR(20), primary_key = True, nullable=False, index=True)
    user_id = Column(VARCHAR(20), primary_key = True, nullable=False, index=True)
    leader = Column(BOOLEAN, nullable= False, comment = "팀장 여부 저장")

'''
PDF 정보가 이미 json 파일로 저장되었다는 가정하에
기본 식별 정보와 팀/유저 관계, 그리고 문서 전문, 요약, 여백, 폰트 등의 구조적 정보를
포함한 테이블 정의

'''
class Document(Base):
    __tablename__ = "document"

    # 기본 식별 및 파일 정보
    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    title = Column(VARCHAR(255), nullable=False)
    file_path = Column(VARCHAR(500), nullable=False)
    extension = Column(VARCHAR(10), nullable=False)
    status = Column(VARCHAR(20), default="pending")  #
    
    # 팀 및 유저 관계 (작성자/승인자)
    team_id = Column(VARCHAR(20), ForeignKey("team.team_id"), nullable=False)
    creator_id = Column(VARCHAR(20), ForeignKey("user.user_id"), nullable=False)
    approver_id = Column(VARCHAR(20), ForeignKey("user.user_id"), nullable=True)

    # 모든 추출 데이터 통합 관리 (JSON)
    # 여기에 전문(text), 요약(summary), 여백(margins) 등 모든 정보가 포함됨
    extracted_data = Column(JSON, nullable=True) 

    register_date = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

    # 관계 설정
    team = relationship("Team")
    creator = relationship("User", foreign_keys=[creator_id])
    approver = relationship("User", foreign_keys=[approver_id])