# drop_and_create_tables.py
#from database.mariadb_session import engine
from database.local_develop_session import engine
from sqlalchemy import text

# 기존 테이블 삭제
with engine.connect() as conn:
    conn.execute(text("DROP TABLE IF EXISTS user"))
    conn.commit()
    print("✅ 테이블 삭제 완료")

# 새로 생성
#from database.mariadb_session import Base
from database.local_develop_session import Base
from models import User

Base.metadata.create_all(bind=engine)
print("✅ 테이블 재생성 완료")