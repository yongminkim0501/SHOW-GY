from database.mariadb_session import engine
from sqlalchemy import text

try:
    with engine.connect() as connection:
        print("✅ RDS 연결 성공!")
        result = connection.execute(text("SELECT VERSION()"))
        print(f"✅ MariaDB 버전: {result.fetchone()[0]}")
except Exception as e:
    print(f"❌ 연결 실패: {e}")