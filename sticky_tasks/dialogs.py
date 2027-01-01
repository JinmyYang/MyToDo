"""提示弹窗统一入口。

所有 QMessageBox 统一使用与设置/历史窗口一致的深色卡片样式和 Windows 深色标题栏,
既不出现浅色文字落在系统浅灰底上的低对比问题,也不再随父窗口局部 QSS 东拼西凑。
"""

from PySide6.QtWidgets import QMessageBox

from .ui_chrome import apply_window_chrome

_MESSAGE_QSS = (
    "QMessageBox { background: #23242b; }"
    "QLabel { color: #e6e7ef; background: transparent; font-size: 13px; }"
    "QLabel#qt_msgbox_label { font-size: 13px; }"
    "QLabel#qt_msgbox_informativelabel { color: #b8bac6; font-size: 12px; }"
    "QPushButton {"
    "  min-width: 68px; padding: 6px 14px; background: #2f303a;"
    "  border: 1px solid rgba(255,255,255,24); border-radius: 7px;"
    "  color: #e4e5ec; font-size: 12px;"
    "}"
    "QPushButton:hover { background: #3a3c48; border-color: rgba(94,160,255,120); }"
    "QPushButton:default { background: #5ea0ff; border-color: #5ea0ff; color: #ffffff; font-weight: 600; }"
    "QPushButton:default:hover { background: #6fb0ff; }"
)


def message_box(parent=None) -> QMessageBox:
    """创建统一深色样式的 QMessageBox(自定义按钮的弹窗用这个)。"""
    box = QMessageBox(parent)
    box.setStyleSheet(_MESSAGE_QSS)
    apply_window_chrome(box, caption_color="#23242b")
    return box


def warning(parent, title, text):
    box = message_box(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    return box.exec()


def critical(parent, title, text):
    box = message_box(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    box.setText(text)
    return box.exec()


def information(parent, title, text):
    box = message_box(parent)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(title)
    box.setText(text)
    return box.exec()


def question(parent, title, text, default=QMessageBox.No):
    box = message_box(parent)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle(title)
    box.setText(text)
    box.addButton(QMessageBox.Yes)
    box.addButton(QMessageBox.No)
    box.setDefaultButton(default)
    box.exec()
    return box.standardButton(box.clickedButton())


def choice(parent, title, text, accept_text, reject_text) -> bool:
    """两个带明确文字的按钮,返回是否点了"接受"那个。

    标准 Yes/No 会被翻成"是/否",对"仍要启动/退出"这种选择不够清楚。
    """
    box = message_box(parent)
    box.setIcon(QMessageBox.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    accept = box.addButton(accept_text, QMessageBox.AcceptRole)
    reject = box.addButton(reject_text, QMessageBox.RejectRole)
    box.setDefaultButton(reject)
    box.exec()
    return box.clickedButton() is accept
