"""Console and rotating-file logging for TaskFlow."""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging() -> Path | None:
    """Enable readable console logs and keep recent detailed logs on disk."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    if getattr(root, "_taskflow_configured", False):
        return getattr(root, "_taskflow_log_path", None)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    root.addHandler(console)

    local_app_data = Path(os.getenv("LOCALAPPDATA", Path.home() / ".local" / "share"))
    log_path = local_app_data / "TaskFlow" / "logs" / "taskflow.log"
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(log_path, maxBytes=5 * 1024 * 1024,
                                           backupCount=5, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError:
        logging.getLogger(__name__).exception("Не удалось открыть файл журнала %s", log_path)
        log_path = None

    root._taskflow_configured = True  # type: ignore[attr-defined]
    root._taskflow_log_path = log_path  # type: ignore[attr-defined]
    logging.captureWarnings(True)
    logging.getLogger(__name__).info("Логирование запущено; файл журнала: %s", log_path or "недоступен")
    return log_path
