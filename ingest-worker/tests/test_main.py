import logging

import pytest

from atlas_ingest.config import Settings
from atlas_ingest.main import main


def test_main_logs_startup(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        main(Settings(service_name="ingest-test"))

    assert "ingest-test started" in caplog.text
