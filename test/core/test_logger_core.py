import logging
import json
from core.logger import JSONFormatter

def test_json_formatter():
    # Given
    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Test Log Message",
        args=(),
        exc_info=None
    )
    record.request_id = "req-123" # RequestIdFilter가 넣어준다고 가정

    # When
    formatted_message = formatter.format(record)
    
    # Then
    log_dict = json.loads(formatted_message) # JSON 파싱이 되어야 함
    assert log_dict["level"] == "INFO"
    assert log_dict["message"] == "Test Log Message"
    assert log_dict["request_id"] == "req-123"
    assert "time" in log_dict