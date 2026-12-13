"""Цветовая тема приложения по приложенному макету."""

from pathlib import Path

CHECK_ICON_PATH = (Path(__file__).resolve().parent.parent / "icons" / "circle-check.svg").as_posix()

APP_STYLE = """
QWidget { font-family: "Nunito"; font-size: 15px; }
QMainWindow, QWidget#central { background: #1b0f10; color: #eee3df; }
QMenuBar { background: #140b0c; color: #eee3df; padding: 6px 8px; border-bottom: 1px solid #3a1d20; }
QMenuBar::item { padding: 6px 14px; margin: 1px 3px; background: transparent; border-radius: 8px; }
QMenuBar::item:selected { background: #301719; border-radius: 8px; }
QMenu { background: #301719; }
QMenu { color: #eee3df; border: 1px solid #573033; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 24px; margin: 2px 3px; border-radius: 6px; }
QMenu::item:selected { background: #762333; }
QMenu#avatarMenu { min-width: 230px; }
QMenu#avatarMenu::item { padding: 9px 16px; margin: 2px; border-radius: 7px; }
QFrame#sidebar { background: #241112; border-right: 1px solid #3a1d20; }
QLabel#avatar { background: #762333; border-radius: 8px; font-size: 15px; font-weight: 700; color: #fff; }
QToolButton#profileEdit { background: transparent; border: 0; padding: 5px; }
QToolButton#profileEdit:hover { background: #3c1d20; }
QToolButton#sidebarToggle { background: transparent; border: 1px solid #4a272a; padding: 2px; border-radius: 8px; }
QToolButton#sidebarToggle:hover { background: #3c1d20; border-color: #8f3445; }
QToolButton#projectSort { background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 0; font-size: 18px; font-weight: 700; color: #ad9691; }
QToolButton#projectSort:hover { background: #3c1d20; border-color: #573033; color: #eee3df; }
QFrame#mainPanel { background: #1b0f10; }
QLabel { color: #eee3df; }
QLabel[class="muted"] { color: #ad9691; }
QLabel[class="pageTitle"] { font-size: 26px; font-weight: 700; }
QLabel[class="navCount"] { color: #ad9691; }
QLabel[class="sectionTitle"] { color: #ad9691; font-size: 12px; font-weight: 700; }
QLabel[class="metricValue"] { font-size: 28px; font-weight: 700; }
QLabel[class="metricCaption"] { color: #ad9691; font-size: 16px; }
QLabel[class="metricCaption"] { font-weight: 700; }
QFrame#metricsPanel { background: transparent; border: 0; }
QFrame#metricCell { background: #2b1618; border: 1px solid #4a272a; border-radius: 10px; }
QFrame#tablePanel { background: #241213; border: 1px solid #4a272a; border-radius: 12px; }
QWidget#kanbanContainer, QWidget#kanbanCards { background: transparent; }
QFrame#kanbanColumn { background: #381a1e; border: 1px solid #4a272a; border-radius: 12px; }
QFrame#kanbanColumnHeader { background: #762333; border-top-left-radius: 11px; border-top-right-radius: 11px; }
QFrame#tableFooter { background: transparent; border: 0; border-top: 1px solid #3a1d20; }
QPushButton, QToolButton { color: #eadeda; background: #2a1416; border: 1px solid #573033; border-radius: 8px; padding: 8px 12px; }
QPushButton:hover, QToolButton:hover { background: #462023; }
QPushButton:pressed, QToolButton:checked { background: #762333; border-color: #8f3445; }
QPushButton#segLeft, QPushButton#segRight { background: #211012; padding: 8px 16px; }
QPushButton#segLeft { border-top-right-radius: 0; border-bottom-right-radius: 0; border-right: 0; }
QPushButton#segRight { border-top-left-radius: 0; border-bottom-left-radius: 0; }
QPushButton#segLeft:checked, QPushButton#segRight:checked { background: #762333; border-color: #762333; color: #fff; }
QPushButton#newProject { background: transparent; padding: 10px; font-size: 15px; border-radius: 8px; }
QPushButton#newProject[collapsed="true"] { padding: 8px 0; font-size: 19px; }
QPushButton#primaryButton { background: #762333; border-color: #8f3445; }
QPushButton#primaryButton:hover { background: #8a2c3f; }
QPushButton#primaryButton:disabled { color: #ad9691; background: #3c2023; border-color: #573033; }
QPushButton#navButton { text-align: left; padding: 0; border-color: transparent; background: transparent; font-size: 16px; }
QPushButton#navButton:hover { background: #3c1d20; }
QPushButton#navButton:checked { background: #762333; border-color: #762333; }
QLineEdit, QComboBox { color: #eee3df; background: #211012; border: 1px solid #573033; border-radius: 8px; padding: 9px 11px; min-height: 20px; }
QLineEdit:focus, QComboBox:focus { border-color: #ffffff; }
QComboBox::drop-down { border: 0; width: 28px; }
QComboBox QAbstractItemView { background: #2a1416; color: #eee3df; selection-background-color: #762333; }
QTableWidget { background: #241213; alternate-background-color: #241213; color: #eee3df; border: 0; border-radius: 8px; selection-background-color: #3f1f1a; selection-color: #fff; font-size: 15px; }
QHeaderView::section { background: #381a1e; color: #ad9691; border: 0; border-bottom: 1px solid #4a272a; padding: 12px 10px; font-family: "Nunito"; font-weight: 600; }
QHeaderView::section:first { border-top-left-radius: 9px; border-bottom-left-radius: 9px; }
QHeaderView::section:last { border-top-right-radius: 9px; border-bottom-right-radius: 9px; }
QHeaderView::section:only-one { border-radius: 9px; }
QTableWidget::item { padding: 8px 10px; border-bottom: 1px solid #3a1d20; }
QTableWidget::item:selected { background: #3f1f1a; }
QTableWidget::indicator { width: 18px; height: 18px; margin-right: 8px; border: 2px solid #ad9691; border-radius: 4px; background: transparent; }
QTableWidget::indicator:checked { background: #5fae7a; border-color: #5fae7a; image: url("__CHECK_ICON_PATH__"); }
QScrollArea { border: 0; background: transparent; }
QScrollArea#projectScroll { background: transparent; }
QWidget#projectList { background: transparent; }
QScrollBar:vertical { background: transparent; width: 14px; margin: 4px 1px; border: 0; border-radius: 7px; }
QScrollBar::handle:vertical { background: #704044; min-height: 30px; margin: 1px 2px; border: 0; border-radius: 6px; }
QScrollBar::handle:vertical:hover { background: #9a5660; }
QScrollBar#projectListScrollBar:vertical { background: #171719; width: 18px; margin: 0; border: 0; }
QScrollBar#projectListScrollBar::handle:vertical { background: #a2a3a6; min-height: 22px; margin: 1px 4px; border: 0; border-radius: 6px; }
QScrollBar#projectListScrollBar::handle:vertical:hover { background: #c1c2c5; }
QScrollBar#projectListScrollBar::sub-line:vertical, QScrollBar#projectListScrollBar::add-line:vertical { height: 10px; subcontrol-origin: margin; border: 0; background: #171719; }
QScrollBar#projectListScrollBar::sub-line:vertical { subcontrol-position: top; }
QScrollBar#projectListScrollBar::add-line:vertical { subcontrol-position: bottom; }
QScrollBar#projectListScrollBar::up-arrow:vertical { width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent; border-bottom: 5px solid #626367; }
QScrollBar#projectListScrollBar::down-arrow:vertical { width: 0; height: 0; border-left: 4px solid transparent; border-right: 4px solid transparent; border-top: 5px solid #626367; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 1px 4px; border: 0; border-radius: 6px; }
QScrollBar::handle:horizontal { background: #573033; min-width: 30px; margin: 2px 1px; border: 0; border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { color: #ad9691; background: #140b0c; border-top: 1px solid #3a1d20; }
QStatusBar::item { border: 0; }
QProgressBar { background: #462023; border: 0; border-radius: 7px; min-height: 8px; max-height: 8px; text-align: center; }
QProgressBar::chunk { background: #ad542d; border-radius: 7px; }
QDialog, QMessageBox, QInputDialog { background: #2a1416; color: #eee3df; }
QDialog#card { background: #2a1517; border: 1px solid #5a2d31; border-radius: 12px; }
QDialog#voiceCard { background: #2a1517; border: 1px solid #ad542d; border-radius: 12px; }
QFrame#dialogHeader { background: #381a1e; border-bottom: 1px solid #4a272a; }
QDialog#card QFrame#dialogHeader { border-top-left-radius: 11px; border-top-right-radius: 11px; }
QDialog#card QWidget#dialogBody { background: #2a1517; border-bottom-left-radius: 11px; border-bottom-right-radius: 11px; }
QDialog#voiceCard QWidget#dialogBody { background: #2a1517; border-radius: 11px; }
QFrame#privacyNotice { background: #211012; border: 1px solid #573033; border-radius: 9px; }
QScrollArea#privacyTextScroll, QWidget#privacyTextContents { background: transparent; border: 0; }
QLabel[class="dialogTitle"] { font-size: 19px; font-weight: 700; color: #f4ebe8; }
QLabel[class="dialogLead"] { font-size: 16px; font-weight: 700; color: #f4ebe8; }
QLabel[class="privacyBody"] { color: #e2d5d1; font-size: 16px; }
QLabel[class="privacyLink"] { color: #d0bcba; }
QLabel[class="fieldLabel"] { color: #e2d5d1; font-size: 14px; }
QLabel[class="body"] { color: #e2d5d1; }
QLabel[class="hint"] { color: #e08a4a; }
QLabel[class="error"] { color: #e0625a; }
QLabel[class="success"] { color: #7cc08f; }
QLabel[class="recTimer"] { color: #e08a4a; }
QLabel[class="iconBox"] { background: #4a1f26; border-radius: 8px; }
QLabel[class="iconBoxRec"] { background: #b9562a; border-radius: 8px; }
QToolButton#closeButton, QToolButton#fieldIcon { background: transparent; border: 0; padding: 4px; }
QToolButton#closeButton:hover { background: #4a2427; }
QToolButton#micButton { background: #211012; border: 1px solid #573033; border-radius: 8px; padding: 6px; }
QToolButton#micButton:hover { background: #3c1d20; border-color: #a84758; }
QToolButton#micButton:pressed { background: #762333; border-color: #ed5265; }
QPlainTextEdit, QDateEdit { color: #eee3df; background: #170c0d; border: 1px solid #4f2a2d; border-radius: 8px; padding: 9px 11px; }
QDialog QLineEdit, QDialog QComboBox { background: #170c0d; border-color: #4f2a2d; }
QDialog QLineEdit:focus, QDialog QComboBox:focus, QPlainTextEdit:focus, QDateEdit:focus, QLineEdit[state="voice"] { border-color: #ffffff; }
QLineEdit[state="error"] { border-color: #d9534a; }
QDateEdit::drop-down { border: 0; width: 28px; }
QDialog QPushButton { padding: 9px 18px; font-size: 15px; }
QPushButton#dangerButton { background: #4a1c22; color: #ff8a80; border: 1px solid #d9534a; }
QPushButton#dangerButton:hover { background: #5e222a; }
QCheckBox#tagChip { color: #eee3df; background: #211012; border: 1px solid #4f2a2d; border-radius: 7px; padding: 7px 11px; spacing: 0px; }
QCheckBox#tagChip:checked { color: #ffffff; background: #a92336; border-color: #ed5265; }
QCheckBox#tagChip::indicator { width: 0px; height: 0px; border: 0; }
QCheckBox#tagChip::indicator:checked { width: 0px; height: 0px; border: 0; background: transparent; }
QLabel[class="voiceSpeaking"] { color: #ed7b70; font-weight: 700; }
QTableWidget#tagsTable { background: #170c0d; border: 1px solid #4a272a; border-radius: 8px; font-size: 15px; }
QTableWidget#tagsTable::item { padding: 0 14px; }
QTableWidget#tagsTable::item:selected { background: #3f1f1a; }
""".replace("__CHECK_ICON_PATH__", CHECK_ICON_PATH)
