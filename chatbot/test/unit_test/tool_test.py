import pytest
from unittest.mock import AsyncMock, patch
from chatbot.langchain_service.tools import save_data_in_redis
from chatbot.langchain_service.repos import save_redis_data, save_document_sentences
from core.security import create_unique_key
from evaluator.extractors.tone import extract_tone

class TestMainWorkflowTool:
    @pytest.fixture
    def test_document(self):
        return "테스트 문서"
    @pytest.fixture
    def mock_redis(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_save_data_in_redis(self, test_document, mock_redis):
        # 기본 동작 테스트
        with patch("chatbot.langchain_service.tools.tool.save_redis_data", new_callable=AsyncMock) as mock_save_redis, \
            patch("chatbot.langchain_service.tools.tool.save_document_sentences", new_callable=AsyncMock) as mock_save_sentences, \
            patch("chatbot.langchain_service.tools.tool.create_unique_key", return_value = "test_key"):

            result = await save_data_in_redis(test_document, mock_redis)

            assert result == "test_key"
            mock_save_redis.assert_called_once()

    @pytest.mark.asyncio
    async def test_first_start_call(self, test_document, mock_redis):
        pass


# --- 2주간 작업 내용: 문서 어조/공손도 추출 로직(Tone Extractor) 검증 테스트 ---
class TestToneExtractor:
    def test_extract_tone_formal(self):
        # 1. 비즈니스 환경에서 가장 많이 쓰이는 '격식체' 판별 테스트
        text = "안녕하세요. 오늘 회의 결과를 보고드립니다. 내일까지 완료해주십시오."
        result = extract_tone(text)
        assert result["dominant_style"] == "격식체"
        assert result["politeness"] == "high"

    def test_extract_tone_bullet(self):
        # 2. 보고서 형태의 '개조식(명사형 종결)' 판별 테스트
        text = "프로젝트 기획안 수정함. 내일 오전 중으로 배포 예정임."
        result = extract_tone(text)
        assert result["dominant_style"] == "개조식"
        assert result["politeness"] == "neutral"

    def test_extract_tone_plain(self):
        # 3. 일반적인 '평어체' 판별 테스트
        text = "나는 오늘 밥을 먹었다. 날씨가 참 좋다."
        result = extract_tone(text)
        assert result["dominant_style"] in ["평어체", "비격식체"]
