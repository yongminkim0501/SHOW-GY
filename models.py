from sqlalchemy import (
    Column, ForeignKey
)
from sqlalchemy.dialects.mysql import (
    INTEGER, TEXT, VARCHAR, DATE, DATETIME,TIMESTAMP
)
from sqlalchemy.orm import relationship
from datetime import datetime
from database.mariadb_session import Base

class User(Base):
    __tablename__ = "user"

    id = Column(INTEGER(unsigned=True), primary_key=True, autoincrement=True)
    user_id = Column(VARCHAR(20), nullable=False)
    user_pw = Column(VARCHAR(20), nullable=False)
    nickname = Column(VARCHAR(20), nullable=True)
    last_name = Column(VARCHAR(8), nullable=False)
    first_name = Column(VARCHAR(20), nullable=False)
    email = Column(VARCHAR(20), nullable=False)
    register_date = Column(TIMESTAMP, nullable=False, default=datetime.utcnow)

