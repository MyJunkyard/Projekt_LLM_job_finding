"""Unit tests for common/logsetup.py — handlers, idempotency, levels, log file."""

import logging
from pathlib import Path

import pytest

from job_finder.common import logsetup
from job_finder.common.logsetup import (
    LOG_FORMAT,
    PACKAGE_LOGGER_NAME,
    remove_handlers,
    setup_logging,
)
from job_finder.config.models import LoggingConfig


def _own_handlers() -> list[logging.Handler]:
    package = logging.getLogger(PACKAGE_LOGGER_NAME)
    return [h for h in package.handlers if getattr(h, "_job_finder_handler", False)]


class TestSetupLogging:
    """Pins where handlers go and what repeat calls do."""

    def test_attaches_console_and_file_handler(self, tmp_path: Path) -> None:
        """Positive: one stream and one file handler, sharing LOG_FORMAT."""
        setup_logging(LoggingConfig(), log_file=tmp_path / "app.log")
        handlers = _own_handlers()
        assert sorted(type(h).__name__ for h in handlers) == [
            "FileHandler",
            "StreamHandler",
        ]
        assert all(h.formatter is not None for h in handlers)
        assert all(h.formatter._fmt == LOG_FORMAT for h in handlers)  # type: ignore[union-attr]

    def test_repeat_call_adjusts_level_without_duplicates(self) -> None:
        """Positive: a second call changes the level and adds no handlers."""
        setup_logging(LoggingConfig(level="INFO"))
        setup_logging(LoggingConfig(level="DEBUG"))
        assert len(_own_handlers()) == 2
        assert logging.getLogger(PACKAGE_LOGGER_NAME).level == logging.DEBUG

    def test_none_config_means_info(self) -> None:
        """Negative: a missing logging section falls back to INFO."""
        setup_logging(None)
        assert logging.getLogger(PACKAGE_LOGGER_NAME).level == logging.INFO

    def test_root_logger_untouched(self) -> None:
        """Negative: the root logger gets no handlers."""
        root_before = list(logging.getLogger().handlers)
        setup_logging(LoggingConfig())
        assert logging.getLogger().handlers == root_before

    def test_writes_to_default_file_read_at_call_time(self, tmp_path: Path) -> None:
        """Positive: records reach DEFAULT_LOG_FILE, creating its directory."""
        setup_logging(LoggingConfig())
        logging.getLogger("job_finder.some.module").info("hello %s", "file")
        remove_handlers()
        log_text = logsetup.DEFAULT_LOG_FILE.read_text(encoding="utf-8")
        assert logsetup.DEFAULT_LOG_FILE.is_relative_to(tmp_path)
        assert "| INFO     | job_finder.some.module | hello file" in log_text

    def test_records_still_reach_caplog(self, caplog: pytest.LogCaptureFixture) -> None:
        """Positive: propagate is left alone, so caplog sees module records."""
        setup_logging(LoggingConfig())
        with caplog.at_level(logging.INFO, logger="job_finder.some.module"):
            logging.getLogger("job_finder.some.module").info("seen")
        assert "seen" in caplog.text


class TestRemoveHandlers:
    """Pins that cleanup removes only the handlers setup_logging added."""

    def test_removes_own_handlers_only(self) -> None:
        """Positive: own handlers go, a foreign handler stays."""
        package = logging.getLogger(PACKAGE_LOGGER_NAME)
        foreign = logging.NullHandler()
        package.addHandler(foreign)
        try:
            setup_logging(LoggingConfig())
            remove_handlers()
            assert _own_handlers() == []
            assert foreign in package.handlers
        finally:
            package.removeHandler(foreign)

    def test_no_handlers_is_a_no_op(self) -> None:
        """Negative: cleanup without setup does nothing and doesn't fail."""
        remove_handlers()
        assert _own_handlers() == []
