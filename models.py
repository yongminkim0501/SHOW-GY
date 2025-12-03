from sqlalchemy import (
    Column, BOOLEAN, UniqueConstraint, and_

)
from sqlalchemy.dialects.mysql import (
    INTEGER, VARCHAR,TIMESTAMP
)

from datetime import datetime
#from database.mariadb_session import Base
from database.local_develop_session import Base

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
