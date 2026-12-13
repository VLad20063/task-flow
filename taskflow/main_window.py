"""Главное окно TaskFlow: список задач и Kanban-доска."""

from collections import Counter
from datetime import date, datetime
from array import array
import csv
from html import escape
import logging
import math
from pathlib import Path
from threading import Event
from time import monotonic

from PySide6.QtCore import QByteArray, QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QThread, QTimer, Signal, QVariantAnimation
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QIcon, QPageSize, QPainter,
                           QPainterPath, QPen, QPixmap, QPalette, QTextDocument)
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHeaderView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QMenu,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyleOptionViewItem,
    QStyledItemDelegate,
    QStackedWidget,
    QStatusBar,
    QToolButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .dialogs import (AboutDialog, DatabaseSetupDialog, WorkspaceDialog, glyph_icon, ConfirmDeleteDialog,
                      ProjectDialog, TagsDialog, TaskDetailsDialog, TaskDialog, ValidationDialog, VoiceDialog)
from .models import PRIORITIES, STATUSES, Task
from . import db

logger = logging.getLogger("taskflow.ui")
TASK_DESCRIPTION_ROLE = Qt.ItemDataRole.UserRole + 1


class ClickableLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class SmoothScrollArea(QScrollArea):
    """Scroll area that eases project-list movement after mouse-wheel input."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scroll_animation = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self._scroll_animation.setDuration(280)
        self._scroll_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if not delta:
            super().wheelEvent(event)
            return

        scrollbar = self.verticalScrollBar()
        current = scrollbar.value()
        step = max(1, scrollbar.singleStep()) * 3
        target = max(scrollbar.minimum(), min(scrollbar.maximum(), current - round(delta / 120 * step)))
        if target == current:
            event.accept()
            return

        self._scroll_animation.stop()
        self._scroll_animation.setStartValue(current)
        self._scroll_animation.setEndValue(target)
        self._scroll_animation.start()
        event.accept()


class ResponsiveTaskTable(QTableWidget):
    """Keep every task column visible as the window changes size."""

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit_columns()

    def fit_columns(self) -> None:
        if self.columnCount() != 6:
            return
        available = self.viewport().width()
        if available <= 0:
            return

        minimums = (150, 68, 78, 122, 100, 180)
        extra_weights = (0.36, 0.05, 0.06, 0.12, 0.11, 0.30)
        remaining = max(0, available - sum(minimums))
        widths = [base + int(remaining * weight) for base, weight in zip(minimums, extra_weights)]
        widths[-1] += available - sum(widths)
        for column, width in enumerate(widths):
            self.setColumnWidth(column, width)


class TaskTableHeader(QHeaderView):
    """Header with a select-all checkbox drawn to the right of the title column."""

    toggle_all_requested = Signal(bool)
    CHECKBOX_SIZE = 16

    def __init__(self, orientation: Qt.Orientation, parent=None) -> None:
        super().__init__(orientation, parent)
        self._check_state = Qt.CheckState.Unchecked
        self._checkbox_pressed = False

    def set_check_state(self, state: Qt.CheckState) -> None:
        if state != self._check_state:
            self._check_state = state
            self.updateSection(0)

    def _checkbox_rect(self, section_rect: QRect) -> QRect:
        size = self.CHECKBOX_SIZE
        left = section_rect.right() - 12 - size
        top = section_rect.center().y() - size // 2
        if section_rect.height() >= size:
            top = max(section_rect.top(), min(top, section_rect.bottom() - size + 1))
        else:
            top = section_rect.top()
        return QRect(left, top, size, size)

    def _section_zero_rect(self) -> QRect:
        return QRect(self.sectionViewportPosition(0), 0, self.sectionSize(0), self.height())

    def _checkbox_hit(self, point: QPoint) -> bool:
        if self.count() == 0 or self.logicalIndexAt(point) != 0:
            return False
        return self._checkbox_rect(self._section_zero_rect()).contains(point)

    def paintSection(self, painter: QPainter, rect: QRect, logical_index: int) -> None:
        super().paintSection(painter, rect, logical_index)
        if logical_index != 0:
            return

        box = self._checkbox_rect(rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        filled = self._check_state != Qt.CheckState.Unchecked
        color = QColor("#5fae7a" if filled else "#ad9691")
        pen = QPen(color, 2)
        painter.setPen(pen)
        painter.setBrush(QColor("#5fae7a") if filled else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box.adjusted(0, 0, -1, -1), 4, 4)

        if self._check_state == Qt.CheckState.Checked:
            mark_pen = QPen(QColor("#ffffff"), 1.8)
            mark_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            mark_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(mark_pen)
            start = QPoint(box.left() + 4, box.top() + 8)
            middle = QPoint(box.left() + 7, box.top() + 11)
            end = QPoint(box.left() + 12, box.top() + 5)
            painter.drawLine(start, middle)
            painter.drawLine(middle, end)
        elif self._check_state == Qt.CheckState.PartiallyChecked:
            mark_pen = QPen(QColor("#ffffff"), 2)
            mark_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(mark_pen)
            y = box.center().y()
            painter.drawLine(box.left() + 4, y, box.right() - 5, y)
        painter.restore()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._checkbox_hit(event.position().toPoint()):
            self._checkbox_pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._checkbox_pressed:
            pressed = self._checkbox_pressed
            self._checkbox_pressed = False
            if pressed and self._checkbox_hit(event.position().toPoint()):
                checked = self._check_state != Qt.CheckState.Checked
                self.toggle_all_requested.emit(checked)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class TaskTitleDelegate(QStyledItemDelegate):
    """Paint task title and its smaller description below in the first column."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        option = QStyleOptionViewItem(option)
        self.initStyleOption(option, index)
        title = option.text
        description = index.data(TASK_DESCRIPTION_ROLE) or ""
        option.text = ""
        widget = option.widget
        style = widget.style() if widget else self.parent().style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, option, painter, widget)
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, option, widget)
        text_rect.adjust(0, 1, -4, -1)

        painter.save()
        painter.setClipRect(text_rect)
        title_color = option.palette.color(
            QPalette.ColorRole.HighlightedText
            if option.state & QStyle.StateFlag.State_Selected
            else QPalette.ColorRole.Text
        )
        if description:
            title_font = QFont(option.font)
            description_font = QFont(option.font)
            description_font.setPointSize(max(10, option.font.pointSize() - 2))
            title_metrics = QFontMetrics(title_font)
            description_metrics = QFontMetrics(description_font)
            title_height = title_metrics.height()
            description_height = description_metrics.height()
            content_height = title_height + description_height + 2
            top = text_rect.top() + max(0, (text_rect.height() - content_height) // 2)

            painter.setFont(title_font)
            painter.setPen(title_color)
            title_line = title_metrics.elidedText(title, Qt.TextElideMode.ElideRight, text_rect.width())
            painter.drawText(QRect(text_rect.left(), top, text_rect.width(), title_height),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title_line)

            painter.setFont(description_font)
            painter.setPen(QColor("#d0bcba" if option.state & QStyle.StateFlag.State_Selected else "#ad9691"))
            description_line = description_metrics.elidedText(
                description.replace("\n", " "), Qt.TextElideMode.ElideRight, text_rect.width()
            )
            painter.drawText(QRect(text_rect.left(), top + title_height + 2, text_rect.width(), description_height),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, description_line)
        else:
            painter.setFont(option.font)
            painter.setPen(title_color)
            title_line = QFontMetrics(option.font).elidedText(title, Qt.TextElideMode.ElideRight, text_rect.width())
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title_line)
        painter.restore()


class TaskPriorityDelegate(QStyledItemDelegate):
    """Draw priority badges without creating a widget for every table row."""

    COLORS = {
        "Высокий": ("#ed4f5a", "#4a1a20"),
        "Средний": ("#e9a35a", "#3d2a12"),
        "Низкий": ("#6fbf8a", "#173322"),
    }

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        value = opt.text
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget else self.parent().style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        area = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget).adjusted(5, 4, -5, -4)
        foreground, background = self.COLORS.get(value, ("#ad9691", "#2c1517"))
        metrics = QFontMetrics(opt.font)
        width = min(area.width(), metrics.horizontalAdvance(value) + 26)
        badge = QRect(area.left(), area.center().y() - 12, width, 24)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(badge, 4, 4)
        painter.setPen(QColor(foreground))
        painter.drawText(badge.adjusted(8, 0, -5, 0), Qt.AlignmentFlag.AlignVCenter, f"▍ {value}")
        painter.restore()


class TaskTagsDelegate(QStyledItemDelegate):
    """Paint tag chips directly in the table instead of creating many labels."""

    COLORS = {"Учёба": "#e0703a", "Важно": "#ed4f5a", "Работа": "#a07cc5", "Личное": "#5fae7a"}

    def __init__(self, table: QTableWidget, parent=None) -> None:
        super().__init__(parent or table)
        self.table = table

    @staticmethod
    def _positions(tags: list[str], metrics: QFontMetrics, width: int) -> list[tuple[str, int, int, int]]:
        left, x, y = 5, 5, 4
        row_height, gap_x, gap_y = 24, 5, 3
        available = max(50, width - 10)
        positions = []
        for tag in tags:
            chip_width = min(available, metrics.horizontalAdvance(tag) + 28)
            if x > left and x + chip_width > available + left:
                x = left
                y += row_height + gap_y
            positions.append((tag, x, y, chip_width))
            x += chip_width + gap_x
        return positions

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        tags = index.data(Qt.ItemDataRole.UserRole) or []
        if not tags:
            return QSize(option.rect.width(), 30)
        width = option.rect.width() or self.table.columnWidth(index.column())
        positions = self._positions(tags, QFontMetrics(option.font), width)
        rows = 1 + max((y for _, _, y, _ in positions), default=4) // 27
        return QSize(width, rows * 27 + 8)

    def height_for(self, tags: list[str], width: int) -> int:
        if not tags:
            return 30
        positions = self._positions(tags, QFontMetrics(self.table.font()), width)
        return max(y for _, _, y, _ in positions) + 28

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget else self.table.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        area = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, widget).adjusted(4, 2, -3, -2)
        tags = index.data(Qt.ItemDataRole.UserRole) or []
        positions = self._positions(tags, QFontMetrics(opt.font), area.width())
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for tag, x, y, width in positions:
            chip = QRect(area.left() + x - 5, area.top() + y - 4, width, 24)
            painter.setPen(QColor("#4a272a"))
            painter.setBrush(QColor("#2c1517"))
            painter.drawRoundedRect(chip, 4, 4)
            painter.setPen(QColor(self.COLORS.get(tag, "#ad9691")))
            painter.drawText(chip.adjusted(7, 0, -5, 0), Qt.AlignmentFlag.AlignVCenter, "●")
            painter.setPen(QColor("#eadeda"))
            text_rect = chip.adjusted(19, 0, -5, 0)
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter,
                             QFontMetrics(opt.font).elidedText(tag, Qt.TextElideMode.ElideRight, text_rect.width()))
        painter.restore()


