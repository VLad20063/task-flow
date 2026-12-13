"""Запуск настольного приложения TaskFlow."""

import json
import sys
import logging
from pathlib import Path

from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from taskflow.logging_config import configure_logging


logger = logging.getLogger("taskflow")


def _save_launch_state(path: Path, state: dict) -> None:
    """Write the first-run consent state as UTF-8 JSON in the project folder."""
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _qt_message_handler(mode, context, message) -> None:
    if mode == QtMsgType.QtDebugMsg:
        logger.debug("Qt: %s", message)
    elif mode == QtMsgType.QtInfoMsg:
        logger.info("Qt: %s", message)
    elif mode == QtMsgType.QtWarningMsg:
        logger.warning("Qt: %s", message)
    else:
        logger.error("Qt: %s", message)


def main() -> int:
    configure_logging()
    qInstallMessageHandler(_qt_message_handler)
    logger.info("Запуск приложения TaskFlow")
    try:
        from taskflow.main_window import MainWindow
        from taskflow.dialogs import PrivacyConsentDialog
        from taskflow.styles import APP_STYLE

        app = QApplication(sys.argv)
        app.setApplicationName("TaskFlow")
        app.setOrganizationName("TaskFlow")
        app_root = Path(__file__).resolve().parent
        font_path = app_root / "assets" / "fonts" / "Nunito[wght].ttf"
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        font_families = QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []
        if font_families:
            app.setFont(QFont(font_families[0]))
        else:
            logger.warning("Не удалось загрузить шрифт интерфейса: %s", font_path)
        app.setWindowIcon(QIcon(str(app_root / "icons" / "main_icon.svg")))
        app.setStyleSheet(APP_STYLE)
        state_path = app_root / "settings" / "first_run.json"
        default_state = {"first_launch_completed": 0, "voice_recognition_consent_version": 0}
        try:
            state_path.parent.mkdir(parents=True, exist_ok=True)
            if state_path.exists():
                app_state = json.loads(state_path.read_text(encoding="utf-8"))
                if not isinstance(app_state, dict):
                    app_state = default_state.copy()
            else:
                app_state = default_state.copy()
                _save_launch_state(state_path, app_state)
        except (json.JSONDecodeError, UnicodeDecodeError):
            logger.warning("Файл состояния запуска повреждён; согласие будет запрошено повторно")
            app_state = default_state.copy()
        except OSError as error:
            logger.exception("Не удалось прочитать файл состояния первого запуска")
            QMessageBox.critical(
                None,
                "Не удалось прочитать настройки",
                f"Файл состояния запуска недоступен: {state_path}\n{error}",
            )
            return 1
        consent_version = 3
        window = MainWindow()
        consent_required = (
            app_state.get("first_launch_completed") != 1
            or app_state.get("voice_recognition_consent_version") != consent_version
        )
        if consent_required:
            # Показываем главное окно под затемняющим модальным окном согласия.
            window.show()
            consent = PrivacyConsentDialog(window)
            if consent.exec() != QDialog.DialogCode.Accepted:
                logger.info("Запуск отменён: пользователь не принял согласие на голосовой ввод")
                window.close()
                return 0
            app_state["first_launch_completed"] = 1
            app_state["voice_recognition_consent_version"] = consent_version
            try:
                _save_launch_state(state_path, app_state)
            except OSError:
                logger.error("Не удалось сохранить согласие на голосовой ввод в JSON-файл: %s", state_path)
                window.close()
                QMessageBox.critical(
                    None,
                    "Не удалось сохранить согласие",
                    "TaskFlow не будет запущен, поскольку файл согласия не удалось сохранить "
                    f"локально: {state_path}",
                )
                return 1
        if not consent_required:
            window.show()
        window.raise_()
        window.activateWindow()
        result = app.exec()
        logger.info("Приложение TaskFlow завершено, код=%s", result)
        return result
    except SystemExit:
        logger.info("Запуск TaskFlow отменён пользователем")
        raise
    except Exception:
        logger.exception("Критическая ошибка приложения TaskFlow")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
