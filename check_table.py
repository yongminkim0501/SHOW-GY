from database.mariadb_session import engine
from sqlalchemy import text

with engine.connect() as conn:
    result = conn.execute(text("SHOW TABLES"))
    tables = result.fetchall()

    if tables:
        print("📋 테이블 목록:")
        for table in tables:
            print(f"  - {table[0]}")
    else:
        print("❌ 테이블이 없습니다.")