"""Диалоги TaskFlow: только внешний вид, без бизнес-логики."""

from pathlib import Path
from math import ceil
from time import monotonic
from PySide6.QtCore import QByteArray, QDate, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFrame,
    QFileDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .models import PRIORITIES, STATUSES

ICON_DIR = Path(__file__).resolve().parent.parent / "icons"

# Иконки диалогов: имя SVG-файла из icons/ или глиф Segoe Fluent Icons, если файла нет
MIC = "mic.svg"            # микрофон — поля «Название»/«Описание», карточка записи
MIC_OFF = "mic_off.svg"    # перечёркнутый микрофон — ошибка «Микрофон недоступен»
CALENDAR = "calendar.svg"  # календарь — поле «Срок»
DELETE = "delete.svg"      # корзина — «Удалить задачу?», «Удалить» в метках
EDIT = "edit.svg"          # карандаш — «Переименовать» в метках
ADD = "add.svg"            # плюс — «Добавить» в метках
CLOSE = "\uE711"           # крестик закрытия диалога (close.svg не добавлен — глиф шрифта)
WARNING = "warning.svg"    # треугольник с «!» — «Речь не распознана», ошибка валидации
REFRESH = "refresh.svg"    # круговая стрелка — кнопка «Повторить»
STOP = "stop.svg"          # квадрат «стоп» — кнопка «Остановить» запись
CHECK = "check.svg"        # галочка — «Текст распознан»

TAG_COLORS = {"Учёба": "#d0613a", "Важно": "#d9534a", "Работа": "#9a7cc4", "Личное": "#5fae7a"}
DEFAULT_TAGS = ["Учёба", "Важно", "Работа", "Личное"]
PRIVACY_POLICY_URL = "https://policies.google.com/privacy?hl=ru"
PRIVACY_POLICY_SECTIONS = (
    (
        "Что говорится в политике Google",
        "Политика Google относит звук, переданный сервису, к медиаданным. В разделе о голосовом управлении приведён такой пример: «Когда Вы используете голосовое управление, например произносите команду “Окей, Google”, мы записываем Вашу фразу (включая несколько секунд до нее) и другие звуки.»",
    ),
    (
        "Как работает голосовой ввод TaskFlow",
        "Этот пример относится к голосовым функциям Google. TaskFlow не ожидает фразу активации и не включает микрофон заранее: запись начинается только после нажатия пользователем кнопки микрофона. Остановить её можно вручную; максимальная длительность — 60 секунд.",
    ),
    (
        "Передача и хранение аудио",
        "Во время записи микрофон может захватить окружающие звуки. Фрагмент временно находится в оперативной памяти, после остановки отправляется через Интернет в Google Speech Recognition. Сервис возвращает распознанный текст в выбранное поле TaskFlow. Если затем сохранить задачу, сохраняется текст; исходная аудиозапись в задачу не добавляется.",
    ),
    (
        "Данные TaskFlow",
        "TaskFlow использует базу данных PostgreSQL. База данных хранится локально на этом компьютере. В ней сохраняются названия и описания задач, проекты и метки. TaskFlow не сохраняет аудиофайл на диск или в базу данных; названия задач, описания, проекты, метки и параметры подключения не отправляются в запросе распознавания.",
    ),
    (
        "Обработка данных Google",
        "После передачи аудио его обработку выполняет Google по своим правилам. Политика Google не устанавливает единый срок хранения для всех сервисов. Просмотр и удаление некоторых сохранённых данных зависят от продукта и настроек аккаунта. TaskFlow не управляет обработкой аудио после передачи.",
    ),
)


def glyph_icon(glyph: str, color: str = "#eee3df", size: int = 20) -> QIcon:
    """Иконка из SVG (перекрашенная в color) или из глифа шрифта."""
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    if glyph.endswith(".svg"):
        svg = (ICON_DIR / glyph).read_text(encoding="utf-8")
        svg = svg.replace("currentColor", color).replace("#000000", color)
        QSvgRenderer(QByteArray(svg.encode())).render(painter)
        painter.end()
        return QIcon(pix)
    font = QFont()
    font.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
    font.setPixelSize(int(size * 1.5))
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QRect(0, 0, size * 2, size * 2), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pix)


def plural(n: int, forms: tuple[str, str, str]) -> str:
    if n % 10 == 1 and n % 100 != 11:
        word = forms[0]
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        word = forms[1]
    else:
        word = forms[2]
    return f"{n} {word}"


def icon_box(glyph: str, color: str, kind: str = "iconBox") -> QLabel:
    box = QLabel()
    box.setProperty("class", kind)
    box.setFixedSize(44, 44)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    box.setPixmap(glyph_icon(glyph, color, 22).pixmap(22, 22))
    return box


