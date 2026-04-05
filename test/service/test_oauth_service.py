import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from email.mime.multipart import MIMEMultipart

# 프로젝트 모듈 임포트
from service.oauth.mail_service import MailService
from service.oauth.mail_redis_repository import MailCRUD
from service.oauth.email_sender_service import MailSender
from core.exceptions import (
    InvalidEmailCheck,
    UserNotFoundByEmail,
    NotMatchUserIdAndEmail,
    RedisCodeIsDone,
    EmailSendError,
    EmailConnectionFail
)
from schemas import ResponseStatus

# =================================================================
# 1. Mail Service Layer Tests (비즈니스 로직)
# =================================================================
class TestMailService:
    @pytest.fixture
    def mock_deps(self):
        return {
            "mail_crud": MagicMock(),
            "email_sender": MagicMock(),
            "user_crud": MagicMock()
        }

    @pytest.fixture
    def mail_service(self, mock_deps):
        return MailService(
            mail_crud=mock_deps["mail_crud"],
            sender=mock_deps["email_sender"],
            user_crud=mock_deps["user_crud"]
        )

    # --- 이메일 인증 확인 (Match Email) ---
    async def test_match_email_success(self, mail_service, mock_deps):
        # Given
        email, code = "user@test.com", 1234
        mock_deps["mail_crud"].match_email = AsyncMock(return_value=True)  # 인증 성공
        mock_user = MagicMock()
        mock_user.user_id = "found_user_id"
        mock_deps["user_crud"].get_by_email = AsyncMock(return_value=mock_user)

        # When
        response = await mail_service.match_email(email, code)

        # Then
        assert response.data.user_id == "found_user_id"

    async def test_match_email_fail_invalid_code(self, mail_service, mock_deps):
        # Given
        mock_deps["mail_crud"].match_email = AsyncMock(return_value=False) # 인증 실패

        # When & Then
        with pytest.raises(InvalidEmailCheck):
            await mail_service.match_email("user@test.com", 9999)

    # --- 인증 메일 발송 요청 (Mail Generate) ---
    async def test_mail_generate_type_true_success(self, mail_service, mock_deps):
        """type=True (아이디 찾기 등 유저 존재 여부 확인) 성공 케이스"""
        # Given
        email = "exist@test.com"
        mock_deps["user_crud"].get_by_email = AsyncMock(return_value={"id": 1}) # 유저 존재함
        mock_deps["mail_crud"].send_verification_nm = AsyncMock(return_value=1234)
        mock_deps["email_sender"].send_email = AsyncMock(return_value=True)

        # When
        with patch("service.oauth.mail_service.settings") as mock_settings:
            mock_settings.MANAGER_EMAIL = "admin@test.com"
            response = await mail_service.mail_generate(type=True, email=email)

        # Then
        assert response.status == ResponseStatus.SUCCESS
        mock_deps["email_sender"].send_email.assert_called_once()

    async def test_mail_generate_user_not_found_still_succeeds(self, mail_service, mock_deps):
        """유저가 없어도 회원가입 단계로 간주하여 정상 처리됨"""
        # Given
        mock_deps["user_crud"].get_by_email = AsyncMock(return_value=None)  # 유저 없음
        mock_deps["mail_crud"].send_verification_nm = AsyncMock(return_value=1234)
        mock_deps["email_sender"].send_email = AsyncMock(return_value=True)

        # When
        with patch("service.oauth.mail_service.settings") as mock_settings:
            mock_settings.MANAGER_EMAIL = "admin@test.com"
            response = await mail_service.mail_generate(type=True, email="unknown@test.com")

        # Then: 에러 없이 성공 응답
        assert response.status == ResponseStatus.SUCCESS

    # --- 로그인 전/회원가입용 (Not Login) ---
    async def test_not_login_generation_email(self, mail_service, mock_deps):
        """회원가입 시 인증 메일 발송 (유저 체크 없음)"""
        # Given
        email = "new@test.com"
        mock_deps["mail_crud"].send_verification_nm = AsyncMock(return_value=5678)
        mock_deps["email_sender"].send_email = AsyncMock(return_value=True)

        # When
        with patch("service.oauth.mail_service.settings") as mock_settings:
            mock_settings.MANAGER_EMAIL = "admin@test.com"
            await mail_service.not_login_generation_email(email)

        # Then
        mock_deps["email_sender"].send_email.assert_called_once()


# =================================================================
# 2. Mail Repository Layer Tests (Redis)
# =================================================================
class TestMailRepository:
    @pytest.fixture
    def mock_redis(self):
        return MagicMock()

    @pytest.fixture
    def mail_repo(self, mock_redis):
        return MailCRUD(redis=mock_redis)

    async def test_match_email_correct(self, mail_repo, mock_redis):
        # Given
        email, code = "test@test.com", 1234
        # Redis에서 가져온 값 (bytes 또는 str)
        mock_redis.get_redis_data = AsyncMock(return_value=b"1234")
        mock_redis.delete_redis_data = AsyncMock()

        # When
        result = await mail_repo.match_email(email, code)

        # Then
        assert result is True
        mock_redis.delete_redis_data.assert_called_once() # 인증 성공 후 삭제 확인

    async def test_match_email_expired(self, mail_repo, mock_redis):
        # Given
        mock_redis.get_redis_data = AsyncMock(return_value=None) # 데이터 없음 (만료)

        # When & Then
        with pytest.raises(RedisCodeIsDone):
            await mail_repo.match_email("test@test.com", 1234)

    async def test_send_verification_nm(self, mail_repo, mock_redis):
        # Given
        email = "test@test.com"
        mock_redis.save_redis_data = AsyncMock()

        # When
        code = await mail_repo.send_verification_nm(email)

        # Then
        assert 1000 <= code <= 9999 # 4자리 난수 확인
        mock_redis.save_redis_data.assert_called_once()


# =================================================================
# 3. Mail Sender Layer Tests (SMTP)
# =================================================================
class TestMailSender:
    @patch("aiosmtplib.send", new_callable=AsyncMock)
    @patch("service.oauth.email_sender_service.settings")
    async def test_send_email_success(self, mock_settings, mock_aiosmtp_send):
        # Given
        sender = MailSender()
        mock_settings.SMTP_SERVER = "smtp.test.com"
        mock_settings.SMTP_PORT = 587
        mock_settings.MANAGER_EMAIL = "admin"
        mock_settings.MANAGER_PASSWORD = "password"

        msg = MagicMock(spec=MIMEMultipart)

        # When
        result = await sender.send_email(msg, "target@test.com")

        # Then
        assert result is True
        mock_aiosmtp_send.assert_called_once()

    @patch("aiosmtplib.send", new_callable=AsyncMock)
    @patch("service.oauth.email_sender_service.settings")
    async def test_send_email_connection_fail(self, mock_settings, mock_aiosmtp_send):
        # Given
        sender = MailSender()
        mock_settings.SMTP_SERVER = "smtp.test.com"
        mock_settings.SMTP_PORT = 587
        mock_settings.MANAGER_EMAIL = "admin"
        mock_settings.MANAGER_PASSWORD = "password"
        # aiosmtplib.send 호출 시 에러 발생 설정
        mock_aiosmtp_send.side_effect = Exception("Connection Refused")

        # When & Then
        with pytest.raises(EmailSendError):
            await sender.send_email(MagicMock(), "target@test.com")
