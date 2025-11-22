# clear_data.py

from sqlalchemy.orm import Session
from models import User  # User 모델 임포트 (경로 확인 필수)
from database.local_develop_session import get_db  # depends.py에 있는 get_db와 동일한 DB 연결 함수 사용


def clear_user_data():
    """DB에 연결하여 User 테이블의 모든 데이터를 삭제합니다."""
    try:
        # get_db()가 generator 함수이므로 next(db_generator)로 Session 객체 획득
        db_generator = get_db()
        db: Session = next(db_generator)

        print("--- 데이터 삭제 시작 ---")

        # 1. User 테이블의 모든 레코드 삭제
        # synchronize_session='fetch'는 효율적인 전체 삭제를 위해 사용됩니다.
        deleted_count = db.query(User).delete(synchronize_session='fetch')

        # 2. 변경 사항 최종 반영
        db.commit()

        print(f"✅ User 테이블에서 총 {deleted_count}개 레코드 삭제 완료.")

    except Exception as e:
        print(f"❌ 오류 발생: {e}")
        db.rollback()

    finally:
        # 3. 세션 닫기
        db.close()


if __name__ == "__main__":
    clear_user_data()