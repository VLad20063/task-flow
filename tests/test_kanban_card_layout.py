"""Small unit tests for Kanban card wrapping and vertical sizing."""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    # Qt's offscreen plugin otherwise looks for bundled fonts in PySide6/lib/fonts.
    os.environ.setdefault(
        "QT_QPA_FONTDIR",
        str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"),
    )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

from taskflow.main_window import KanbanCardDelegate
from taskflow.models import Task


class FakeIndex:
    def __init__(self, task: Task) -> None:
        self.task = task

    def data(self, role):
        if role == Qt.ItemDataRole.UserRole:
            return self.task
        return None


class KanbanCardLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.delegate = KanbanCardDelegate()
        cls.font = QFont("Arial", 10)

    def make_task(self, tags: list[str]) -> Task:
        return Task(
            title="Задача для проверки",
            project="Тестовый проект",
            due_date=None,
            priority="Средний",
            status="В работе",
            tags=tags,
            description="Проверить перенос текста и отступ перед кнопками карточки.",
        )

    def make_option(self) -> QStyleOptionViewItem:
        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, 340, 200)
        option.font = self.font
        return option

    def test_wrapping_keeps_every_tag(self) -> None:
        tags = ["Важно", "Встреча", "Документы", "Личное", "Планирование", "Разработка"]
        text = " · ".join(tags)
        lines = self.delegate._wrap_all_lines(text, QFontMetrics(self.font), 110)
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines).split(), text.split())

    def test_card_grows_when_more_tags_are_added(self) -> None:
        option = self.make_option()
        one_tag = self.delegate.sizeHint(option, FakeIndex(self.make_task(["Важно"]))).height()
        many_tags = self.delegate.sizeHint(
            option,
            FakeIndex(self.make_task(["Важно", "Встреча", "Документы", "Личное", "Планирование", "Разработка"])),
        ).height()
        self.assertGreater(many_tags, one_tag)

    def test_footer_stays_below_all_tag_lines(self) -> None:
        task = self.make_task([
            "Важно", "Встреча", "Документы", "Личное", "Планирование", "Проверка",
            "Работа", "Разработка", "Срочно", "Учёба",
        ])
        option = self.make_option()
        item_height = self.delegate.sizeHint(option, FakeIndex(task)).height()
        content_end = self.delegate.content_end_y(task, option.rect.width(), option.font)
        footer_gap = item_height - 32 - content_end
        self.assertGreaterEqual(footer_gap, 48)


if __name__ == "__main__":
    unittest.main(verbosity=2)
