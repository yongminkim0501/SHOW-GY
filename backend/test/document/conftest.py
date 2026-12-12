"""문서 디렉토리 테스트용 임시 디렉토리 및 패치."""
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def temp_document_root(tmp_path):
    """테스트용 document 루트 디렉토리. 실제 document 디렉토리를 건드리지 않음."""
    root = tmp_path / "document"
    root.mkdir()
    return root


@pytest.fixture
def document_path_with_temp(temp_document_root):
    """
    core.document_path의 BASE_DIR을 임시 디렉토리로 교체한 컨텍스트.
    이 fixture를 사용하는 테스트는 실제 document 폴더 대신 temp를 사용한다.
    """
    import core.document_path as document_path

    with patch.object(document_path, "BASE_DIR", temp_document_root):
        yield document_path
