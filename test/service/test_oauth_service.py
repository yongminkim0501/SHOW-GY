import pytest
from unittest.mock import MagicMock, patch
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
    def test_match_email_success(self, mail_service, mock_deps):
        # Given
        email, code = "user@test.com", 1234
        mock_deps["mail_crud"].match_email.return_value = True  # 인증 성공
        mock_deps["user_crud"].get_by_email.return_value.user_id = "found_user_id"

        # When
        response = mail_service.match_email(email, code)

        # Then
        assert response.data.user_id == "found_user_id"

    def test_match_email_fail_invalid_code(self, mail_service, mock_deps):
        # Given
        mock_deps["mail_crud"].match_email.return_value = False # 인증 실패

        # When & Then
        with pytest.raises(InvalidEmailCheck):
            mail_service.match_email("user@test.com", 9999)

    # --- 인증 메일 발송 요청 (Mail Generate) ---
    def test_mail_generate_type_true_success(self, mail_service, mock_deps):
        """type=True (아이디 찾기 등 유저 존재 여부 확인) 성공 케이스"""
        # Given
        email = "exist@test.com"
        mock_deps["user_crud"].get_by_email.return_value = {"id": 1} # 유저 존재함
        mock_deps["mail_crud"].send_verification_nm.return_value = 1234
        mock_deps["email_sender"].send_email.return_value = True

        # When
        with patch("service.oauth.mail_service.settings") as mock_settings:
            mock_settings.MANAGER_EMAIL = "admin@test.com"
            response = mail_service.mail_generate(type=True, email=email)

        # Then
        assert response.status == ResponseStatus.SUCCESS
        mock_deps["email_sender"].send_email.assert_called_once()

    def test_mail_generate_user_not_found(self, mail_service, mock_deps):
        """유저가 없으면 에러 발생"""
        # Given
        mock_deps["user_crud"].get_by_email.return_value = None # 유저 없음

        # When & Then
        with pytest.raises(UserNotFoundByEmail):
            mail_service.mail_generate(type=True, email="unknown@test.com")

    # --- 로그인 전/회원가입용 (Not Login) ---
    def test_not_login_generation_email(self, mail_service, mock_deps):
        """회원가입 시 인증 메일 발송 (유저 체크 없음)"""
        # Given
        email = "new@test.com"
        mock_deps["mail_crud"].send_verification_nm.return_value = 5678
        mock_deps["email_sender"].send_email.return_value = True

        # When
        with patch("service.oauth.mail_service.settings") as mock_settings:
            mock_settings.MANAGER_EMAIL = "admin@test.com"
            mail_service.not_login_generation_email(email)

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

    def test_match_email_correct(self, mail_repo, mock_redis):
        # Given
        email, code = "test@test.com", 1234
        # Redis에서 가져온 값 (bytes 또는 str)
        mock_redis.get_redis_data.return_value = b"1234"

        # When
        result = mail_repo.match_email(email, code)

        # Then
        assert result is True
        mock_redis.delete_redis_data.assert_called_once() # 인증 성공 후 삭제 확인

    def test_match_email_expired(self, mail_repo, mock_redis):
        # Given
        mock_redis.get_redis_data.return_value = None # 데이터 없음 (만료)

        # When & Then
        with pytest.raises(RedisCodeIsDone):
            mail_repo.match_email("test@test.com", 1234)

    def test_send_verification_nm(self, mail_repo, mock_redis):
        # Given
        email = "test@test.com"
        
        # When
        code = mail_repo.send_verification_nm(email)

        # Then
        assert 1000 <= code <= 9999 # 4자리 난수 확인
        mock_redis.save_redis_data.assert_called_once()


# =================================================================
# 3. Mail Sender Layer Tests (SMTP)
# =================================================================
class TestMailSender:
    @patch("smtplib.SMTP") # smtplib 전체를 Mocking
    @patch("service.oauth.email_sender_service.settings")
    def test_send_email_success(self, mock_settings, mock_smtp,):
        # Given
        sender = MailSender()
        mock_settings.SMTP_SERVER = "smtp.test.com"
        mock_settings.SMTP_PORT = 587
        mock_settings.MANAGER_EMAIL = "admin"
        
        # SMTP 연결 객체 Mock
        mock_server_instance = mock_smtp.return_value
        
        msg = MagicMock(spec=MIMEMultipart)
        msg.as_string.return_value = "raw_email_string"

        # When
        result = sender.send_email(msg, "target@test.com")

        # Then
        assert result is True
        mock_server_instance.starttls.assert_called_once()
        mock_server_instance.login.assert_called_once()
        mock_server_instance.sendmail.assert_called_once()
        mock_server_instance.quit.assert_called_once()

    @patch("smtplib.SMTP")
    @patch("service.oauth.email_sender_service.settings")
    def test_send_email_connection_fail(self, mock_settings, mock_smtp):
        # Given
        sender = MailSender()
        # SMTP 연결 시 에러 발생 설정
        mock_smtp.side_effect = Exception("Connection Refused")

        # When & Then
        with pytest.raises(EmailSendError): # 혹은 EmailConnectionFail
            sender.send_email(MagicMock(), "target@test.com")