class KanbanCardDelegate(QStyledItemDelegate):
    """Paint Kanban cards as lightweight list items, avoiding per-card widgets."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:
        width = option.rect.width()
        if width <= 0 and option.widget is not None:
            width = option.widget.viewport().width()
        width = max(1, width)
        task = index.data(Qt.ItemDataRole.UserRole)
        if task is None:
            return QSize(width, 152)
        content_end = self.content_end_y(task, width, option.font)
        # Keep enough space below the final tag row for both footer actions,
        # even when the font metrics differ slightly between platforms.
        height = content_end + 48 + 32
        return QSize(width, max(152, height))

    @classmethod
    def content_end_y(cls, task: Task, item_width: int, font: QFont) -> int:
        """Return the first y-coordinate below the final painted content line."""
        main_metrics = QFontMetrics(font)
        details_y = 16 + main_metrics.height()
        description = task.description.strip()
        if description:
            description_font = QFont(font)
            description_font.setPointSize(max(9, description_font.pointSize() - 2))
            description_metrics = QFontMetrics(description_font)
            # This matches the two-line description area used in paint().
            details_y += description_metrics.height() * 2 + 5

        details_end = details_y + main_metrics.height()
        priority_end = details_end + 3 + main_metrics.height()
        if not task.tags:
            return priority_end
        inner_width = max(80, item_width - 32)
        tag_lines = cls._wrap_all_lines(" · ".join(task.tags), main_metrics, inner_width)
        return priority_end + 1 + len(tag_lines) * main_metrics.height()

    @staticmethod
    def _wrap_lines(text: str, metrics: QFontMetrics, width: int, limit: int = 2) -> list[str]:
        words = text.replace("\n", " ").split()
        lines: list[str] = []
        current = ""
        for index, word in enumerate(words):
            candidate = f"{current} {word}".strip()
            if current and metrics.horizontalAdvance(candidate) > width:
                lines.append(current)
                current = word
                if len(lines) == limit - 1 and index + 1 < len(words):
                    tail = " ".join([current, *words[index + 1:]])
                    lines.append(metrics.elidedText(tail, Qt.TextElideMode.ElideRight, width))
                    return lines
            else:
                current = candidate
        if current:
            lines.append(metrics.elidedText(current, Qt.TextElideMode.ElideRight, width))
        return lines[:limit]

    @staticmethod
    def _wrap_all_lines(text: str, metrics: QFontMetrics, width: int) -> list[str]:
        words = text.replace("\n", " ").split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if current and metrics.horizontalAdvance(candidate) > width:
                lines.append(current)
                current = word
            else:
                current = candidate
        if current:
            lines.append(current)
        return lines

    @staticmethod
    def open_button_rect(item_rect: QRect) -> QRect:
        card_rect = item_rect.adjusted(5, 4, -5, -4)
        inner = card_rect.adjusted(11, 9, -11, -8)
        return QRect(inner.left(), card_rect.bottom() - 27, 148, 20)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:
        task = index.data(Qt.ItemDataRole.UserRole)
        if task is None:
            return
        rect = option.rect.adjusted(5, 4, -5, -4)
        risk = task.deadline_risk
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        fills = {"overdue": "#35191c", "soon": "#302119"}
        borders = {"overdue": "#87353b", "soon": "#77502b"}
        fill = fills.get(risk, "#2c1517")
        border = "#f2e9e6" if selected else "#8f3445" if hovered else borders.get(risk, "#4a272a")

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(border))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(rect, 8, 8)

        inner = rect.adjusted(11, 9, -11, -8)
        title_font = QFont(option.font)
        title_font.setWeight(QFont.Weight.DemiBold)
        title_metrics = QFontMetrics(title_font)
        painter.setFont(title_font)
        painter.setPen(QColor("#eadeda" if not task.is_done else "#ad9691"))
        painter.setPen(QColor("#eadeda" if not task.is_done else "#ad9691"))
        title_rect = QRect(inner.left(), inner.top(), inner.width(), title_metrics.height())
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignVCenter,
                         title_metrics.elidedText(task.title, Qt.TextElideMode.ElideRight, title_rect.width()))

        description = task.description.strip()
        line_y = title_rect.bottom() + 4
        if description:
            description_font = QFont(option.font)
            description_font.setPointSize(max(9, description_font.pointSize() - 2))
            description_metrics = QFontMetrics(description_font)
            painter.setFont(description_font)
            painter.setPen(QColor("#ad9691"))
            description_lines = self._wrap_lines(description, description_metrics, inner.width())
            description_rect = QRect(inner.left(), line_y, inner.width(), description_metrics.height() * 2 + 1)
            for line_index, line in enumerate(description_lines):
                line_rect = QRect(inner.left(), line_y + line_index * description_metrics.height(),
                                  inner.width(), description_metrics.height())
                painter.drawText(line_rect, Qt.AlignmentFlag.AlignVCenter, line)
            line_y = description_rect.bottom() + 5

        due = task.due_date.strftime("%d.%m.%Y") if task.due_date else "Без срока"
        details = f"{task.project}  ·  {due}"
        details_font = QFont(option.font)
        details_metrics = QFontMetrics(details_font)
        painter.setFont(details_font)
        painter.setPen(QColor("#ed4f5a" if risk == "overdue" else "#e9a35a" if risk == "soon" else "#ad9691"))
        details_rect = QRect(inner.left(), line_y, inner.width(), details_metrics.height())
        painter.drawText(details_rect, Qt.AlignmentFlag.AlignVCenter,
                         details_metrics.elidedText(details, Qt.TextElideMode.ElideRight, inner.width()))

        priority_rect = QRect(inner.left(), details_rect.bottom() + 4, inner.width(), details_metrics.height())
        painter.setPen(QColor("#e9a35a"))
        priority_text = f"▮ {task.priority}"
        painter.drawText(priority_rect, Qt.AlignmentFlag.AlignVCenter,
                         details_metrics.elidedText(priority_text, Qt.TextElideMode.ElideRight, inner.width()))
        if task.tags:
            tags_font = QFont(details_font)
            tags_metrics = QFontMetrics(tags_font)
            tag_lines = self._wrap_all_lines(" · ".join(task.tags), tags_metrics, inner.width())
            painter.setPen(QColor("#d0bcba"))
            painter.setFont(tags_font)
            tags_y = priority_rect.bottom() + 2
            for line_index, line in enumerate(tag_lines):
                tags_rect = QRect(inner.left(), tags_y + line_index * tags_metrics.height(),
                                  inner.width(), tags_metrics.height())
                painter.drawText(tags_rect, Qt.AlignmentFlag.AlignVCenter, line)

        status_text = f"{task.status}  ▾"
        status_width = min(inner.width(), details_metrics.horizontalAdvance(status_text) + 18)
        status_rect = QRect(inner.right() - status_width, rect.bottom() - 27, status_width, 20)
        open_button_rect = self.open_button_rect(option.rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#4a272a"))
        painter.drawRoundedRect(open_button_rect, 5, 5)
        painter.drawRoundedRect(status_rect, 5, 5)
        action_font = QFont(option.font)
        action_font.setPointSize(max(9, action_font.pointSize() - 1))
        painter.setFont(action_font)
        painter.setPen(QColor("#d0bcba"))
        action_rect = open_button_rect.adjusted(7, 0, -5, 0)
        action_text = "↗  Посмотреть задачу"
        action_text = QFontMetrics(action_font).elidedText(
            action_text, Qt.TextElideMode.ElideRight, action_rect.width()
        )
        painter.drawText(action_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         action_text)
        painter.setPen(QColor("#d0bcba"))
        painter.setFont(details_font)
        painter.drawText(status_rect, Qt.AlignmentFlag.AlignCenter, status_text)
        painter.restore()


class KanbanTaskList(QListWidget):
    status_change_requested = Signal(str, QPoint)
    open_task_requested = Signal(str)

    def mousePressEvent(self, event) -> None:
        point = event.position().toPoint()
        item = self.itemAt(point)
        if item is not None and event.button() == Qt.MouseButton.LeftButton:
            rect = self.visualItemRect(item)
            open_button = KanbanCardDelegate.open_button_rect(rect)
            if open_button.contains(point):
                self.setCurrentItem(item)
                self.open_task_requested.emit(item.data(Qt.ItemDataRole.UserRole + 1))
                event.accept()
                return
            status_button = QRect(rect.right() - 140, rect.bottom() - 37, 132, 29)
            if status_button.contains(point):
                self.setCurrentItem(item)
                self.status_change_requested.emit(
                    item.data(Qt.ItemDataRole.UserRole + 1), self.viewport().mapToGlobal(point)
                )
                event.accept()
                return
        super().mousePressEvent(event)


class SpeechWorker(QThread):
    recognized = Signal(str, str)
    activity_changed = Signal(int, bool)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._stop_event = Event()
        self._cancelled = False

    @property
    def cancelled(self) -> bool:
        return self._cancelled

    def stop_recording(self) -> None:
        self._stop_event.set()

    def cancel_recording(self) -> None:
        self._cancelled = True
        self._stop_event.set()

    def run(self) -> None:
        try:
            import speech_recognition as sr
            recognizer = sr.Recognizer()
            source = sr.Microphone()
            chunks = []
            with source as microphone:
                recognizer.adjust_for_ambient_noise(microphone, duration=0.4)
                started_at = monotonic()
                while not self._stop_event.is_set() and monotonic() - started_at < 60:
                    raw = microphone.stream.read(microphone.CHUNK)
                    if not raw:
                        continue
                    chunks.append(raw)
                    if microphone.SAMPLE_WIDTH == 2:
                        samples = array("h")
                        samples.frombytes(raw)
                        if samples:
                            rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
                        else:
                            rms = 0
                    else:
                        rms = 0

                    threshold = max(150, recognizer.energy_threshold)
                    speaking = rms >= max(250, threshold * 1.15)
                    if speaking:
                        level = min(100, max(25, int(25 + (rms - threshold) / max(threshold * 5, 1000) * 75)))
                    else:
                        level = min(9, int(rms / threshold * 5))
                    self.activity_changed.emit(level, speaking)

            self.activity_changed.emit(0, False)
            if self._cancelled:
                self.recognized.emit("", "__cancelled__")
                return
            if not chunks:
                self.recognized.emit("", "Речь не распознана. Попробуйте ещё раз или введите текст с клавиатуры.")
                return
            audio = sr.AudioData(b"".join(chunks), source.SAMPLE_RATE, source.SAMPLE_WIDTH)
            self.recognized.emit(recognizer.recognize_google(audio, language="ru-RU"), "")
        except Exception as error:
            try:
                import speech_recognition as sr
                if isinstance(error, (sr.WaitTimeoutError, sr.UnknownValueError)):
                    message = "Речь не распознана. Попробуйте ещё раз или введите текст с клавиатуры."
                elif isinstance(error, sr.RequestError):
                    message = "Сервис распознавания недоступен. Проверьте подключение к Интернету."
                elif isinstance(error, OSError):
                    message = "Микрофон недоступен. Проверьте подключение и разрешение на его использование."
                else:
                    message = f"Голосовой ввод недоступен: {error}"
            except ImportError:
                message = "Для голосового ввода не установлена библиотека SpeechRecognition."
            self.recognized.emit("", message)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("TaskFlow — Управление проектами и задачами")
        self.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "icons" / "main_icon.svg")))
        self.resize(1600, 900)
        self.setMinimumSize(1100, 720)
        while True:
            try:
                db.init_db()
                logger.info("Соединение с базой и схема приложения готовы")
                break
            except Exception as error:
                logger.exception("Не удалось подготовить подключение к базе данных")
                settings = db.load_settings()
                dialog = DatabaseSetupDialog(settings, str(error), self)
                if dialog.exec() != QDialog.DialogCode.Accepted:
                    QMessageBox.critical(None, "PostgreSQL недоступен", "TaskFlow не может запуститься без подключения к PostgreSQL.")
                    raise SystemExit(1)
                try:
                    settings.host = dialog.host.text().strip()
                    settings.port = int(dialog.port.text().strip())
                    settings.dbname = dialog.dbname.text().strip()
                    settings.user = dialog.user.text().strip()
                    settings.password = dialog.password.text()
                    db.save_settings(settings)
                    logger.info("Параметры подключения к PostgreSQL сохранены (сервер=%s, порт=%s, база=%s, пользователь=%s)",
                                settings.host, settings.port, settings.dbname, settings.user)
                except ValueError:
                    QMessageBox.warning(self, "Неверный порт", "Порт PostgreSQL должен быть числом.")
        self.tasks = db.list_tasks()
        self.projects = db.list_projects()
        self.tags = db.list_tags()
        self.selected_task_id: str | None = None
        self._updating_table = False
        self._project_buttons: dict[str, QPushButton] = {}
        self._project_counts: dict[str, QLabel] = {}
        self._project_nav_signature: tuple[tuple[str, ...], int] | None = None
        self._project_sort_mode = 0
        self._task_sort_column: int | None = None
        self._task_sort_mode = 0
        self._voice_worker: SpeechWorker | None = None
        self._kanban_lists: dict[str, QListWidget] = {}
        self._kanban_items: dict[str, QListWidgetItem] = {}
        self._search_refresh_timer = QTimer(self)
        self._search_refresh_timer.setSingleShot(True)
        self._search_refresh_timer.setInterval(140)
        self._search_refresh_timer.timeout.connect(self.refresh_content)

        self._create_menus()
        self._create_layout()
        self.refresh(reload=False)
        logger.info("Главное окно TaskFlow подготовлено")

    def _create_menus(self) -> None:
        menu_file = self.menuBar().addMenu("Файл")
        menu_file.addAction("Импорт CSV…", self.import_tasks_csv)
        menu_file.addSeparator()
        menu_file.addAction("Выход", self.close)

        menu_projects = self.menuBar().addMenu("Проекты")
        menu_projects.addAction("Новый проект", self.add_project)
        menu_projects.addAction("Изменить выбранный проект", self.edit_project)
        menu_projects.addAction("Удалить выбранный проект", self.delete_project)

        menu_tasks = self.menuBar().addMenu("Задачи")
        menu_tasks.addAction("Добавить задачу", self.add_task)
        menu_tasks.addAction("Изменить задачу", self.edit_task)
        menu_tasks.addAction("Удалить задачу", self.delete_task)

        menu_tags = self.menuBar().addMenu("Метки")
        menu_tags.addAction("Фильтр по метке", self.focus_tag_filter)

        menu_help = self.menuBar().addMenu("Справка")
        menu_help.addAction("О программе", self.show_about)

    def _create_layout(self) -> None:
        root = QWidget()
        root.setObjectName("central")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.sidebar_collapsed = False
        self._sidebar_mode_compact = False
        self._sidebar_target_collapsed = False
        self.sidebar = self._build_sidebar()
        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(self._build_main_panel(), 1)
        self.setCentralWidget(root)

        status = QStatusBar()
        status.setSizeGripEnabled(False)
        self.saved_status = QLabel()
        self.saved_status.setProperty("class", "muted")
        self.saved_status.setContentsMargins(20, 6, 0, 6)
        status.addWidget(self.saved_status)
        self._mark_saved()
        self.status_counts = QLabel()
        self.status_counts.setProperty("class", "muted")
        self.status_counts.setContentsMargins(0, 6, 24, 6)
        status.addPermanentWidget(self.status_counts)
        self.setStatusBar(status)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(302)
        sidebar.setMouseTracking(True)
        layout = QVBoxLayout(sidebar)
        self.sidebar_layout = layout
        layout.setContentsMargins(20, 8, 20, 16)
        layout.setSpacing(8)

        self.brand_header = QWidget(sidebar)
        brand_layout = QVBoxLayout(self.brand_header)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(14)

        toggle_row = QHBoxLayout()
        toggle_row.setContentsMargins(0, 0, 0, 0)
        toggle_row.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.toggle_row = toggle_row
        self.sidebar_toggle = QToolButton(self.brand_header)
        self.sidebar_toggle.setObjectName("sidebarToggle")
        self.sidebar_toggle.setIcon(glyph_icon("arrow-menu-left.svg", "#ad9691", 18))
        self.sidebar_toggle.setIconSize(QSize(18, 18))
        self.sidebar_toggle.setToolTip("Свернуть боковую панель")
        self.sidebar_toggle.setFixedSize(26, 28)
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        toggle_row.addWidget(self.sidebar_toggle)
        brand_layout.addLayout(toggle_row)

        self.brand_row = QHBoxLayout()
        self.brand_row.setContentsMargins(0, 0, 0, 0)
        self.brand_row.setSpacing(8)
        self.workspace_logo = ClickableLabel("TF", self.brand_header)
        self.workspace_logo.setObjectName("avatar")
        self.workspace_logo.setFixedSize(40, 40)
        self.workspace_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.workspace_logo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.workspace_logo.setToolTip("Настроить изображение рабочего пространства")
        self.workspace_logo.clicked.connect(self._show_workspace_avatar_menu)
        self.workspace_name_text, self._workspace_avatar = db.get_workspace()
        self._set_workspace_logo()
        self.brand_title = QLabel("Мои проекты", self.brand_header)
        self.brand_title.setStyleSheet("font-size:18px; font-weight:600;")
        self.brand_row.addWidget(self.workspace_logo)
        self.brand_row.addStretch(1)
        self.brand_row.addWidget(self.brand_title)
        self.brand_row.addStretch(2)
        brand_layout.addLayout(self.brand_row)

        workspace_row = QHBoxLayout()
        workspace_row.setContentsMargins(0, 0, 0, 0)
        workspace_row.setSpacing(6)
        self.workspace_subtitle = QLabel(self.workspace_name_text, self.brand_header)
        self.workspace_subtitle.setProperty("class", "muted")
        self.workspace_subtitle.setMaximumWidth(200)
        self.workspace_subtitle.setToolTip(self.workspace_name_text)
        self.edit_workspace_button = QToolButton(self.brand_header)
        self.edit_workspace_button.setObjectName("profileEdit")
        self.edit_workspace_button.setIcon(glyph_icon("edit.svg", "#ad9691", 17))
        self.edit_workspace_button.setToolTip("Изменить имя и изображение пространства")
        self.edit_workspace_button.clicked.connect(self.edit_workspace)
        workspace_row.addWidget(self.workspace_subtitle)
        workspace_row.addStretch()
        workspace_row.addWidget(self.edit_workspace_button)
        brand_layout.addLayout(workspace_row)
        layout.addWidget(self.brand_header)
        layout.addSpacing(18)
        layout.addWidget(self._divider())
        layout.addSpacing(10)

        self.projects_header = QWidget(sidebar)
        projects_header_row = QHBoxLayout(self.projects_header)
        projects_header_row.setContentsMargins(0, 0, 0, 0)
        projects_header_row.setSpacing(6)
        self.project_section = QLabel("ПРОЕКТЫ", self.projects_header)
        self.project_section.setProperty("class", "sectionTitle")
        projects_header_row.addWidget(self.project_section)
        projects_header_row.addStretch()
        self.project_sort_button = QToolButton(self.projects_header)
        self.project_sort_button.setObjectName("projectSort")
        self.project_sort_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.project_sort_button.setIcon(glyph_icon("sort.svg", "#ad9691", 16))
        self.project_sort_button.setIconSize(QSize(16, 16))
        self.project_sort_button.setToolTip("Сортировка проектов: отключена")
        self.project_sort_button.setFixedSize(28, 28)
        self.project_sort_button.clicked.connect(self._cycle_project_sort)
        projects_header_row.addWidget(self.project_sort_button)
        layout.addWidget(self.projects_header)

        self.project_scroll = SmoothScrollArea(sidebar)
        self.project_scroll.setObjectName("projectScroll")
        self.project_scroll.setWidgetResizable(True)
        self.project_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.project_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.project_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.project_scroll.setMinimumHeight(100)
        self.project_scroll.verticalScrollBar().setObjectName("projectListScrollBar")
        project_list = QWidget(self.project_scroll)
        project_list.setObjectName("projectList")
        self.project_nav = QVBoxLayout(project_list)
        self.project_nav.setContentsMargins(0, 0, 0, 0)
        self.project_nav.setSpacing(3)
        self.project_scroll.setWidget(project_list)
        layout.addWidget(self.project_scroll, 1)
        self._rebuild_project_buttons()

        self.new_project_button = QPushButton("＋   Новый проект")
        self.new_project_button.setObjectName("newProject")
        self.new_project_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.new_project_button.clicked.connect(self.add_project)
        layout.addWidget(self.new_project_button)
        layout.addSpacing(16)
        layout.addWidget(self._divider())
        layout.addSpacing(8)

        self.all_tasks_nav = self._nav_shell("tasks.svg", "Все задачи")  # список из трёх полосок
        self.all_tasks_nav.clicked.connect(lambda: self.select_project(None))
        layout.addWidget(self.all_tasks_nav)

        tags_nav = self._nav_shell("tag.svg", "Метки")  # ярлык-метка
        self.tags_nav = tags_nav
        tags_nav.clicked.connect(self.focus_tag_filter)
        layout.addWidget(tags_nav)
        layout.addStretch()

        self.sidebar_progress = QWidget()
        progress_layout = QVBoxLayout(self.sidebar_progress)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(7)
        progress_label = QHBoxLayout()
        self.progress_title = QLabel("Задачи выполнены")
        self.progress_title.setProperty("class", "muted")
        self.progress_count = QLabel("0 из 0")
        progress_label.addWidget(self.progress_title)
        progress_label.addStretch()
        progress_label.addWidget(self.progress_count)
        progress_layout.addLayout(progress_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        progress_layout.addWidget(self.progress_bar)
        layout.addWidget(self.sidebar_progress)
        return sidebar

    def _rebuild_project_buttons(self) -> None:
        while self.project_nav.count():
            item = self.project_nav.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._project_buttons.clear()
        self._project_counts.clear()
        all_button = self._make_nav_button("projects.svg", "Все проекты", None)  # стопка слоёв
        self.project_nav.addWidget(all_button)
        icons = {
            "Учёба": "🎓",          # академическая шапочка (study.svg не добавлен — эмодзи)
            "Работа": "💼",         # портфель (work.svg не добавлен — эмодзи)
            "Личное": "folder.svg",  # папка
        }
        projects = list(self.projects)
        if self._project_sort_mode == 1:
            projects.sort(key=str.casefold, reverse=True)
        elif self._project_sort_mode == 2:
            projects.sort(key=str.casefold)
        for project in projects:
            # папка — для новых проектов без своей иконки
            button = self._make_nav_button(icons.get(project, "folder.svg"), project, project)
            self.project_nav.addWidget(button)
        self.project_nav.addStretch(1)

    def _cycle_project_sort(self) -> None:
        self._project_sort_mode = (self._project_sort_mode + 1) % 3
        states = (
            ("sort.svg", "Сортировка проектов: отключена"),
            ("sort-desc.svg", "Сортировка проектов: по убыванию"),
            ("sort-asc.svg", "Сортировка проектов: по возрастанию"),
        )
        icon, tooltip = states[self._project_sort_mode]
        self.project_sort_button.setIcon(glyph_icon(icon, "#ad9691", 16))
        self.project_sort_button.setToolTip(tooltip)
        self._refresh_sidebar()

    @staticmethod
    def _nav_shell(icon: str, text: str, count: QLabel | None = None) -> QPushButton:
        """Кнопка навигации: иконка и текст слева, счётчик справа."""
        button = QPushButton()
        button.setObjectName("navButton")
        button.setFixedHeight(46)
        row = QHBoxLayout(button)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(12)
        icon_label = QLabel()
        if icon.endswith(".svg"):
            icon_label.setPixmap(glyph_icon(icon, "#ad9691", 18).pixmap(18, 18))
        else:
            icon_label.setText(icon)
        icon_label.setFixedWidth(20)
        text_label = QLabel(text)
        for widget in (icon_label, text_label):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            widget.setStyleSheet("background:transparent; font-size:16px;")
            row.addWidget(widget)
        row.addStretch()
        button._nav_spacer = None
        if count is not None:
            count.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            count.setProperty("class", "navCount")
            count.setStyleSheet("background:transparent;")
            row.addWidget(count)
        button._nav_icon = icon_label
        button._nav_text = text_label
        button._nav_count = count
        button._nav_label = text
        return button

    def _make_nav_button(self, icon: str, text: str, project: str | None) -> QPushButton:
        count = QLabel("0")
        button = self._nav_shell(icon, text, count)
        button.setCheckable(True)
        button.setProperty("project", project or "__all__")
        self._project_buttons[project or "__all__"] = button
        self._project_counts[project or "__all__"] = count
        button.clicked.connect(lambda _checked=False, value=project: self.select_project(value))
        self._set_nav_compact(button)
        return button

    def _build_main_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("mainPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        self.page_title = QLabel("Все задачи")
        self.page_title.setProperty("class", "pageTitle")
        self.today_label = QLabel()
        self.today_label.setProperty("class", "muted")
        self.today_label.setStyleSheet("font-size:16px;")
        header.addWidget(self.page_title, 0, Qt.AlignmentFlag.AlignBaseline)
        date_offset = QWidget()
        date_layout = QVBoxLayout(date_offset)
        date_layout.setContentsMargins(0, 8, 0, 0)
        date_layout.setSpacing(0)
        date_layout.addWidget(self.today_label, 0, Qt.AlignmentFlag.AlignTop)
        date_layout.addStretch()
        header.addWidget(date_offset, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch()

        self.list_button = QPushButton("☰   Список")
        self.list_button.setObjectName("segLeft")
        self.list_button.setCheckable(True)
        self.kanban_button = QPushButton("Kanban")
        self.kanban_button.setIcon(glyph_icon("kanban.svg", "#eee3df", 22))
        self.kanban_button.setIconSize(QSize(22, 22))
        self.kanban_button.setObjectName("segRight")
        self.kanban_button.setCheckable(True)
        self.view_group = QButtonGroup(self)
        self.view_group.setExclusive(True)
        self.view_group.addButton(self.list_button, 0)
        self.view_group.addButton(self.kanban_button, 1)
        self.list_button.setChecked(True)
        self.view_group.idClicked.connect(self.change_view)
        segment = QHBoxLayout()
        segment.setSpacing(0)
        for button in (self.list_button, self.kanban_button):
            button.setFixedSize(115, 40)
        segment.addWidget(self.list_button)
        segment.addWidget(self.kanban_button)
        header.addLayout(segment)
        layout.addLayout(header)

        metrics_panel = QFrame()
        metrics_panel.setObjectName("metricsPanel")
        metrics = QHBoxLayout(metrics_panel)
        metrics.setContentsMargins(0, 0, 0, 0)
        metrics.setSpacing(16)
        self.metric_values: dict[str, QLabel] = {}
        for key, caption, color in (
            ("total", "Всего", "#eee3df"),
            ("active", "Активных", "#e9a35a"),
            ("done", "Выполнено", "#8eb79b"),
            ("overdue", "Просрочено", "#ed7770"),
        ):
            card = QFrame()
            card.setObjectName("metricCell")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            card_layout.setSpacing(6)
            card.setFixedHeight(82)
            glyph = {
                "total": "metric_total.svg",      # стопка задач — «Всего»
                "active": "metric_active.svg",    # круговой индикатор активных задач
                "done": "metric_done.svg",        # галочка в кружке — «Выполнено»
                "overdue": "metric_overdue.svg",  # часы — «Просрочено»
            }[key]
            icon = QLabel()
            if glyph.endswith(".svg"):
                icon.setPixmap(glyph_icon(glyph, color, 24).pixmap(24, 24))
            else:
                icon.setText(glyph)
            icon.setStyleSheet(f"color:{color}; font-size:22px;")
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setFixedSize(24, 24)
            caption_label = QLabel(caption)
            caption_label.setProperty("class", "metricCaption")
            caption_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value = QLabel("0")
            value.setProperty("class", "metricValue")
            value.setStyleSheet(f"color:{color};")
            card_layout.addStretch(1)
            card_layout.addWidget(caption_label)
            value_row = QHBoxLayout()
            value_row.setContentsMargins(0, 0, 0, 0)
            value_row.setSpacing(8)
            value_row.addStretch()
            value_row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
            value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            value_row.addWidget(value, 0, Qt.AlignmentFlag.AlignVCenter)
            value_row.addStretch()
            card_layout.addLayout(value_row)
            card_layout.addStretch(1)
            metrics.addWidget(card, 1)
            self.metric_values[key] = value
        layout.addWidget(metrics_panel)

        filters = QHBoxLayout()
        filters.setSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по названию…")
        self.search.addAction(self._search_icon(), QLineEdit.ActionPosition.TrailingPosition)
        self.search.textChanged.connect(self._search_changed)
        filters.addWidget(self.search, 5)
        self.project_filter = self._make_filter("Проект: все", ["Все"] + self.projects)
        self.status_filter = self._make_filter("Статус: все", ["Все"] + list(STATUSES))
        self.priority_filter = self._make_filter("Приоритет: все", ["Все"] + list(PRIORITIES))
        self.tag_filter = self._make_filter("Метка: все", ["Все"] + self._all_tags())
        for combo in (self.project_filter, self.status_filter, self.priority_filter, self.tag_filter):
            combo.currentIndexChanged.connect(self._filter_changed)
            filters.addWidget(combo, 3)
        layout.addLayout(filters)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.add_button = QPushButton("＋   Добавить")
        self.add_button.setObjectName("primaryButton")
        self.edit_button = QPushButton("Изменить")
        self.edit_button.setIcon(glyph_icon("edit.svg", "#eadeda", 17))
        self.edit_button.setIconSize(QSize(17, 17))
        self.delete_button = QPushButton("Удалить")
        self.delete_button.setIcon(glyph_icon("trash.svg", "#eadeda", 17))
        self.delete_button.setIconSize(QSize(17, 17))
        self.export_button = QPushButton("Экспорт CSV")
        self.export_button.setIcon(glyph_icon("file-export.svg", "#eadeda", 17))
        self.export_button.setIconSize(QSize(17, 17))
        self.export_button.setToolTip("Экспортировать задачи с учётом текущих фильтров")
        self.import_button = QPushButton("Импорт CSV")
        self.import_button.setIcon(glyph_icon("import-svg.svg", "#eadeda", 17))
        self.import_button.setIconSize(QSize(17, 17))
        self.import_button.setToolTip("Добавить задачи из CSV-файла")
        self.report_button = QPushButton("PDF-отчёт")
        self.report_button.setIcon(glyph_icon("create-report.svg", "#eadeda", 17))
        self.report_button.setIconSize(QSize(17, 17))
        self.report_button.setToolTip("Создать PDF-отчёт с учётом текущих фильтров и сортировки")
        self.add_button.clicked.connect(self.add_task)
        self.edit_button.clicked.connect(self.edit_task)
        self.delete_button.clicked.connect(self.delete_task)
        self.export_button.clicked.connect(self.export_tasks_csv)
        self.import_button.clicked.connect(self.import_tasks_csv)
        self.report_button.clicked.connect(self.create_pdf_report)
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()
        actions.addWidget(self.export_button)
        actions.addWidget(self.import_button)
        actions.addWidget(self.report_button)
        self.selection_count = QLabel()
        self.selection_count.setProperty("class", "muted")
        actions.addWidget(self.selection_count)
        layout.addLayout(actions)

        self.views = QStackedWidget()
        self.table = self._build_table()
        self.kanban = self._build_kanban()
        self.views.addWidget(self.table)
        self.views.addWidget(self.kanban)
        self._view_animation: QPropertyAnimation | None = None
        layout.addWidget(self.views, 1)
        return panel

    @staticmethod
    def _search_icon():
        return glyph_icon("search.svg", "#ad9691", 18)  # лупа в поле поиска

    def _make_filter(self, label: str, values: list[str]) -> QComboBox:
        combo = QComboBox()
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(8)
        combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        combo.addItem(label, "__placeholder__")
        for value in values[1:]:
            combo.addItem(value, value)
        combo.setCurrentIndex(0)
        return combo

    def _build_table(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("tablePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 0)
        layout.setSpacing(0)
        self.table_widget = ResponsiveTaskTable(0, 6)
        self.table_header = TaskTableHeader(Qt.Orientation.Horizontal, self.table_widget)
        self.table_widget.setHorizontalHeader(self.table_header)
        self.table_widget.setHorizontalHeaderLabels(["Название", "Проект", "Срок", "Приоритет", "Статус", "Метки"])
        self.table_widget.setAlternatingRowColors(True)
        self.table_widget.setShowGrid(False)
        self.table_widget.setWordWrap(False)
        self.table_widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_widget.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table_widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table_widget.verticalHeader().hide()
        header = self.table_header
        header.setFont(self.table_widget.font())
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setHighlightSections(False)
        header.setSectionsClickable(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setToolTip("Чек-марк справа выделяет все задачи. Ctrl+клик по строкам выделяет несколько задач.")
        self.table_header.toggle_all_requested.connect(self._toggle_all_tasks)
        self.table_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(50)
        header.sectionClicked.connect(self._cycle_task_sort)
        self._update_task_sort_indicator()
        self.table_widget.setItemDelegateForColumn(0, TaskTitleDelegate(self.table_widget))
        self.table_widget.setItemDelegateForColumn(3, TaskPriorityDelegate(self.table_widget))
        self._task_tags_delegate = TaskTagsDelegate(self.table_widget)
        self.table_widget.setItemDelegateForColumn(5, self._task_tags_delegate)
        self.table_widget.itemChanged.connect(self._table_item_changed)
        self.table_widget.itemSelectionChanged.connect(self._selection_changed)
        self.table_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_widget.customContextMenuRequested.connect(self._show_table_task_context_menu)
        layout.addWidget(self.table_widget, 1)
        footer_frame = QFrame()
        footer_frame.setObjectName("tableFooter")
        footer = QHBoxLayout(footer_frame)
        footer.setContentsMargins(4, 12, 4, 12)
        self.shown_count = QLabel()
        self.shown_count.setProperty("class", "muted")
        footer.addWidget(self.shown_count)
        footer.addStretch()
        layout.addWidget(footer_frame)
        self.table_summary = QLabel()  # счётчик для логики, в макете не показывается
        self.table_summary.hide()
        return panel

    def _build_kanban(self) -> QScrollArea:
        area = QScrollArea()
        area.setObjectName("kanbanArea")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.kanban_container = QWidget()
        self.kanban_container.setObjectName("kanbanContainer")
        self.kanban_layout = QHBoxLayout(self.kanban_container)
        self.kanban_layout.setContentsMargins(0, 0, 0, 0)
        self.kanban_layout.setSpacing(12)
        area.setWidget(self.kanban_container)
        return area

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color:#573033; background:#573033; max-height:1px;")
        return line

    def toggle_sidebar(self) -> None:
        compact = not self._sidebar_target_collapsed
        self._sidebar_target_collapsed = compact
        target_width = 78 if compact else 302
        current_width = self.sidebar.width()
        if hasattr(self, "_sidebar_animation"):
            self._sidebar_animation.stop()
        self.sidebar.setFixedWidth(current_width)
        self._sidebar_animation = QVariantAnimation(self)
        self._sidebar_animation.setDuration(500)
        self._sidebar_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._sidebar_animation.setStartValue(current_width)
        self._sidebar_animation.setEndValue(target_width)
        self._sidebar_animation.valueChanged.connect(
            lambda width, target=compact: self._sidebar_animation_frame(width, target)
        )
        self._sidebar_animation.finished.connect(
            lambda target=compact, width=target_width: self._finish_sidebar_animation(target, width)
        )
        self._sidebar_animation.start()

    def _sidebar_animation_frame(self, width: float, compact: bool) -> None:
        self.sidebar.setFixedWidth(round(width))
        # Keep labels and button contents in their current layout until the panel
        # is almost at its destination. This prevents icon-only buttons appearing
        # in a still-wide sidebar during collapse (and the inverse during expand).
        threshold = 112 if compact else 236
        if self._sidebar_mode_compact != compact and (
            (compact and width <= threshold) or (not compact and width >= threshold)
        ):
            self._apply_sidebar_mode(compact)

    def _finish_sidebar_animation(self, compact: bool, target_width: int) -> None:
        self.sidebar.setFixedWidth(target_width)
        if self._sidebar_mode_compact != compact:
            self._apply_sidebar_mode(compact)

    def _apply_sidebar_mode(self, compact: bool) -> None:
        self._sidebar_mode_compact = compact
        self.sidebar_collapsed = compact
        self.sidebar_layout.setContentsMargins(8 if compact else 20, 8, 8 if compact else 20, 16)
        self.brand_header.layout().setSpacing(14)
        if compact and not hasattr(self, "brand_spacers"):
            right_spacer = self.brand_row.takeAt(3)
            left_spacer = self.brand_row.takeAt(1)
            self.brand_spacers = (left_spacer, right_spacer)
        elif not compact and hasattr(self, "brand_spacers"):
            left_spacer, right_spacer = self.brand_spacers
            self.brand_row.insertItem(1, left_spacer)
            self.brand_row.insertItem(3, right_spacer)
            del self.brand_spacers
        self.brand_row.setAlignment(Qt.AlignmentFlag.AlignCenter if compact else Qt.AlignmentFlag(0))
        self.toggle_row.setAlignment(Qt.AlignmentFlag.AlignHCenter if compact else Qt.AlignmentFlag.AlignRight)
        self.sidebar_toggle.setIcon(glyph_icon(
            "arrow-right-from-line.svg" if compact else "arrow-menu-left.svg", "#ad9691", 18
        ))
        self.sidebar_toggle.setFixedSize(26, 28)
        self.sidebar_toggle.setToolTip("Развернуть боковую панель" if compact else "Свернуть боковую панель")
        self.brand_title.setVisible(not compact)
        self.workspace_subtitle.setVisible(not compact)
        self.edit_workspace_button.setVisible(not compact)
        self.projects_header.setVisible(not compact)
        self.sidebar_progress.setVisible(not compact)
        self.new_project_button.setText("＋" if compact else "＋   Новый проект")
        self.new_project_button.setToolTip("Новый проект" if compact else "")
        self.new_project_button.setProperty("collapsed", compact)
        self.new_project_button.style().unpolish(self.new_project_button)
        self.new_project_button.style().polish(self.new_project_button)
        for button in [*self._project_buttons.values(), self.all_tasks_nav, self.tags_nav]:
            self._set_nav_compact(button)

    def _set_nav_compact(self, button: QPushButton) -> None:
        compact = self._sidebar_mode_compact
        button._nav_text.setVisible(not compact)
        if button._nav_count is not None:
            button._nav_count.setVisible(not compact)
        row = button.layout()
        if compact and button._nav_spacer is None:
            button._nav_spacer = row.takeAt(2)
        elif not compact and button._nav_spacer is not None:
            row.insertItem(2, button._nav_spacer)
            button._nav_spacer = None
        row.setContentsMargins(0 if compact else 14, 0, 0 if compact else 14, 0)
        row.setSpacing(0 if compact else 12)
        row.setAlignment(Qt.AlignmentFlag.AlignCenter if compact else Qt.AlignmentFlag.AlignLeft)
        button.setToolTip(button._nav_label if compact else "")

    def _mark_saved(self) -> None:
        if hasattr(self, "saved_status"):
            self.saved_status.setText(
                f"Изменения сохранены · последнее сохранение: {datetime.now().strftime('%d.%m.%Y, %H:%M:%S')}"
            )

    def refresh(self, reload: bool = True) -> None:
        self._search_refresh_timer.stop()
        if reload:
            self.tasks = db.list_tasks()
            self.projects = db.list_projects()
            self.tags = db.list_tags()
        self._refresh_filters()
        self._refresh_sidebar()
        self._refresh_metrics()
        self.refresh_content()

    def _search_changed(self, _text: str) -> None:
        logger.info("Пользователь изменил поисковый запрос")
        self._search_refresh_timer.start()

    def _filter_changed(self, *_args) -> None:
        logger.info("Пользователь изменил фильтр")
        self._search_refresh_timer.stop()
        self.refresh_content()

    def _refresh_filters(self) -> None:
        current_project = self.project_filter.currentData() if hasattr(self, "project_filter") else "__placeholder__"
        current_tag = self.tag_filter.currentData() if hasattr(self, "tag_filter") else "__placeholder__"
        self._reset_combo(self.project_filter, "Проект: все", self.projects, current_project)
        self._reset_combo(self.tag_filter, "Метка: все", self.tags, current_tag)

    @staticmethod
    def _reset_combo(combo: QComboBox, placeholder: str, values: list[str], current: str | None) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(placeholder, "__placeholder__")
        for value in values:
            combo.addItem(value, value)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _all_tags(self) -> list[str]:
        return list(self.tags)

    def _refresh_sidebar(self) -> None:
        if not hasattr(self, "progress_bar"):
            return
        signature = (tuple(self.projects), self._project_sort_mode)
        if signature != self._project_nav_signature:
            self._rebuild_project_buttons()
            self._project_nav_signature = signature
        task_counts = Counter(task.project for task in self.tasks)
        all_button = self._project_buttons.get("__all__")
        if all_button:
            count = len(self.projects)
            self._project_counts["__all__"].setText(str(count))
            all_button.setChecked(self.project_filter.currentData() == "__placeholder__")
        for project, button in self._project_buttons.items():
            if project == "__all__":
                continue
            count = task_counts.get(project, 0)
            self._project_counts[project].setText(str(count))
            button.setChecked(self.project_filter.currentData() == project)
        completed = sum(task.is_done for task in self.tasks)
        total = len(self.tasks)
        self.progress_count.setText(f"{completed} из {total}")
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(completed)

    def _refresh_metrics(self) -> None:
        total = len(self.tasks)
        done = sum(task.is_done for task in self.tasks)
        self.metric_values["total"].setText(str(total))
        self.metric_values["active"].setText(str(total - done))
        self.metric_values["done"].setText(str(done))
        overdue = sum(task.is_overdue for task in self.tasks)
        self.metric_values["overdue"].setText(str(overdue))

    def _set_workspace_logo(self) -> None:
        pixmap = QPixmap()
        if self._workspace_avatar:
            pixmap.loadFromData(QByteArray(self._workspace_avatar))
        if pixmap.isNull():
            self.workspace_logo.setPixmap(QPixmap())
            self.workspace_logo.setText("TF")
        else:
            self.workspace_logo.setText("")
            scaled = pixmap.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                   Qt.TransformationMode.SmoothTransformation)
            rounded = QPixmap(40, 40)
            rounded.fill(Qt.GlobalColor.transparent)
            painter = QPainter(rounded)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(0, 0, 40, 40, 8, 8)
            painter.setClipPath(path)
            painter.drawPixmap((40 - scaled.width()) // 2, (40 - scaled.height()) // 2, scaled)
            painter.end()
            self.workspace_logo.setPixmap(rounded)

    def edit_workspace(self) -> None:
        dialog = WorkspaceDialog(self.workspace_name_text, self._workspace_avatar, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.name.text().strip()
        if not name:
            ValidationDialog("Введите название рабочего пространства.", self).exec()
            return
        try:
            db.set_workspace(name, dialog.avatar)
        except Exception as error:
            logger.exception("Не удалось сохранить параметры рабочего пространства")
            QMessageBox.warning(self, "Не удалось сохранить настройки", str(error))
            return
        self.workspace_name_text = name
        self._workspace_avatar = dialog.avatar
        self.workspace_subtitle.setText(name)
        self.workspace_subtitle.setToolTip(name)
        self._set_workspace_logo()
        self._mark_saved()
        logger.info("Настройки рабочего пространства сохранены")

    def _show_workspace_avatar_menu(self) -> None:
        menu = QMenu(self)
        menu.setObjectName("avatarMenu")
        menu.addAction("Выбрать изображение…", self._choose_workspace_avatar)
        menu.addAction("Настройки рабочего пространства", self.edit_workspace)
        if self._workspace_avatar:
            menu.addSeparator()
            menu.addAction("Сбросить изображение", self._reset_workspace_avatar)
        menu.exec(self.workspace_logo.mapToGlobal(QPoint(0, self.workspace_logo.height())))

    def _choose_workspace_avatar(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите изображение рабочего пространства",
            "",
            "Изображения (*.png *.jpg *.jpeg *.bmp *.gif)",
        )
        if not path:
            return
        if QPixmap(path).isNull():
            QMessageBox.warning(self, "Не удалось открыть изображение", "Выберите файл PNG, JPG, BMP или GIF.")
            return
        self._save_workspace_avatar(Path(path).read_bytes())

    def _reset_workspace_avatar(self) -> None:
        self._save_workspace_avatar(None)

    def _save_workspace_avatar(self, avatar: bytes | None) -> None:
        try:
            db.set_workspace(self.workspace_name_text, avatar)
        except Exception as error:
            logger.exception("Не удалось сохранить изображение рабочего пространства")
            QMessageBox.warning(self, "Не удалось сохранить изображение", str(error))
            return
        self._workspace_avatar = avatar
        self._set_workspace_logo()
        self._mark_saved()
        logger.info("Изображение рабочего пространства сохранено")

    def _visible_tasks(self) -> list[Task]:
        query = self.search.text().strip().casefold()
        project = self.project_filter.currentData()
        status = self.status_filter.currentData()
        priority = self.priority_filter.currentData()
        tag = self.tag_filter.currentData()
        if project == "__placeholder__":
            project = None
        if status == "__placeholder__":
            status = None
        if priority == "__placeholder__":
            priority = None
        if tag == "__placeholder__":
            tag = None
        return [
            task for task in self.tasks
            if (not query or query in task.title.casefold())
            and (not project or task.project == project)
            and (not status or task.status == status)
            and (not priority or task.priority == priority)
            and (not tag or tag in task.tags)
        ]

    def _cycle_task_sort(self, column: int) -> None:
        if column not in (0, 2, 3, 4):
            return
        if column != self._task_sort_column:
            self._task_sort_column = column
            self._task_sort_mode = 1
        else:
            self._task_sort_mode = (self._task_sort_mode + 1) % 3
        self._update_task_sort_indicator()
        self.refresh_content()

    def _update_task_sort_indicator(self) -> None:
        if not hasattr(self, "table_widget"):
            return
        labels = {0: "Название", 2: "Срок", 3: "Приоритет", 4: "Статус"}
        direction = {1: "↓", 2: "↑"}.get(self._task_sort_mode, "")
        for column, label in labels.items():
            header_item = self.table_widget.horizontalHeaderItem(column)
            if header_item is not None:
                arrow = direction if column == self._task_sort_column else ""
                header_item.setText(f"{label}  {arrow}" if arrow else label)

    def _sort_visible_tasks(self, tasks: list[Task]) -> list[Task]:
        column = self._task_sort_column
        if self._task_sort_mode == 0 or column is None:
            return tasks
        descending = self._task_sort_mode == 1
        if column == 0:
            return sorted(tasks, key=lambda task: task.title.casefold(), reverse=descending)
        if column == 2:
            dated = [task for task in tasks if task.due_date is not None]
            undated = [task for task in tasks if task.due_date is None]
            dated.sort(key=lambda task: task.due_date, reverse=descending)
            return dated + undated
        if column == 3:
            order = {priority: index for index, priority in enumerate(PRIORITIES)}
            return sorted(tasks, key=lambda task: order.get(task.priority, len(order)), reverse=descending)
        if column == 4:
            order = {status: index for index, status in enumerate(STATUSES)}
            return sorted(tasks, key=lambda task: order.get(task.status, len(order)), reverse=descending)
        return tasks

    def _show_table_task_context_menu(self, position: QPoint) -> None:
        row = self.table_widget.indexAt(position).row()
        if row < 0:
            return
        task_item = self.table_widget.item(row, 0)
        if task_item is None:
            return
        selected_rows = {index.row() for index in self.table_widget.selectionModel().selectedRows()}
        if len(selected_rows) >= 2 and row in selected_rows:
            self._show_multi_selection_menu(self.table_widget.viewport().mapToGlobal(position))
            return
        self.table_widget.setCurrentCell(row, 0)
        self.table_widget.selectRow(row)
        task_id = task_item.data(Qt.ItemDataRole.UserRole)
        self._show_task_context_menu(task_id, self.table_widget.viewport().mapToGlobal(position))

    def _show_multi_selection_menu(self, global_position: QPoint) -> None:
        """For a multi-row selection only deletion is allowed."""
        count = len(self._selected_task_ids())
        menu = QMenu(self)
        menu.setStyleSheet("QMenu::item { padding: 8px 24px 8px 34px; margin: 2px 3px; } QMenu::icon { margin-left: 5px; }")
        delete_action = menu.addAction(glyph_icon("trash.svg", "#eadeda", 16), f"Удалить выбранные ({count})")
        chosen_action = menu.exec(global_position)
        if chosen_action == delete_action:
            self.delete_task()

    def _show_task_context_menu(self, task_id: str, global_position: QPoint) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        self.selected_task_id = task_id
        self._update_selection_label(1)
        menu = QMenu(self)
        menu.setStyleSheet("QMenu::item { padding: 8px 24px 8px 34px; margin: 2px 3px; } QMenu::icon { margin-left: 5px; }")
        open_action = menu.addAction("Открыть задачу")
        edit_action = menu.addAction(glyph_icon("edit.svg", "#eadeda", 16), "Изменить")
        delete_action = menu.addAction(glyph_icon("trash.svg", "#eadeda", 16), "Удалить")
        move_menu = menu.addMenu("Переместить в статус")
        status_actions = {move_menu.addAction(status): status for status in STATUSES if status != task.status}
        chosen_action = menu.exec(global_position)
        if chosen_action == open_action:
            self._open_task_details(task_id)
        elif chosen_action == edit_action:
            self.edit_task()
        elif chosen_action == delete_action:
            self.delete_task()
        elif chosen_action in status_actions:
            self._set_task_status(task, status_actions[chosen_action])

    def refresh_content(self, *_args) -> None:
        if not hasattr(self, "table_widget"):
            return
        visible_tasks = self._visible_tasks()
        tasks = self._sort_visible_tasks(visible_tasks)
        if self.views.currentIndex() == 0:
            self._updating_table = True
            self.table_widget.setUpdatesEnabled(False)
            self.table_widget.clearContents()
            self.table_widget.clearSelection()
            self.table_widget.setRowCount(len(tasks))
            selected_row = -1
            for row, task in enumerate(tasks):
                title = QTableWidgetItem(task.title)
                title.setData(Qt.ItemDataRole.UserRole, task.task_id)
                title.setData(TASK_DESCRIPTION_ROLE, task.description.strip())
                if task.description.strip():
                    title.setToolTip(task.description.strip())
                title.setFlags(title.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                title.setCheckState(Qt.CheckState.Checked if task.is_done else Qt.CheckState.Unchecked)
                if task.is_done:
                    font = title.font()
                    font.setStrikeOut(True)
                    title.setFont(font)
                    title.setForeground(QColor("#ad9691"))
                self.table_widget.setItem(row, 0, title)

                project_item = QTableWidgetItem(task.project)
                project_item.setForeground(QColor("#ad9691"))
                self.table_widget.setItem(row, 1, project_item)
                risk = task.deadline_risk
                due_text = task.due_date.strftime("%d.%m.%Y") if task.due_date else "—"
                deadline = QTableWidgetItem(f"! {due_text}" if risk else due_text)
                deadline_color = {"overdue": "#ed4f5a", "soon": "#e9a35a"}.get(risk, "#ad9691")
                deadline.setForeground(QColor(deadline_color))
                if task.deadline_risk_reason:
                    deadline.setToolTip(task.deadline_risk_reason)
                self.table_widget.setItem(row, 2, deadline)

                self.table_widget.setItem(row, 3, QTableWidgetItem(task.priority))
                status = QTableWidgetItem("●  " + task.status)
                status.setForeground(QColor({"Выполнено": "#8eb79b", "В работе": "#eee3df", "К выполнению": "#eee3df"}[task.status]))
                self.table_widget.setItem(row, 4, status)
                tags_item = QTableWidgetItem("; ".join(task.tags))
                tags_item.setData(Qt.ItemDataRole.UserRole, list(task.tags))
                self.table_widget.setItem(row, 5, tags_item)
                if risk:
                    row_color = QColor("#431b20" if risk == "overdue" else "#38251a")
                    for column in range(self.table_widget.columnCount()):
                        cell = self.table_widget.item(row, column)
                        if cell is not None:
                            cell.setBackground(row_color)
                row_height = max(54, self._task_tags_delegate.height_for(task.tags, self.table_widget.columnWidth(5)))
                if task.description.strip():
                    row_height = max(row_height, 66)
                self.table_widget.setRowHeight(row, row_height)
                if task.task_id == self.selected_task_id:
                    selected_row = row
            self._updating_table = False
            self.table_widget.setUpdatesEnabled(True)
            if selected_row >= 0:
                self.table_widget.selectRow(selected_row)
        else:
            self._render_kanban(visible_tasks)

        shown = len(tasks)
        total = len(self.tasks)
        if hasattr(self, "status_counts"):
            self.status_counts.setText(f"Задач: {total}  ·  Проектов: {len(self.projects)}")
        self.shown_count.setText(f"Показано {shown} из {total} задач")
        self._update_selection_label(1 if self.selected_task_id else 0)
        self._update_action_state(len(self._selected_task_ids()))
        self._sync_header_check_state()
        self.table_summary.setText(f"Задачи выполнены {sum(t.is_done for t in self.tasks)} из {total}")
        self.today_label.setText(self._russian_date(date.today()))

    def _render_kanban(self, tasks: list[Task]) -> None:
        scroll_positions = {
            status: cards.verticalScrollBar().value()
            for status, cards in self._kanban_lists.items()
        }
        horizontal_position = self.kanban.horizontalScrollBar().value()
        self.kanban_container.setUpdatesEnabled(False)
        while self.kanban_layout.count():
            item = self.kanban_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._kanban_lists.clear()
        self._kanban_items.clear()
        counts = {status: 0 for status in STATUSES}
        grouped_tasks = {status: [] for status in STATUSES}
        for task in tasks:
            counts[task.status] += 1
            grouped_tasks[task.status].append(task)

        for status in STATUSES:
            column = QFrame()
            column.setObjectName("kanbanColumn")
            column.setMinimumWidth(340)
            column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            col_layout = QVBoxLayout(column)
            col_layout.setContentsMargins(0, 0, 0, 10)
            col_layout.setSpacing(8)
            heading_bar = QFrame()
            heading_bar.setObjectName("kanbanColumnHeader")
            heading_bar.setFixedHeight(48)
            heading_layout = QHBoxLayout(heading_bar)
            heading_layout.setContentsMargins(14, 0, 14, 0)
            heading = QLabel(status)
            heading.setStyleSheet("font-weight:700; font-size:16px;")
            heading_count = QLabel(str(counts[status]))
            heading_count.setStyleSheet("font-size:15px;")
            heading_layout.addWidget(heading)
            heading_layout.addStretch()
            heading_layout.addWidget(heading_count)
            col_layout.addWidget(heading_bar)
            cards = KanbanTaskList()
            cards.setObjectName("kanbanCards")
            cards.setFrameShape(QFrame.Shape.NoFrame)
            cards.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            cards.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            cards.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            cards.setMouseTracking(True)
            cards.setUniformItemSizes(False)
            cards.setSpacing(2)
            cards.setItemDelegate(KanbanCardDelegate(cards))
            cards.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            cards.itemClicked.connect(lambda item: self._select_task(item.data(Qt.ItemDataRole.UserRole + 1)))
            cards.itemDoubleClicked.connect(lambda item: self._open_kanban_task(item))
            cards.status_change_requested.connect(self._show_task_status_menu)
            cards.open_task_requested.connect(self._open_task_details)
            cards.customContextMenuRequested.connect(
                lambda position, target=cards: self._show_kanban_context_menu(target, position)
            )
            col_layout.addWidget(cards, 1)
            self._kanban_lists[status] = cards
            for task in grouped_tasks[status]:
                card = QListWidgetItem()
                card.setData(Qt.ItemDataRole.UserRole, task)
                card.setData(Qt.ItemDataRole.UserRole + 1, task.task_id)
                card.setToolTip(task.description.strip() or task.title)
                cards.addItem(card)
                if task.task_id == self.selected_task_id:
                    cards.setCurrentItem(card)
                self._kanban_items[task.task_id] = card
            self.kanban_layout.addWidget(column, 1)
        self.kanban_container.setUpdatesEnabled(True)

        def restore_scroll_positions() -> None:
            for status, value in scroll_positions.items():
                cards = self._kanban_lists.get(status)
                if cards is not None:
                    cards.verticalScrollBar().setValue(value)
            self.kanban.horizontalScrollBar().setValue(horizontal_position)

        QTimer.singleShot(0, restore_scroll_positions)

    def _open_kanban_task(self, item: QListWidgetItem) -> None:
        self.selected_task_id = item.data(Qt.ItemDataRole.UserRole + 1)
        self.edit_task()

    def _open_task_details(self, task_id: str) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        self.selected_task_id = task_id
        dialog = TaskDetailsDialog(task, self)
        dialog.exec()

    def _show_task_status_menu(self, task_id: str, global_position: QPoint) -> None:
        task = self._task_by_id(task_id)
        if task is None:
            return
        self._select_task(task_id)
        menu = QMenu(self)
        actions = {menu.addAction(status): status for status in STATUSES}
        for action, status in actions.items():
            if status == task.status:
                action.setEnabled(False)
        chosen_action = menu.exec(global_position)
        if chosen_action in actions:
            self._set_task_status(task, actions[chosen_action])

    def _show_kanban_context_menu(self, cards: QListWidget, position: QPoint) -> None:
        item = cards.itemAt(position)
        if item is None:
            return
        task_id = item.data(Qt.ItemDataRole.UserRole + 1)
        self.selected_task_id = task_id
        for task_list in self._kanban_lists.values():
            task_list.clearSelection()
        current = cards.currentItem()
        if current is not None and current is not item:
            current.setSelected(False)
        item.setSelected(True)
        cards.setCurrentItem(item)
        self._update_selection_label(1)
        self._show_task_context_menu(task_id, cards.viewport().mapToGlobal(position))

    @staticmethod
    def _russian_date(value: date) -> str:
        months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
        return f"{value.day} {months[value.month - 1]} {value.year}"

    def _table_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating_table or item.column() != 0:
            return
        task_id = item.data(Qt.ItemDataRole.UserRole)
        task = self._task_by_id(task_id)
        if task:
            previous_status = task.status
            task.status = "Выполнено" if item.checkState() == Qt.CheckState.Checked else "К выполнению"
            scroll_value = self.table_widget.verticalScrollBar().value()
            try:
                db.update_task(task)
            except Exception as error:
                task.status = previous_status
                self._updating_table = True
                item.setCheckState(
                    Qt.CheckState.Checked if task.is_done else Qt.CheckState.Unchecked
                )
                self._updating_table = False
                logger.exception("Не удалось сохранить статус задачи")
                QMessageBox.warning(self, "Не удалось изменить статус", str(error))
                return
            self.selected_task_id = task_id
            logger.info("Статус задачи изменён (id=%s)", task.task_id)
            self.refresh(reload=False)
            scrollbar = self.table_widget.verticalScrollBar()
            QTimer.singleShot(0, lambda bar=scrollbar, value=scroll_value: bar.setValue(value))
            self._mark_saved()

    def _selection_changed(self) -> None:
        if self._updating_table:
            return
        selected_ids = self._selected_task_ids()
        selected_count = len(selected_ids)
        row = self.table_widget.currentRow()
        item = self.table_widget.item(row, 0) if row >= 0 else None
        if selected_count == 0:
            self.selected_task_id = None
        elif item is not None:
            self.selected_task_id = item.data(Qt.ItemDataRole.UserRole)
        else:
            self.selected_task_id = selected_ids[0]
        self._update_selection_label(selected_count)
        self._update_action_state(selected_count)
        self._sync_header_check_state()

    def _selected_task_ids(self) -> list[str]:
        """Task ids selected in the list view (multi-selection supported)."""
        if not hasattr(self, "table_widget"):
            return []
        if hasattr(self, "views") and self.views.currentIndex() != 0:
            return []
        model = self.table_widget.selectionModel()
        if model is None:
            return []
        task_ids: list[str] = []
        for index in model.selectedRows():
            item = self.table_widget.item(index.row(), 0)
            if item is not None:
                task_id = item.data(Qt.ItemDataRole.UserRole)
                if task_id:
                    task_ids.append(task_id)
        return task_ids

    def _update_selection_label(self, selected_count: int) -> None:
        if not hasattr(self, "selection_count"):
            return
        if selected_count == 1:
            text = f"{len(self.tasks)} задач · выбрана 1"
        else:
            text = f"{len(self.tasks)} задач · выбрано {selected_count}"
        self.selection_count.setText(text)

    def _update_action_state(self, selected_count: int) -> None:
        multiple = selected_count >= 2
        if hasattr(self, "edit_button"):
            self.edit_button.setEnabled(not multiple)
            self.edit_button.setToolTip(
                "При выделении нескольких задач доступно только удаление"
                if multiple else "Изменить выбранную задачу"
            )

    def _toggle_all_tasks(self, checked: bool) -> None:
        if self._updating_table or self.table_widget.rowCount() == 0:
            return
        if checked:
            self.table_widget.selectAll()
        else:
            self.table_widget.clearSelection()
        self._selection_changed()

    def _sync_header_check_state(self) -> None:
        if not hasattr(self, "table_header"):
            return
        model = self.table_widget.selectionModel()
        selected = len(model.selectedRows()) if model is not None else 0
        total = self.table_widget.rowCount()
        if total == 0 or selected == 0:
            state = Qt.CheckState.Unchecked
        elif selected >= total:
            state = Qt.CheckState.Checked
        else:
            state = Qt.CheckState.PartiallyChecked
        self.table_header.set_check_state(state)

    def _select_task(self, task_id: str) -> None:
        self.selected_task_id = task_id
        self._update_selection_label(1)
        if self.views.currentIndex() == 1:
            item = self._kanban_items.get(task_id)
            if item is not None:
                for task_list in self._kanban_lists.values():
                    task_list.clearSelection()
                cards = item.listWidget()
                previous = cards.currentItem()
                if previous is not None and previous is not item:
                    previous.setSelected(False)
                item.setSelected(True)
                cards.setCurrentItem(item)
            return
        self.refresh_content()

    def _task_by_id(self, task_id: str | None) -> Task | None:
        return next((task for task in self.tasks if task.task_id == task_id), None)

    def select_project(self, project: str | None) -> None:
        logger.info("Выбран раздел проектов")
        index = self.project_filter.findData(project if project else "__placeholder__")
        self.project_filter.setCurrentIndex(max(0, index))
        self.page_title.setText(f"Проект: {project}" if project else "Все задачи")
        self._refresh_sidebar()

    def change_view(self, view_id: int) -> None:
        view_name = "список" if view_id == 0 else "Kanban"
        logger.info("Переключено представление: %s", view_name)
        if view_id < 0 or view_id >= self.views.count() or view_id == self.views.currentIndex():
            return
        self.views.setCurrentIndex(view_id)
        self.refresh_content()
        self._fade_in_current_view()

    def _fade_in_current_view(self) -> None:
        """Fade the active task view in after a view change or task creation."""
        if self._view_animation is not None:
            effect = self._view_animation.targetObject()
            self._view_animation.stop()
            for index in range(self.views.count()):
                view = self.views.widget(index)
                if view.graphicsEffect() is effect:
                    view.setGraphicsEffect(None)
            self._view_animation.deleteLater()
            self._view_animation = None
        if len(self._visible_tasks()) > 120:
            return
        view = self.views.currentWidget()
        effect = QGraphicsOpacityEffect(view)
        view.setGraphicsEffect(effect)
        effect.setOpacity(0.0)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(320)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda current=animation: self._clear_view_animation(current))
        self._view_animation = animation
        animation.start()

    def _clear_view_animation(self, animation: QPropertyAnimation) -> None:
        if self._view_animation is animation:
            self._view_animation = None
        effect = animation.targetObject()
        for index in range(self.views.count()):
            view = self.views.widget(index)
            if view.graphicsEffect() is effect:
                view.setGraphicsEffect(None)
        animation.deleteLater()

    def add_project(self) -> None:
        dialog = ProjectDialog(self)
        if not dialog.exec():
            return
        name = dialog.name.text().strip()
        if not name:
            ValidationDialog("Введите название проекта.", self).exec()
            return
        try:
            db.add_project(name, dialog.description.toPlainText())
        except Exception as error:
            logger.exception("Не удалось добавить проект")
            QMessageBox.warning(self, "Не удалось создать проект", str(error))
            return
        self.refresh()
        self.select_project(name)
        self._mark_saved()
        logger.info("Проект добавлен")

    def edit_project(self) -> None:
        project = self.project_filter.currentData()
        if not project or project == "__placeholder__":
            QMessageBox.information(self, "Изменение проекта", "Сначала выберите проект в фильтре.")
            return
        row = db.get_project(project)
        dialog = ProjectDialog(self, project, row[1] if row else "")
        if not dialog.exec():
            return
        name = dialog.name.text().strip()
        if not name:
            ValidationDialog("Введите название проекта.", self).exec()
            return
        try:
            db.update_project(project, name, dialog.description.toPlainText())
        except Exception as error:
            logger.exception("Не удалось изменить проект")
            QMessageBox.warning(self, "Не удалось изменить проект", str(error))
            return
        self.refresh()
        self.select_project(name)
        self._mark_saved()
        logger.info("Проект изменён")

    def delete_project(self) -> None:
        project = self.project_filter.currentData()
        if not project or project == "__placeholder__":
            QMessageBox.information(self, "Удаление проекта", "Сначала выберите проект в фильтре.")
            return
        answer = QMessageBox.question(self, "Удалить проект?",
            f"Проект «{project}» и все его задачи будут удалены. Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            try:
                db.delete_project(project)
            except Exception as error:
                logger.exception("Не удалось удалить проект")
                QMessageBox.warning(self, "Не удалось удалить проект", str(error))
                return
            self.selected_task_id = None
            self.refresh()
            self.select_project(None)
            self._mark_saved()
            logger.info("Проект и его задачи удалены")

    def add_task(self) -> None:
        if not self.projects:
            QMessageBox.information(self, "Сначала создайте проект", "Для задачи нужно выбрать проект. Создайте проект через меню «Проекты».")
            return
        dialog = TaskDialog(self, tags=self._all_tags())
        dialog.project.addItems(self.projects)
        selected = self.project_filter.currentData()
        if selected in self.projects:
            dialog.project.setCurrentText(selected)
        dialog.title_mic.clicked.connect(lambda: self._recognize_into(dialog, "title"))
        dialog.description_mic.clicked.connect(lambda: self._recognize_into(dialog, "description"))
        if not dialog.exec():
            return
        title = dialog.title_edit.text().strip()
        if not title:
            ValidationDialog("Введите название задачи.", self).exec()
            return
        due_qdate = dialog.due.date()
        due = date(due_qdate.year(), due_qdate.month(), due_qdate.day()) if dialog.due_enabled.isChecked() else None
        task = Task(title, dialog.project.currentText(), due, dialog.priority.currentText(), dialog.status.currentText(),
                    [box.property("tagName") for box in dialog.tag_boxes if box.isChecked()], description=dialog.description.toPlainText())
        try:
            db.add_task(task)
        except Exception as error:
            logger.exception("Не удалось добавить задачу")
            QMessageBox.warning(self, "Не удалось сохранить задачу", str(error))
            return
        self.selected_task_id = task.task_id
        self.refresh()
        self._fade_in_current_view()
        self._mark_saved()
        logger.info("Задача добавлена (id=%s)", task.task_id)

    def edit_task(self) -> None:
        if len(self._selected_task_ids()) >= 2:
            QMessageBox.information(
                self, "Изменение задачи",
                "При выделении нескольких задач доступно только удаление.",
            )
            return
        task = self._task_by_id(self.selected_task_id)
        if not task:
            QMessageBox.information(self, "Изменение задачи", "Сначала выберите задачу в списке или на Kanban-доске.")
            return
        dialog = TaskDialog(self, "Изменить задачу", tags=self._all_tags())
        dialog.project.addItems(self.projects)
        dialog.set_task(task)
        dialog.title_mic.clicked.connect(lambda: self._recognize_into(dialog, "title"))
        dialog.description_mic.clicked.connect(lambda: self._recognize_into(dialog, "description"))
        if not dialog.exec():
            return
        title = dialog.title_edit.text().strip()
        if not title:
            ValidationDialog("Введите название задачи.", self).exec()
            return
        due_qdate = dialog.due.date()
        task.title = title
        task.description = dialog.description.toPlainText()
        task.project = dialog.project.currentText()
        task.due_date = date(due_qdate.year(), due_qdate.month(), due_qdate.day()) if dialog.due_enabled.isChecked() else None
        task.priority = dialog.priority.currentText()
        task.status = dialog.status.currentText()
        task.tags = [box.property("tagName") for box in dialog.tag_boxes if box.isChecked()]
        try:
            db.update_task(task)
        except Exception as error:
            logger.exception("Не удалось изменить задачу")
            QMessageBox.warning(self, "Не удалось сохранить задачу", str(error))
            return
        self.refresh()
        self._mark_saved()
        logger.info("Задача изменена (id=%s)", task.task_id)

    def delete_task(self) -> None:
        selected_ids = self._selected_task_ids()
        tasks: list[Task] = []
        if selected_ids:
            tasks = [task for task in (self._task_by_id(task_id) for task_id in selected_ids) if task]
        if not tasks:
            task = self._task_by_id(self.selected_task_id)
            if not task:
                QMessageBox.information(self, "Удаление задачи", "Сначала выберите задачу.")
                return
            tasks = [task]

        if len(tasks) == 1:
            task = tasks[0]
            if not ConfirmDeleteDialog(task.title, self, task.project).exec():
                return
        else:
            answer = QMessageBox.question(
                self,
                "Удалить задачи?",
                f"Удалить выбранные задачи ({len(tasks)})? Это действие нельзя отменить.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return

        try:
            for task in tasks:
                db.delete_task(task.task_id)
        except Exception as error:
            logger.exception("Не удалось удалить задачи")
            QMessageBox.warning(self, "Не удалось удалить задачи", str(error))
            return
        self.selected_task_id = None
        self.refresh()
        self._mark_saved()
        logger.info("Удалено задач: %s", len(tasks))

    def export_tasks_csv(self) -> None:
        tasks = self._sort_visible_tasks(self._visible_tasks())
        filename, _ = QFileDialog.getSaveFileName(
            self, "Экспорт задач в CSV", "Задачи.csv", "CSV-файл (*.csv)"
        )
        if not filename:
            return
        if not filename.lower().endswith(".csv"):
            filename += ".csv"
        try:
            with open(filename, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                writer.writerow(("Название", "Проект", "Срок", "Приоритет", "Статус", "Метки", "Описание", "Риск срока"))
                for task in tasks:
                    writer.writerow((
                        task.title,
                        task.project,
                        task.due_date.strftime("%d.%m.%Y") if task.due_date else "",
                        task.priority,
                        task.status,
                        "; ".join(task.tags),
                        task.description,
                        task.deadline_risk_reason,
                    ))
        except OSError as error:
            logger.exception("Не удалось экспортировать задачи в CSV")
            QMessageBox.warning(self, "Не удалось экспортировать задачи", str(error))
            return
        logger.info("Экспортировано задач в CSV: %s", len(tasks))
        self.statusBar().showMessage(f"Экспортировано задач: {len(tasks)}", 7000)

    def _report_filter_summary(self) -> list[str]:
        """Describe the filters currently applied to the task list."""
        summary = []
        query = self.search.text().strip()
        if query:
            summary.append(f"поиск «{escape(query)}»")
        for caption, combo in (("статус", self.status_filter),
                               ("приоритет", self.priority_filter),
                               ("метка", self.tag_filter)):
            value = combo.currentData()
            if value and value != "__placeholder__":
                summary.append(f"{caption}: {escape(value)}")
        return summary

    def _report_sort_description(self) -> str:
        """Describe the sorting currently applied to the task list."""
        labels = {0: "название", 2: "срок", 3: "приоритет", 4: "статус"}
        column = self._task_sort_column
        if self._task_sort_mode == 0 or column is None:
            return "по умолчанию (как в списке задач)"
        direction = {1: "по убыванию", 2: "по возрастанию"}.get(self._task_sort_mode, "")
        return f"{labels.get(column, '')} {direction}".strip()

    def create_pdf_report(self) -> None:
        selected_project = self.project_filter.currentData()
        project = None if selected_project == "__placeholder__" else selected_project
        # Отчёт повторяет текущее представление списка: активные фильтры и выбранную сортировку.
        tasks = self._sort_visible_tasks(self._visible_tasks())
        if not tasks:
            QMessageBox.information(
                self, "PDF-отчёт",
                "По текущим фильтрам нет задач для отчёта. Измените фильтры и попробуйте снова.",
            )
            return

        report_name = f"Отчёт_{project}" if project else "Отчёт_Все_проекты"
        report_name = "".join("_" if character in '<>:"/\\|?*' else character for character in report_name)
        filename, _ = QFileDialog.getSaveFileName(
            self, "Создать PDF-отчёт", f"{report_name}.pdf", "PDF-файл (*.pdf)"
        )
        if not filename:
            return
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"

        rows = []
        for number, task in enumerate(tasks, start=1):
            due = task.due_date.strftime("%d.%m.%Y") if task.due_date else "—"
            tags = ", ".join(task.tags) if task.tags else "—"
            description = escape(task.description.strip()).replace("\n", "<br>") or "—"
            rows.append(
                "<tr>"
                f"<td>{number}</td><td>{escape(task.title)}</td><td>{escape(task.project)}</td>"
                f"<td>{escape(due)}</td><td>{escape(task.priority)}</td><td>{escape(task.status)}</td>"
                f"<td>{escape(tags)}</td><td>{description}</td>"
                "</tr>"
            )
        scope_parts = [
            f"Проект: {escape(project)}" if project else "Все проекты",
            f"Задач: {len(tasks)}",
            f"Дата: {date.today().strftime('%d.%m.%Y')}",
        ]
        filters = self._report_filter_summary()
        if filters:
            scope_parts.append("Фильтры: " + ", ".join(filters))
        scope_parts.append("Сортировка: " + escape(self._report_sort_description()))
        scope_title = " · ".join(scope_parts)
        html = f"""
            <html><head><meta charset="utf-8"><style>
            body {{ font-family: Arial, sans-serif; color: #222; font-size: 9pt; }}
            h1 {{ font-size: 20pt; margin-bottom: 4pt; }}
            p {{ color: #555; margin-top: 0; }}
            table {{ width: 100%; border-collapse: collapse; }}
            th {{ background: #eeeeee; font-weight: bold; }}
            th, td {{ border: 1px solid #999; padding: 5px; vertical-align: top; }}
            td:first-child {{ text-align: center; }}
            </style></head><body>
            <h1>Отчёт по задачам TaskFlow</h1>
            <p>{scope_title}</p>
            <table><thead><tr><th>№</th><th>Название</th><th>Проект</th><th>Срок</th>
            <th>Приоритет</th><th>Статус</th><th>Метки</th><th>Описание</th></tr></thead>
            <tbody>{''.join(rows)}</tbody></table>
            </body></html>
        """
        try:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(filename)
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            document = QTextDocument()
            document.setDefaultFont(QFont("Arial", 10))
            document.setHtml(html)
            document.print_(printer)
        except Exception as error:
            logger.exception("Не удалось создать PDF-отчёт")
            QMessageBox.warning(self, "Не удалось создать отчёт", str(error))
            return
        self.statusBar().showMessage(f"PDF-отчёт сохранён: {filename}", 9000)
        logger.info("Создан PDF-отчёт по задачам: %s", len(tasks))

    def import_tasks_csv(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Импорт задач из CSV", "", "CSV-файл (*.csv);;Все файлы (*.*)"
        )
        if not filename:
            return

        try:
            with open(filename, "r", encoding="utf-8-sig", newline="") as source:
                sample = source.read(8192)
                source.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(source, dialect=dialect)
                if not reader.fieldnames:
                    raise ValueError("В CSV-файле отсутствует строка заголовков.")

                columns = {name.strip().casefold(): name for name in reader.fieldnames if name}

                def find_value(row: dict, *aliases: str) -> str:
                    for alias in aliases:
                        column = columns.get(alias.casefold())
                        if column is not None:
                            return (row.get(column) or "").strip()
                    return ""

                if not any(alias in columns for alias in ("название", "title")):
                    raise ValueError("В CSV-файле не найден обязательный столбец «Название».")
                if not any(alias in columns for alias in ("проект", "project")):
                    raise ValueError("В CSV-файле не найден обязательный столбец «Проект».")

                imported: list[Task] = []
                for row_number, row in enumerate(reader, start=2):
                    if not any((value or "").strip() for value in row.values() if value is not None):
                        continue
                    title = find_value(row, "название", "title")
                    project = find_value(row, "проект", "project")
                    if not title:
                        raise ValueError(f"Строка {row_number}: не заполнено название задачи.")
                    if not project:
                        raise ValueError(f"Строка {row_number}: не указан проект.")

                    due_text = find_value(row, "срок", "срок выполнения", "due date", "due_date")
                    due_date = None
                    if due_text:
                        for date_format in ("%d.%m.%Y", "%Y-%m-%d"):
                            try:
                                due_date = datetime.strptime(due_text, date_format).date()
                                break
                            except ValueError:
                                pass
                        if due_date is None:
                            raise ValueError(
                                f"Строка {row_number}: срок «{due_text}» должен быть в формате ДД.ММ.ГГГГ."
                            )

                    priority = find_value(row, "приоритет", "priority") or "Средний"
                    status = find_value(row, "статус", "status") or "К выполнению"
                    if priority not in PRIORITIES:
                        raise ValueError(f"Строка {row_number}: неизвестный приоритет «{priority}».")
                    if status not in STATUSES:
                        raise ValueError(f"Строка {row_number}: неизвестный статус «{status}».")

                    tag_text = find_value(row, "метки", "tags", "теги")
                    if ";" in tag_text:
                        tags = [part.strip() for part in tag_text.split(";") if part.strip()]
                    else:
                        tags = [part.strip() for part in tag_text.split(",") if part.strip()]
                    description = find_value(row, "описание", "description")
                    imported.append(Task(
                        title=title,
                        project=project,
                        due_date=due_date,
                        priority=priority,
                        status=status,
                        tags=tags,
                        description=description,
                    ))

            if not imported:
                raise ValueError("В CSV-файле нет задач для импорта.")

            existing_projects = set(db.list_projects())
            missing_projects = sorted({task.project for task in imported if task.project not in existing_projects})
            if missing_projects:
                names = ", ".join(f"«{name}»" for name in missing_projects)
                answer = QMessageBox.question(
                    self,
                    "Создать проекты из CSV?",
                    f"В файле есть проекты, которых пока нет в TaskFlow: {names}.\n\n"
                    "Создать их автоматически без описания и продолжить импорт?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

            db.add_tasks(imported, create_missing_projects=bool(missing_projects))
        except Exception as error:
            logger.exception("Не удалось импортировать задачи из CSV")
            QMessageBox.warning(self, "Не удалось импортировать CSV", str(error))
            return

        self.selected_task_id = imported[-1].task_id
        self.search.clear()
        self.select_project(None)
        for combo in (self.status_filter, self.priority_filter, self.tag_filter):
            combo.setCurrentIndex(0)
        self.refresh()
        self._mark_saved()
        self.statusBar().showMessage(f"Импортировано задач: {len(imported)}", 7000)
        logger.info("Импортировано задач из CSV: %s", len(imported))

    def focus_tag_filter(self) -> None:
        logger.info("Открыто управление метками")
        tags = db.list_tags()
        counts = {tag: sum(tag in task.tags for task in self.tasks) for tag in tags}
        dialog = TagsDialog(tags, self, counts)
        def reload_tags(select: str | None = None) -> None:
            values = db.list_tags()
            self.tags = values
            usage = {tag: sum(tag in task.tags for task in self.tasks) for tag in values}
            dialog.replace_tags(values, usage)
            self._refresh_filters()
        def add_tag() -> None:
            name = dialog.new_tag.text().strip()
            if not name:
                ValidationDialog("Введите название метки.", dialog).exec()
                return
            try:
                db.add_tag(name)
                dialog.new_tag.clear()
                reload_tags(name)
                self._mark_saved()
                logger.info("Метка добавлена")
            except Exception as error:
                logger.exception("Не удалось добавить метку")
                QMessageBox.warning(dialog, "Не удалось добавить метку", str(error))
        def rename_tag() -> None:
            row = dialog.list.currentRow()
            if row < 0:
                return
            old = db.list_tags()[row]
            new, accepted = QInputDialog.getText(dialog, "Переименовать метку", "Название:", text=old)
            if accepted and new.strip():
                try:
                    db.rename_tag(old, new)
                    reload_tags(new)
                    self.refresh()
                    self._mark_saved()
                except Exception as error:
                    logger.exception("Не удалось переименовать метку")
                    QMessageBox.warning(dialog, "Не удалось переименовать метку", str(error))
        def remove_tag() -> None:
            row = dialog.list.currentRow()
            values = db.list_tags()
            if row < 0:
                return
            name = values[row]
            answer = QMessageBox.question(dialog, "Удалить метку?", f"Метка «{name}» будет снята со всех задач.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer == QMessageBox.StandardButton.Yes:
                try:
                    db.delete_tag(name)
                    self.refresh()
                    reload_tags()
                    self._mark_saved()
                    logger.info("Метка удалена")
                except Exception as error:
                    logger.exception("Не удалось удалить метку")
                    QMessageBox.warning(dialog, "Не удалось удалить метку", str(error))
        dialog.add_button.clicked.connect(add_tag)
        dialog.rename_button.clicked.connect(rename_tag)
        dialog.delete_button.clicked.connect(remove_tag)
        dialog.exec()

    def _recognize_into(self, dialog: TaskDialog, field: str) -> None:
        if self._voice_worker and self._voice_worker.isRunning():
            return
        logger.info("Запущено распознавание речи для поля: %s", field)
        voice_dialog = VoiceDialog("record", dialog)
        worker = SpeechWorker(self)
        self._voice_worker = worker
        worker.activity_changed.connect(voice_dialog.update_activity)

        def stop_recording() -> None:
            worker.stop_recording()
            voice_dialog.set_processing()
            logger.info("Остановлена запись голоса; выполняется распознавание")

        def cancel_recording() -> None:
            worker.cancel_recording()
            self.statusBar().showMessage("Голосовой ввод отменён", 5000)
            logger.info("Пользователь отменил голосовой ввод")

        def finished(text: str, error: str) -> None:
            if error == "__cancelled__" or worker.cancelled:
                return
            if error:
                logger.error("Голосовой ввод завершился ошибкой: %s", error)
                voice_dialog.reject()
                QMessageBox.warning(dialog, "Голосовой ввод", error)
            else:
                logger.info("Голосовой ввод успешно распознан для поля: %s", field)
                if dialog.isVisible():
                    if field == "title":
                        dialog.title_edit.setText((dialog.title_edit.text().strip() + " " + text).strip())
                        dialog.set_title_state("voice", "Текст распознан. Проверьте и при необходимости исправьте его.")
                    else:
                        current = dialog.description.toPlainText().strip()
                        dialog.description.setPlainText((current + " " + text).strip())
                    voice_dialog.accept()
                    self.statusBar().showMessage("Распознанный текст добавлен в форму. Проверьте его перед сохранением.", 8000)

        voice_dialog.ok_button.clicked.connect(stop_recording)
        voice_dialog.cancel_button.clicked.connect(cancel_recording)
        voice_dialog.finished.connect(lambda result: worker.cancel_recording()
                                      if result == QDialog.DialogCode.Rejected and worker.isRunning() else None)
        worker.recognized.connect(finished)
        worker.finished.connect(lambda current=worker: self._clear_voice_worker(current))
        worker.start()
        voice_dialog.open()

    def _clear_voice_worker(self, worker: SpeechWorker) -> None:
        if self._voice_worker is worker:
            self._voice_worker = None

    def show_about(self) -> None:
        AboutDialog(self).exec()

    def _set_task_status(self, task: Task, status: str) -> None:
        if task.status == status:
            return
        task.status = status
        try:
            db.update_task(task)
        except Exception as error:
            logger.exception("Не удалось изменить статус задачи")
            QMessageBox.warning(self, "Не удалось изменить статус", str(error))
            return
        self._mark_saved()
        self.refresh(reload=False)