def label(text: str, kind: str = "fieldLabel", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setProperty("class", kind)
    widget.setWordWrap(wrap)
    return widget


class TagChipCheckBox(QCheckBox):
    """Make the full painted tag chip clickable, including its padding."""

    def hitButton(self, position: QPoint) -> bool:
        return self.rect().contains(position)


class BaseDialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str, width: int = 560, header: bool = True) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setObjectName("card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(width)
        self._overlay: QWidget | None = None
        self._drag = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        if header:
            bar = QFrame()
            bar.setObjectName("dialogHeader")
            row = QHBoxLayout(bar)
            row.setContentsMargins(22, 14, 12, 14)
            row.addWidget(label(title, "dialogTitle"))
            row.addStretch()
            close = QToolButton()
            close.setObjectName("closeButton")
            close.setIcon(glyph_icon(CLOSE, "#ad9691"))
            close.clicked.connect(self.reject)
            row.addWidget(close)
            outer.addWidget(bar)
        body = QWidget()
        body.setObjectName("dialogBody")
        self.root = QVBoxLayout(body)
        self.root.setContentsMargins(22, 20, 22, 20)
        self.root.setSpacing(8)
        outer.addWidget(body)

    def add_buttons(self, cancel: str = "Отмена", ok: str = "Сохранить", note: str = "",
                    ok_name: str = "primaryButton", ok_icon: QIcon | None = None,
                    accept_on_ok: bool = True) -> None:
        self.root.addSpacing(14)
        row = QHBoxLayout()
        row.setSpacing(10)
        if note:
            row.addWidget(label(note, "muted"))
        row.addStretch()
        if cancel:
            cancel_button = QPushButton(cancel)
            cancel_button.clicked.connect(self.reject)
            row.addWidget(cancel_button)
            self.cancel_button = cancel_button
        else:
            self.cancel_button = None
        ok_button = QPushButton(ok)
        ok_button.setObjectName(ok_name)
        if ok_icon:
            ok_button.setIcon(ok_icon)
        if accept_on_ok:
            ok_button.clicked.connect(self.accept)
        self.ok_button = ok_button
        row.addWidget(ok_button)
        self.root.addLayout(row)

    def add_message(self, glyph: str, color: str, lead: str, text: str) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(icon_box(glyph, color), 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(6)
        texts.addWidget(label(lead, "dialogLead", True))
        texts.addWidget(label(text, "muted", True))
        row.addLayout(texts, 1)
        self.root.addLayout(row)

    # Затемнение главного окна под модальным диалогом
    def showEvent(self, event) -> None:
        host = self.parentWidget()
        if host and self._overlay is None:
            window = host.window()
            self._overlay = QWidget(window)
            self._overlay.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            self._overlay.setStyleSheet("background: rgba(8, 3, 4, 165);")
            self._overlay.setGeometry(window.rect())
            self._overlay.show()
        super().showEvent(event)

    def done(self, result: int) -> None:
        if self._overlay:
            self._overlay.deleteLater()
            self._overlay = None
        super().done(result)

    def mousePressEvent(self, event) -> None:
        self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            target = event.globalPosition().toPoint() - self._drag
            host = self.parentWidget().window() if self.parentWidget() else None
            if host:
                bounds = host.frameGeometry()
                target.setX(max(bounds.left(), min(target.x(), bounds.right() - self.width() + 1)))
                target.setY(max(bounds.top(), min(target.y(), bounds.bottom() - self.height() + 1)))
            self.move(target)


class PrivacyConsentDialog(BaseDialog):
    """Первичное согласие на передачу аудио в сервис распознавания Google."""

    WAIT_SECONDS = 20

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, "Согласие на голосовой ввод", 940)
        self.setFixedSize(940, 780)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.root.addWidget(label("Перед началом работы", "dialogLead"))

        notice = QFrame()
        notice.setObjectName("privacyNotice")
        notice_layout = QVBoxLayout(notice)
        notice_layout.setContentsMargins(8, 8, 8, 8)

        scroll_area = QScrollArea(notice)
        scroll_area.setObjectName("privacyTextScroll")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setMinimumHeight(500)
        scroll_area.viewport().setAutoFillBackground(False)

        content = QWidget()
        content.setObjectName("privacyTextContents")
        content.setAutoFillBackground(False)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(14, 12, 14, 12)
        content_layout.setSpacing(18)
        for heading, text in PRIVACY_POLICY_SECTIONS:
            content_layout.addWidget(label(heading, "dialogLead", True))
            content_layout.addWidget(label(text, "privacyBody", True))
        content_layout.addWidget(label(
            "Нажимая «Принять», вы разрешаете передавать аудио в Google при "
            "использовании голосового ввода.",
            "privacyBody", True,
        ))
        content_layout.addWidget(label(
            "Если вы не согласны, нажмите «Отмена» — приложение закроется. После "
            "принятия запись всё равно начинается только по нажатию кнопки микрофона.",
            "privacyBody", True,
        ))
        policy_link = label(
            f'<a href="{PRIVACY_POLICY_URL}" style="color:#d0bcba">'
            "Открыть полную Политику конфиденциальности Google</a>",
            "privacyLink",
        )
        policy_link.setOpenExternalLinks(True)
        policy_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        content_layout.addWidget(policy_link)
        scroll_area.setWidget(content)
        notice_layout.addWidget(scroll_area)
        self.root.addWidget(notice, 1)

        self.add_buttons("Отмена", "Принять (20)", ok_name="primaryButton")
        self.ok_button.setEnabled(False)
        self.cancel_button.setToolTip("Закрыть TaskFlow без принятия согласия")

        self._read_to_end = False
        self._wait_elapsed = False
        self._scroll_area = scroll_area
        scroll_area.verticalScrollBar().valueChanged.connect(self._on_policy_scrolled)
        scroll_area.verticalScrollBar().rangeChanged.connect(self._on_policy_scroll_range_changed)
        self._deadline = 0.0
        self._started = False
        self._countdown = QTimer(self)
        self._countdown.setInterval(200)
        self._countdown.timeout.connect(self._update_countdown)

    def mousePressEvent(self, event) -> None:
        self._drag = None
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        event.accept()

    def _on_policy_scroll_range_changed(self, minimum: int, maximum: int) -> None:
        value = self._scroll_area.verticalScrollBar().value()
        self._read_to_end = maximum <= 0 or value >= maximum
        self._refresh_accept_state()

    def _on_policy_scrolled(self, value: int) -> None:
        maximum = self._scroll_area.verticalScrollBar().maximum()
        if maximum > 0 and value >= maximum:
            self._read_to_end = True
        self._refresh_accept_state()

    def _refresh_accept_state(self) -> None:
        ready = self._wait_elapsed and self._read_to_end
        self.ok_button.setEnabled(ready)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._started:
            self._started = True
            self._deadline = monotonic() + self.WAIT_SECONDS
            self._update_countdown()
            self._countdown.start()

    def _update_countdown(self) -> None:
        remaining = max(0, ceil(self._deadline - monotonic()))
        if remaining:
            self.ok_button.setText(f"Принять ({remaining})")
            self._refresh_accept_state()
            return
        self._countdown.stop()
        self._wait_elapsed = True
        self.ok_button.setText("Принять")
        self._refresh_accept_state()


class AboutDialog(BaseDialog):
    """Application information and the same privacy policy shown at first run."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, "О программе", 820)
        intro = QWidget()
        intro_layout = QHBoxLayout(intro)
        intro_layout.setContentsMargins(0, 0, 0, 0)
        intro_layout.setSpacing(14)
        app_icon = QLabel()
        if parent is not None and not parent.windowIcon().isNull():
            app_icon.setPixmap(parent.windowIcon().pixmap(72, 72))
            app_icon.setFixedSize(72, 72)
        intro_layout.addWidget(app_icon, 0, Qt.AlignmentFlag.AlignTop)
        intro_text = QVBoxLayout()
        intro_text.addWidget(label("TaskFlow", "dialogLead"))
        intro_text.addWidget(label("Система управления проектами и задачами", "muted", True))
        intro_layout.addLayout(intro_text, 1)
        self.root.addWidget(intro)
        self.root.addWidget(label(
            "TaskFlow использует базу данных PostgreSQL. База данных хранится локально на этом компьютере.",
            "body", True,
        ))
        self.root.addWidget(label(
            "Голосовой ввод отправляет аудиозапись в Google только после нажатия кнопки микрофона.",
            "body", True,
        ))
        self.root.addWidget(label("Политика конфиденциальности", "dialogLead"))

        scroll_area = QScrollArea()
        scroll_area.setObjectName("privacyTextScroll")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_area.setMinimumHeight(320)
        scroll_area.setMaximumHeight(440)
        content = QWidget()
        content.setObjectName("privacyTextContents")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(14, 12, 14, 12)
        content_layout.setSpacing(12)
        for heading, text in PRIVACY_POLICY_SECTIONS:
            content_layout.addWidget(label(heading, "dialogLead", True))
            content_layout.addWidget(label(text, "privacyBody", True))
        policy_link = label(
            f'<a href="{PRIVACY_POLICY_URL}" style="color:#d0bcba">'
            "Полная Политика конфиденциальности Google</a>",
            "privacyLink",
        )
        policy_link.setOpenExternalLinks(True)
        policy_link.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        content_layout.addWidget(policy_link)
        scroll_area.setWidget(content)
        self.root.addWidget(scroll_area, 1)

        self.root.addWidget(label("Разработчики: Попилов Д. Е., Зубков В. С.", "muted", True))
        self.root.addWidget(label("Версия: 0.0.1", "muted"))
        self.add_buttons(cancel="", ok="Закрыть")


def text_area(placeholder: str, height: int) -> QPlainTextEdit:
    edit = QPlainTextEdit()
    edit.setPlaceholderText(placeholder)
    edit.setFixedHeight(height)
    return edit


class ProjectDialog(BaseDialog):
    def __init__(self, parent: QWidget | None = None, project: str | None = None, description: str = "") -> None:
        super().__init__(parent, "Изменить проект" if project else "Новый проект")
        self.root.addWidget(label("Объедините связанные задачи в одном проекте.", "muted"))
        self.root.addSpacing(10)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Например, Дипломный проект")
        self.description = text_area("Коротко опишите проект…", 90)
        self.name.setText(project or "")
        self.description.setPlainText(description)
        self.root.addWidget(label("Название *"))
        self.root.addWidget(self.name)
        self.root.addSpacing(10)
        self.root.addWidget(label("Описание"))
        self.root.addWidget(self.description)
        self.add_buttons()


class DatabaseSetupDialog(QDialog):
    """Connection form shown when TaskFlow cannot reach its PostgreSQL server."""
    def __init__(self, settings, error: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Подключение к PostgreSQL")
        layout = QVBoxLayout(self)
        layout.addWidget(label("Укажите параметры установленного сервера PostgreSQL.", "body", True))
        if error:
            note = label(error, "error", True)
            layout.addWidget(note)
        form = QFormLayout()
        self.host = QLineEdit(settings.host)
        self.port = QLineEdit(str(settings.port))
        self.dbname = QLineEdit(settings.dbname)
        self.user = QLineEdit(settings.user)
        self.password = QLineEdit(settings.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for caption, widget in (("Сервер", self.host), ("Порт", self.port), ("База данных", self.dbname),
                                ("Пользователь", self.user), ("Пароль", self.password)):
            form.addRow(caption, widget)
        layout.addLayout(form)
        layout.addWidget(label("Для автоматического создания базы у пользователя должны быть права CREATEDB.", "muted", True))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Save)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class WorkspaceDialog(BaseDialog):
    def __init__(self, name: str, avatar: bytes | None, parent: QWidget | None = None) -> None:
        super().__init__(parent, "Настройки рабочего пространства", 520)
        self._avatar = avatar
        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 10)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        self.name = QLineEdit(name)
        form.addRow("Название", self.name)
        self.root.addLayout(form)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        self.preview = QLabel()
        self.preview.setFixedSize(64, 64)
        self.preview.setObjectName("avatar")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._show_avatar()
        choose = QPushButton("Выбрать изображение…")
        choose.clicked.connect(self._choose_image)
        row.addWidget(self.preview)
        row.addWidget(choose)
        self.root.addLayout(row)
        self.root.addWidget(label("Поддерживаются изображения PNG, JPG, BMP и GIF.", "muted", True))
        self.add_buttons(cancel="Отмена", ok="Сохранить", ok_name="primaryButton")

    def _show_avatar(self) -> None:
        pixmap = QPixmap()
        if self._avatar:
            pixmap.loadFromData(QByteArray(self._avatar))
        if pixmap.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText("TF")
        else:
            self.preview.setText("")
            self.preview.setPixmap(pixmap.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                Qt.TransformationMode.SmoothTransformation))

    def _choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите изображение", "",
            "Изображения (*.png *.jpg *.jpeg *.bmp *.gif)")
        if path:
            pixmap = QPixmap(path)
            if pixmap.isNull():
                return
            from pathlib import Path
            self._avatar = Path(path).read_bytes()
            self._show_avatar()

    @property
    def avatar(self) -> bytes | None:
        return self._avatar


class TaskDialog(BaseDialog):
    def __init__(self, parent: QWidget | None = None, title: str = "Новая задача",
                 tags: list[str] | None = None) -> None:
        super().__init__(parent, title, 640)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Например, подготовить отчёт по ЛР2")
        self.title_mic = QToolButton()
        self.title_mic.setObjectName("micButton")
        self.title_mic.setIcon(glyph_icon(MIC, "#ad9691", 17))
        self.title_mic.setIconSize(QSize(17, 17))
        self.title_hint = label("", "hint")
        self.title_hint.hide()
        self.description = text_area("Добавьте детали задачи…", 76)
        self.description_mic = QToolButton()
        self.description_mic.setObjectName("micButton")
        self.description_mic.setIcon(glyph_icon(MIC, "#ad9691", 18))
        self.description_mic.setIconSize(QSize(18, 18))

        self.project = QComboBox()
        self.due = QDateEdit(calendarPopup=True)
        self.due.setDisplayFormat("dd.MM.yyyy")
        self.due.setDate(QDate.currentDate())
        self.due_enabled = QCheckBox("Указать срок")
        self.due_enabled.setChecked(False)
        self.due.setEnabled(False)
        self.due_enabled.toggled.connect(self.due.setEnabled)
        # Иконка календаря поверх правого края поля «Срок», левее стрелки списка
        due_corner = QHBoxLayout(self.due)
        due_corner.setContentsMargins(0, 0, 30, 0)
        due_icon = QLabel()
        due_icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        due_icon.setStyleSheet("background:transparent;")
        due_icon.setPixmap(glyph_icon(CALENDAR, "#ad9691", 18).pixmap(18, 18))
        due_corner.addWidget(due_icon, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.priority = QComboBox()
        self.priority.addItems(PRIORITIES)
        self.priority.setCurrentText("Средний")
        self.status = QComboBox()
        self.status.addItems(STATUSES)

        self.root.addWidget(label("Название *"))
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self.title_edit, 1)
        title_row.addWidget(self.title_mic)
        self.root.addLayout(title_row)
        self.root.addWidget(self.title_hint)
        self.root.addSpacing(8)
        self.root.addWidget(label("Описание"))
        description_row = QHBoxLayout()
        description_row.setSpacing(8)
        description_row.addWidget(self.description, 1)
        description_row.addWidget(self.description_mic, 0, Qt.AlignmentFlag.AlignVCenter)
        self.root.addLayout(description_row)
        self.root.addSpacing(8)

        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for col, (caption, widget) in enumerate((("Проект *", self.project), ("Срок", self.due_enabled))):
            grid.addWidget(label(caption), 0, col)
            grid.addWidget(widget, 1, col)
        grid.addWidget(self.due, 2, 1)
        grid.setRowMinimumHeight(2, 8)
        for col, (caption, widget) in enumerate((("Приоритет", self.priority), ("Статус", self.status))):
            grid.addWidget(label(caption), 3, col)
            grid.addWidget(widget, 4, col)
        self.root.addLayout(grid)
        self.root.addSpacing(8)

        self.root.addWidget(label("Метки"))
        chips = QGridLayout()
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(8)
        chips.setColumnStretch(0, 1)
        chips.setColumnStretch(1, 1)
        self.tag_boxes: list[QCheckBox] = []
        for index, tag in enumerate(tags or DEFAULT_TAGS):
            box = TagChipCheckBox(tag)
            box.setObjectName("tagChip")
            box.setProperty("tagName", tag)
            box.setIconSize(QSize(16, 16))
            box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            box.setCursor(Qt.CursorShape.PointingHandCursor)
            box.toggled.connect(lambda checked, item=box: item.setIcon(
                glyph_icon("circle-check.svg", "#ffffff", 16) if checked else QIcon()))
            self.tag_boxes.append(box)
            chips.addWidget(box, index // 2, index % 2)
        self.root.addLayout(chips)

        self.voice_hint = QWidget()
        hint_row = QHBoxLayout(self.voice_hint)
        hint_row.setContentsMargins(0, 0, 0, 0)
        hint_row.setSpacing(8)
        hint_icon = QLabel()  # зелёная галочка — текст распознан
        hint_icon.setPixmap(glyph_icon(CHECK, "#5fae7a", 16).pixmap(16, 16))
        hint_text = label("Текст распознан и добавлен в поле «Название»", "success")
        hint_row.addWidget(hint_icon)
        hint_row.addWidget(hint_text)
        hint_row.addStretch()
        self.voice_hint.hide()
        self.root.addSpacing(6)
        self.root.addWidget(self.voice_hint)
        self.add_buttons(note="* Обязательные поля")

    def set_task(self, task) -> None:
        self.title_edit.setText(task.title)
        self.description.setPlainText(task.description)
        self.project.setCurrentText(task.project)
        if task.due_date:
            self.due_enabled.setChecked(True)
            self.due.setDate(QDate(task.due_date.year, task.due_date.month, task.due_date.day))
        self.priority.setCurrentText(task.priority)
        self.status.setCurrentText(task.status)
        for box in self.tag_boxes:
            box.setChecked(box.property("tagName") in task.tags)

    def set_title_state(self, state: str = "", text: str = "") -> None:
        """state: "" — обычное, "error" — ошибка, "voice" — текст из голосового ввода."""
        self.title_edit.setProperty("state", state)
        self.title_edit.style().unpolish(self.title_edit)
        self.title_edit.style().polish(self.title_edit)
        self.title_hint.setProperty("class", "error" if state == "error" else "hint")
        self.title_hint.style().polish(self.title_hint)
        self.title_hint.setText(text)
        self.title_hint.setVisible(bool(text))
        self.voice_hint.setVisible(state == "voice")


class TaskDetailsDialog(QDialog):
    """Large in-app, read-only view of a task and its complete description."""

    def __init__(self, task, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("taskDetailsDialog")
        self.setWindowTitle(task.title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        parent_width = parent.width() if parent is not None else 1200
        parent_height = parent.height() if parent is not None else 850
        width = max(560, min(1000, int(parent_width * 0.78)))
        height = max(440, min(780, int(parent_height * 0.82)))
        self.setMinimumSize(min(560, width), min(440, height))
        self.resize(width, height)
        if parent is not None:
            self.move(parent.frameGeometry().center() - self.rect().center())
        self.setStyleSheet("""
            QDialog#taskDetailsDialog { background:#211012; color:#eee3df; }
            QFrame#detailsHeader { background:#35191c; border-bottom:1px solid #573033; }
            QLabel#detailsTitle { color:#f4ebe8; font-size:22px; font-weight:700; }
            QLabel.detailsMeta { color:#c2aaa5; font-size:15px; }
            QLabel#detailsDescriptionTitle { color:#f4ebe8; font-size:18px; font-weight:700; }
            QPlainTextEdit#detailsDescription { background:#170c0d; color:#eee3df; border:1px solid #4a272a;
                border-radius:10px; padding:18px; font-size:17px; }
            QToolButton#detailsClose { background:transparent; color:#ad9691; border:0; padding:8px; font-size:20px; }
            QToolButton#detailsClose:hover { background:#762333; border-radius:7px; color:#ffffff; }
        """)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QFrame()
        header.setObjectName("detailsHeader")
        header_row = QHBoxLayout(header)
        header_row.setContentsMargins(28, 18, 20, 18)
        title = QLabel(task.title)
        title.setObjectName("detailsTitle")
        title.setWordWrap(True)
        header_row.addWidget(title, 1)
        close = QToolButton()
        close.setObjectName("detailsClose")
        close.setText("×")
        close.setToolTip("Закрыть")
        close.clicked.connect(self.reject)
        header_row.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        root.addWidget(header)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(48, 32, 48, 40)
        body_layout.setSpacing(18)
        meta = QLabel(
            f"Проект: {task.project}    ·    Статус: {task.status}    ·    "
            f"Приоритет: {task.priority}    ·    Срок: {task.due_date.strftime('%d.%m.%Y') if task.due_date else 'не указан'}"
        )
        meta.setProperty("class", "detailsMeta")
        meta.setObjectName("detailsMeta")
        meta.setWordWrap(True)
        body_layout.addWidget(meta)
        tags = QLabel("Метки: " + (" · ".join(task.tags) if task.tags else "нет"))
        tags.setObjectName("detailsMeta")
        tags.setWordWrap(True)
        body_layout.addWidget(tags)
        description_title = QLabel("Описание")
        description_title.setObjectName("detailsDescriptionTitle")
        body_layout.addWidget(description_title)
        description = QPlainTextEdit()
        description.setObjectName("detailsDescription")
        description.setReadOnly(True)
        description.setPlainText(task.description.strip() or "Для этой задачи описание не добавлено.")
        description.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        body_layout.addWidget(description, 1)
        root.addWidget(body, 1)


class TagsDialog(BaseDialog):
    def __init__(self, tags: list[str], parent: QWidget | None = None,
                 counts: dict[str, int] | None = None) -> None:
        super().__init__(parent, "Управление метками", 600)
        counts = counts or {}
        self.root.addWidget(label("Метки помогают находить задачи в разных проектах.", "muted"))
        self.root.addSpacing(8)

        self.list = QTableWidget(len(tags), 2)
        self.list.setObjectName("tagsTable")
        self.list.setHorizontalHeaderLabels(["Название", "Используется"])
        self.list.horizontalHeaderItem(0).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.list.horizontalHeaderItem(1).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.list.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.list.verticalHeader().hide()
        self.list.verticalHeader().setDefaultSectionSize(42)
        self.list.setShowGrid(False)
        self.list.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for row, tag in enumerate(tags):
            color = TAG_COLORS.get(tag, "#ad9691")
            self.list.setItem(row, 0, QTableWidgetItem(""))
            name = QLabel(f"<span style='color:{color}'>●</span>&nbsp;&nbsp;{tag}")
            name.setContentsMargins(12, 0, 0, 0)
            self.list.setCellWidget(row, 0, name)
            used = QTableWidgetItem(plural(counts.get(tag, 0), ("задача", "задачи", "задач")))
            used.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.list.setItem(row, 1, used)
        self.list.setFixedHeight(44 + 42 * max(len(tags), 1))
        self.root.addWidget(self.list)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        rename = QPushButton("Переименовать")
        rename.setIcon(glyph_icon(EDIT))
        remove = QPushButton("Удалить")
        remove.setIcon(glyph_icon(DELETE))
        actions.addWidget(rename)
        actions.addWidget(remove)
        actions.addStretch()
        self.root.addSpacing(8)
        self.root.addLayout(actions)

        self.root.addSpacing(10)
        self.root.addWidget(label("Название новой метки"))
        add_row = QHBoxLayout()
        add_row.setSpacing(10)
        new_tag = QLineEdit()
        new_tag.setPlaceholderText("Например, Экзамены")
        add = QPushButton("Добавить")
        add.setObjectName("primaryButton")
        add.setIcon(glyph_icon(ADD, "#ffffff"))
        add_row.addWidget(new_tag, 1)
        add_row.addWidget(add)
        self.root.addLayout(add_row)

        self.summary = label("", "muted")
        self.root.addSpacing(14)
        footer = QHBoxLayout()
        footer.addWidget(self.summary)
        footer.addStretch()
        close = QPushButton("Закрыть")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        self.root.addLayout(footer)

        self._tags = tags
        self.new_tag = new_tag
        self.add_button = add
        self.rename_button = rename
        self.delete_button = remove
        self.list.currentCellChanged.connect(lambda row, *_: self._update_summary(row))
        if tags:
            self.list.selectRow(0)
        self._update_summary(self.list.currentRow())

    def _update_summary(self, row: int) -> None:
        text = plural(len(self._tags), ("метка", "метки", "меток"))
        if 0 <= row < len(self._tags):
            text += f" · выбрана «{self._tags[row]}»"
        self.summary.setText(text)

    def replace_tags(self, tags: list[str], counts: dict[str, int] | None = None) -> None:
        self._tags = list(tags)
        counts = counts or {}
        self.list.setRowCount(len(tags))
        for row, tag in enumerate(tags):
            self.list.setItem(row, 0, QTableWidgetItem(""))
            name = QLabel(f"<span style='color:{TAG_COLORS.get(tag, '#ad9691')}'>●</span>&nbsp;&nbsp;{tag}")
            name.setContentsMargins(12, 0, 0, 0)
            self.list.setCellWidget(row, 0, name)
            used = QTableWidgetItem(plural(counts.get(tag, 0), ("задача", "задачи", "задач")))
            used.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.list.setItem(row, 1, used)
        self.list.setFixedHeight(44 + 42 * max(len(tags), 1))
        if tags:
            self.list.selectRow(0)
        self._update_summary(self.list.currentRow())


class ConfirmDeleteDialog(BaseDialog):
    def __init__(self, task_title: str, parent: QWidget | None = None, project: str | None = None) -> None:
        super().__init__(parent, "Удалить задачу?", 560)
        where = f" из проекта «{project}»" if project else ""
        self.add_message(DELETE, "#e0625a", f"«{task_title}»",
                         f"Задача будет удалена{where}. Это действие нельзя отменить.")
        self.add_buttons("Отмена", "Удалить", ok_name="dangerButton")


class VoiceActivityIndicator(QWidget):
    """Compact sound wave whose height follows the live microphone level."""

    _PROFILE = (0.34, 0.58, 0.42, 0.78, 0.52, 0.91, 0.63, 0.43, 0.74, 0.5,
                0.86, 0.56, 0.38, 0.71, 0.96, 0.62, 0.4, 0.77, 0.54, 0.88,
                0.48, 0.68, 0.37, 0.82, 0.57)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self._speaking = False
        self.setMinimumWidth(150)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_activity(self, level: int, speaking: bool) -> None:
        self._level = max(0.0, min(100.0, float(level)))
        self._speaking = speaking
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bar_width = 3
        gap = 4
        total_width = len(self._PROFILE) * (bar_width + gap) - gap
        start_x = max(0, (self.width() - total_width) // 2)
        center_y = self.height() / 2
        peak_height = 3 + self._level * 0.19
        color = QColor("#ed7b70" if self._speaking else "#704044")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        for index, multiplier in enumerate(self._PROFILE):
            height = 3 + (peak_height - 3) * multiplier
            rect = QRectF(start_x + index * (bar_width + gap), center_y - height / 2,
                          bar_width, height)
            painter.drawRoundedRect(rect, bar_width / 2, bar_width / 2)


class VoiceDialog(BaseDialog):
    """Состояния: record, text, mic_error, speech_error."""

    ERRORS = {
        "mic_error": (MIC_OFF, "Микрофон недоступен. Проверьте подключение",
                      "Подключите микрофон и разрешите доступ к нему в настройках системы."),
        "speech_error": (WARNING, "Речь не распознана. Повторите попытку",
                         "Говорите ближе к микрофону и постарайтесь уменьшить фоновый шум."),
    }

    def __init__(self, state: str = "record", parent: QWidget | None = None) -> None:
        if state == "record":
            super().__init__(parent, "Идёт запись…", 330, header=False)
            self.setObjectName("voiceCard")
            self._elapsed = 0
            top = QHBoxLayout()
            top.setSpacing(14)
            top.addWidget(icon_box(MIC, "#ffffff", "iconBoxRec"))
            texts = QVBoxLayout()
            texts.setSpacing(2)
            texts.addWidget(label("Идёт запись…", "dialogTitle"))
            self.record_timer_label = label("● 00:00", "recTimer")
            self.record_timer_label.setObjectName("recordingIndicator")
            texts.addWidget(self.record_timer_label)
            self._processing = False
            top.addLayout(texts, 1)
            self.close_button = QToolButton()
            self.close_button.setObjectName("closeButton")
            self.close_button.setIcon(glyph_icon(CLOSE, "#ad9691", 16))
            self.close_button.setToolTip("Отменить голосовой ввод")
            self.close_button.clicked.connect(self.reject)
            top.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
            self.root.addLayout(top)
            activity_row = QHBoxLayout()
            activity_row.setSpacing(10)
            self.activity_indicator = VoiceActivityIndicator()
            self.activity_label = label("Ожидаю речь…", "muted")
            activity_row.addWidget(self.activity_indicator, 1)
            activity_row.addWidget(self.activity_label)
            self.root.addLayout(activity_row)
            self.root.addSpacing(6)
            self.root.addWidget(label("Говорите чётко. Текст появится в поле «Название» после остановки записи.", "body", True))
            self.add_buttons("Отмена", "Остановить", ok_icon=glyph_icon(STOP, "#ffffff"), accept_on_ok=False)
            self.root.addSpacing(6)
            self.root.addWidget(label("Микрофон по умолчанию · Русский", "muted"))
            self._record_clock = QTimer(self)
            self._record_clock.timeout.connect(self._tick)
            self._record_clock.start(1000)
        elif state == "text":
            super().__init__(parent, "Голосовой ввод", 540)
            self.add_message(CHECK, "#5fae7a", "Текст распознан",
                             "Проверьте и при необходимости исправьте текст в поле «Название».")
            self.add_buttons("Отмена", "Создать задачу")
        else:
            super().__init__(parent, "Ошибка голосового ввода", 540)
            glyph, lead, text = self.ERRORS[state]
            self.add_message(glyph, "#e0625a", lead, text)
            self.add_buttons("Ввести вручную", "Повторить", ok_icon=glyph_icon(REFRESH, "#ffffff"))

    def _tick(self) -> None:
        self._elapsed += 1
        minutes, seconds = divmod(self._elapsed, 60)
        self.record_timer_label.setText(f"● {minutes:02d}:{seconds:02d}")

    def update_activity(self, level: int, speaking: bool) -> None:
        if self._processing:
            return
        self.activity_indicator.set_activity(level, speaking)
        activity_class = "voiceSpeaking" if speaking else "muted"
        activity_text = "Говорите" if speaking else "Ожидаю речь…"
        if self.activity_label.text() != activity_text:
            self.activity_label.setText(activity_text)
            self.activity_label.setProperty("class", activity_class)
            self.activity_label.style().unpolish(self.activity_label)
            self.activity_label.style().polish(self.activity_label)

    def set_processing(self) -> None:
        self._processing = True
        self._record_clock.stop()
        self.record_timer_label.setText("Распознаю запись…")
        self.record_timer_label.setProperty("class", "hint")
        self.record_timer_label.style().unpolish(self.record_timer_label)
        self.record_timer_label.style().polish(self.record_timer_label)
        self.activity_indicator.hide()
        self.activity_label.hide()
        self.ok_button.setEnabled(False)
        self.cancel_button.setText("Отмена")


class ValidationDialog(BaseDialog):
    def __init__(self, message: str = "Заполните обязательные поля.", parent: QWidget | None = None) -> None:
        super().__init__(parent, "Проверьте данные", 500)
        self.add_message(WARNING, "#e0625a", message, "Обязательные поля отмечены звёздочкой *.")
        self.add_buttons("", "Понятно")
