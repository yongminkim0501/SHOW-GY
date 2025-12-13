from locust import HttpUser, task, between
import random
'''
Claude가 생성한 임시 테스트 코드

부하 테스트 -> 실제로 데이터가 들어감, 따라서 테스트 코드 분리 필요
Test 엔드포인트 분리 후, DB 의존성 부여에 가짜 mock 객체 주입

실제 DB 분리 필요

데이터 조회 -> 실제 엔드포인트 부하 테스트 해도 괜찮음
데이트 삭제, 삽입, 수정 -> 실제가 아닌 mock 객체 활요
jwt 토큰 의존성의 경우 -> 로그인을 먼저 실행하고 로그아웃을 가장 나중에 테스트 하는 방향으로 하여 실행 (시나리오 잡기)

locust -f tests/load_test.py --host=http://localhost:8000 -> 테스트 코드 실행 방법 (로컬 호스트 포트 맞추기 (8000))
'''
class FastAPIUser(HttpUser):
    wait_time = between(1, 3)  # 요청 간 1-3초 대기

    @task(5)  # 가중치 5 (자주 실행)
    def get_users(self):
        self.client.get("/api/v1/users")

    @task(3)
    def get_user_detail(self):
        user_id = random.randint(1, 100)
        self.client.get(f"/api/v1/users/{user_id}")

    @task(2)
    def create_user(self):
        self.client.post("/api/v1/users", json={
            "name": f"test_user_{random.randint(1, 1000)}",
            "email": f"test{random.randint(1, 1000)}@example.com"
        })

    @task(1)
    def slow_endpoint(self):
        # 느린 엔드포인트 테스트
        self.client.get("/api/v1/some-slow-endpoint")