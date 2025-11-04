from database.mariadb_session import Base, engine
from models import User  # 모델 import
# 이 파일은 따로 실행시키지 않으셔도 괜찮습니다.
Base.metadata.create_all(bind=engine)