"""设置窗口:外观、语言、数据管理与关于。

独立非模态窗口,不遮挡主界面;任何修改即时生效(实时预览)。
颜色使用系统选择器，字体直接在设置窗口的下拉框中选择。
"""

import shutil
import sys

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QCheckBox, QColorDialog, QComboBox, QSlider, QSpinBox, QCompleter,
    QAbstractSpinBox, QLineEdit, QMessageBox, QProgressDialog,
    QApplication, QLayout, QStyle, QStyleOptionSlider,
)
# 注:QCompleter 仅用其枚举常量配置 combo 内置补全器,不另建实例
from PySide6.QtCore import Qt, Signal, QEvent, QUrl, QThread, QTimer, QPointF, QRectF, QSize
from PySide6.QtGui import (
    QColor, QCursor, QFontDatabase, QDesktopServices, QPainter, QPen,
    QFont,
)

from . import APP_NAME, APP_VERSION
from . import app_paths
from . import auto_start
from . import dialogs
from . import updater
from .app_settings import AppSettings, MIN_BG_OPACITY
from .i18n import LANG_EN, LANG_ZH, set_language, t
from .restart import restart_app
from .ui_chrome import (
    CHROME_CARD_QSS, ChromeTitleBar, FramelessToolWindow,
    apply_window_chrome, ensure_app_chrome, make_swatch_icon, popup_list_qss,
    spin_arrow_urls,
)

ACCENT = "#5ea0ff"
WINDOW_BG = "#1f2026"

WINDOW_QSS = """
SettingsWindow {
    background: transparent;
    color: #e4e5ec;
}
QProgressDialog {
    background: #1f2026;
    color: #e4e5ec;
}
QLabel#chromeTitle {
    color: #d8d9e2;
    font-size: 13px;
    font-weight: 600;
}
QLabel {
    color: #d8d9e2;
    font-size: 12px;
    background: transparent;
}
QLabel#fieldLabel {
    color: #9fa0ad;
    font-size: 12px;
}
QLabel#fontPreview {
    color: #c4c5d0;
    background: rgba(255, 255, 255, 5);
    border: 1px solid rgba(255, 255, 255, 14);
    border-radius: 7px;
    padding: 3px 10px;
}
QLabel#versionLabel {
    color: #8f909c;
    font-size: 12px;
}
QPushButton {
    background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 8px;
    color: #dcdce6;
    padding: 6px 12px;
    font-size: 12px;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 14);
}
QPushButton#colorBtn {
    background: rgba(255, 255, 255, 7);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 8px;
    color: #e2e3ec;
    padding: 6px 10px;
    min-height: 20px;
    font-size: 12px;
    text-align: left;
}
QPushButton#colorBtn:hover {
    background: rgba(255, 255, 255, 11);
    border-color: rgba(94, 160, 255, 130);
}
QPushButton#actionBtn {
    background: rgba(255, 255, 255, 7);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 8px;
    color: #dcdce6;
    padding: 7px 14px;
    font-size: 12px;
}
QPushButton#actionBtn:hover {
    background: rgba(94, 160, 255, 22);
    border-color: rgba(94, 160, 255, 110);
    color: #ffffff;
}
QPushButton#actionBtn:pressed {
    background: rgba(94, 160, 255, 38);
}
QPushButton#actionBtn:disabled {
    background: rgba(255, 255, 255, 4);
    border-color: rgba(255, 255, 255, 12);
    color: #63646f;
}
QSlider::groove:horizontal {
    height: 4px;
    background: rgba(255, 255, 255, 22);
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #5ea0ff;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px;
    height: 16px;
    margin: -6px 0;
    background: transparent;
    border: none;
}
QSlider::sub-page:horizontal:disabled {
    background: rgba(255, 255, 255, 40);
}
QSpinBox {
    background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 8px;
    color: #e4e5ec;
    padding: 4px 24px 4px 10px;
    min-height: 20px;
    font-size: 12px;
    selection-background-color: #3d6ca8;
    selection-color: #ffffff;
}
QSpinBox:hover {
    border-color: rgba(255, 255, 255, 38);
}
QSpinBox:focus {
    border-color: rgba(94, 160, 255, 170);
}
QSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    border: none;
    background: transparent;
}
QSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    border: none;
    background: transparent;
}
QSpinBox::up-arrow, QSpinBox::down-arrow {
    width: 0px;
    height: 0px;
}
QComboBox {
    background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 8px;
    color: #e4e5ec;
    min-height: 20px;
    padding: 4px 26px 4px 10px;
    font-size: 12px;
}
QComboBox:hover {
    border-color: rgba(255, 255, 255, 40);
}
QComboBox:focus, QComboBox:on {
    border-color: rgba(94, 160, 255, 170);
}
QComboBox:disabled {
    color: #666772;
    background: rgba(255, 255, 255, 4);
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 24px;
    border: none;
    background: transparent;
}
QComboBox::down-arrow {
    width: 0px;
    height: 0px;
}
QComboBox QLineEdit {
    background: transparent;
    border: none;
    color: #e4e5ec;
    padding: 0px;
    selection-background-color: #3d6ca8;
    selection-color: #ffffff;
}
QComboBox QAbstractItemView {
    background: #272830;
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 8px;
    color: #e4e5ec;
    padding: 4px;
    outline: none;
    selection-background-color: rgba(94, 160, 255, 70);
    selection-color: #ffffff;
}
QCheckBox {
    color: #d8d9e2;
    font-size: 12px;
    background: transparent;
}
QProgressBar {
    background: rgba(255, 255, 255, 10);
    border: 1px solid rgba(255, 255, 255, 18);
    border-radius: 6px;
    height: 10px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background: #5ea0ff;
    border-radius: 5px;
}
"""

# 内置 QColorDialog(DontUseNativeDialog)是自绘控件大杂烩:
# 不能让它继承 SettingsWindow 的局部 QSS(浅字落浅底),也不能裸用系统浅灰底,
# 这里给它一套完整的独立深色样式。
COLOR_DIALOG_QSS = """
QDialog {
    background: #23242b;
    color: #e4e5ec;
}
QLabel { color: #d4d5df; background: transparent; font-size: 12px; }
QLineEdit, QSpinBox, QComboBox {
    background: #2d2e37;
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 5px;
    color: #e4e5ec;
    padding: 3px 6px;
    selection-background-color: #3d6ca8;
}
QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border;
    width: 20px;
    border: none;
    background: transparent;
}
QSpinBox::up-button { subcontrol-position: top right; }
QSpinBox::down-button { subcontrol-position: bottom right; }
QSpinBox::up-arrow, QSpinBox::down-arrow {
    width: 0px;
    height: 0px;
}
QComboBox::drop-down { width: 20px; border: none; }
QPushButton {
    background: #2e2f39;
    border: 1px solid rgba(255, 255, 255, 26);
    border-radius: 6px;
    color: #e4e5ec;
    padding: 6px 14px;
    min-width: 64px;
}
QPushButton:hover { background: #3a3c49; border-color: rgba(94, 160, 255, 140); }
QPushButton:default { background: #5ea0ff; border-color: #5ea0ff; color: #ffffff; }
"""

# 预设主题:每套包含 bg_color, text_color, font_family, font_size, bg_opacity
PRESETS = [
    {"name": "深空",   "bg": "#25262c", "text": "#e9e9ef", "font": "Segoe UI Variable", "size": 13, "opacity": 240},
    {"name": "暖夜",   "bg": "#2c2420", "text": "#f0e6dc", "font": "Microsoft YaHei UI", "size": 13, "opacity": 235},
    {"name": "森林",   "bg": "#1e2a22", "text": "#e4f0e8", "font": "Microsoft YaHei UI", "size": 13, "opacity": 238},
    {"name": "海洋",   "bg": "#1a2432", "text": "#dce8f4", "font": "Segoe UI Variable", "size": 13, "opacity": 240},
    {"name": "薰衣草", "bg": "#282430", "text": "#ece6f4", "font": "Microsoft YaHei UI", "size": 13, "opacity": 236},
    {"name": "素白",   "bg": "#f2f2f4", "text": "#2c2c32", "font": "Microsoft YaHei UI", "size": 13, "opacity": 248},
]

_PRESET_NAME_KEYS = {
    "深空": "settings.preset_deep_space",
    "暖夜": "settings.preset_warm_night",
    "森林": "settings.preset_forest",
    "海洋": "settings.preset_ocean",
    "薰衣草": "settings.preset_lavender",
    "素白": "settings.preset_snow",
}


def _preset_display_name(preset: dict) -> str:
    key = _PRESET_NAME_KEYS.get(preset.get("name"))
    return t(key) if key else str(preset.get("name", ""))


class _PresetChip(QPushButton):
    """预设色卡:圆角小卡片里画两排迷你任务行,直观展示底色+字色;选中时外套强调色细环。"""

    def __init__(self, preset=None, label="", parent=None):
        super().__init__(parent)
        self._preset = preset
        self._label = label
        self._selected = False
        self._hovered = False
        self.setFixedSize(36, 36)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)

    def set_data(self, preset=None, label=""):
        self._preset = preset
        self._label = label
        self.update()

    def set_selected(self, selected: bool):
        selected = bool(selected)
        if self._selected != selected:
            self._selected = selected
            self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._selected:
            p.setPen(QPen(QColor(ACCENT), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1, 1, 34, 34), 11, 11)

        chip = QRectF(4, 4, 28, 28)
        preset = self._preset
        bg = QColor(preset["bg"]) if preset is not None else QColor("#2b2c35")
        fg = QColor(preset["text"]) if preset is not None else QColor(190, 192, 204)
        enabled = self.isEnabled()
        if not enabled:
            bg = QColor("#272830")
            fg = QColor(130, 131, 142)
        p.setBrush(bg)
        if preset is None:
            border_col = QColor(255, 255, 255, 42 if not self._hovered else 80)
            pen = QPen(border_col, 1.2, Qt.DashLine)
        else:
            lum = 0.2126 * bg.red() + 0.7152 * bg.green() + 0.0722 * bg.blue()
            border_col = (
                QColor(0, 0, 0, 55) if lum > 128 else QColor(255, 255, 255, 42)
            )
            if self._hovered and not self._selected:
                border_col = QColor(ACCENT)
            pen = QPen(border_col, 1.2)
        p.setPen(pen)
        p.drawRoundedRect(chip, 8, 8)

        if self._label:
            font = QFont(self.font().family())
            font.setPixelSize(10)
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            p.setPen(QPen(fg))
            p.drawText(chip, Qt.AlignCenter, self._label)
        else:
            # 两排迷你任务行:圆点 + 圆角短横条
            cx, r = 11.2, 1.7
            for cy, bar_end, alpha in ((12.6, 26.5, 235), (20.0, 23.5, 165)):
                dot = QColor(fg)
                dot.setAlpha(alpha)
                p.setPen(Qt.NoPen)
                p.setBrush(dot)
                p.drawEllipse(QPointF(cx, cy), r, r)
                p.drawRoundedRect(QRectF(14.5, cy - 1.1, bar_end - 14.5, 2.2), 1.1, 1.1)
        p.end()


class _Switch(QCheckBox):
    """开关样式的勾选控件(用于开机自启),完整保留 QCheckBox 信号与行为。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(36, 20)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setMouseTracking(True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        checked = self.isChecked()
        enabled = self.isEnabled()
        if not enabled:
            track = QColor(ACCENT if checked else "#3a3b45")
            track.setAlpha(90 if checked else 60)
            knob = QColor(210, 212, 220, 130)
        elif checked:
            track = QColor("#6fb0ff") if self.underMouse() else QColor(ACCENT)
            knob = QColor("#ffffff")
        else:
            track = QColor(255, 255, 255, 46 if self.underMouse() else 30)
            knob = QColor(225, 226, 236, 220)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0.5, 1.0, 35, 18), 9, 9)
        kx = 26.5 if checked else 9.5
        p.setBrush(knob)
        p.drawEllipse(QPointF(kx, 10.0), 6.5, 6.5)
        p.end()


class _NavButton(QPushButton):
    """设置里的导航行按钮(左文字、右小箭头)。"""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setFixedHeight(36)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover = self.underMouse()
        bg = QColor(255, 255, 255, 14 if hover else 7)
        border = QColor(94, 160, 255, 110) if hover else QColor(255, 255, 255, 20)
        p.setBrush(bg)
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 8, 8)

        font = QFont(self.font().family())
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QPen(QColor("#ffffff" if hover else "#dcdce6")))
        p.drawText(
            QRectF(12, 0, self.width() - 40, self.height()),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.text(),
        )
        cx, cy = self.width() - 18.0, self.height() / 2.0
        p.setPen(QPen(QColor(ACCENT if hover else "#9a9ba8"), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - 2, cy - 3.4), QPointF(cx + 1.4, cy))
        p.drawLine(QPointF(cx + 1.4, cy), QPointF(cx - 2, cy + 3.4))
        p.end()


class _NoWheelComboBox(QComboBox):
    """禁用滚轮换字体:悬停/聚焦时滚轮一动就换字体,太容易误触。"""

    def wheelEvent(self, event):
        event.ignore()  # 交给父级(页面滚动等)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor("#7cb4ff") if (self.underMouse() or self.hasFocus()) else QColor("#9fa0ad")
        if not self.isEnabled():
            color = QColor("#5c5d68")
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx, cy = self.width() - 14.0, self.height() / 2.0
        p.drawLine(QPointF(cx - 3.4, cy - 1.4), QPointF(cx, cy + 1.8))
        p.drawLine(QPointF(cx, cy + 1.8), QPointF(cx + 3.4, cy - 1.4))
        p.end()


class _NoWheelSpinBox(QSpinBox):
    """禁用滚轮改字号,理由同上;自绘上下小箭头。"""

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor("#a8aab6") if self.isEnabled() else QColor("#5c5d68")
        pen = QPen(color, 1.3)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        cx = self.width() - 12.0
        h = self.height()
        uy = h * 0.33
        dy = h * 0.67
        p.drawLine(QPointF(cx - 3.0, uy + 1.3), QPointF(cx, uy - 1.4))
        p.drawLine(QPointF(cx, uy - 1.4), QPointF(cx + 3.0, uy + 1.3))
        p.drawLine(QPointF(cx - 3.0, dy - 1.3), QPointF(cx, dy + 1.4))
        p.drawLine(QPointF(cx, dy + 1.4), QPointF(cx + 3.0, dy - 1.3))
        p.end()


class _NoWheelSlider(QSlider):
    """禁用滚轮调透明度,理由同上;圆钮完全自绘成干净正圆(不用 QSS border+radius 画方角)。"""

    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setMouseTracking(True)

    def wheelEvent(self, event):
        event.ignore()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        hr = self.style().subControlRect(
            QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self,
        )
        cx, cy = hr.center().x() + 0.5, hr.center().y() + 0.5
        acc = QColor("#5ea0ff")
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isEnabled() and (self.underMouse() or self.isSliderDown() or self.hasFocus()):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(acc.red(), acc.green(), acc.blue(), 36))
            p.drawEllipse(QPointF(cx, cy), 10.5, 10.5)
        if self.isEnabled():
            p.setPen(QPen(acc, 2.2))
            p.setBrush(QColor("#f7f9ff"))
        else:
            p.setPen(QPen(QColor(255, 255, 255, 50), 2))
            p.setBrush(QColor("#5c5d68"))
        p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
        p.end()


def build_color_dialog_qss() -> str:
    """颜色对话框样式:深色 QSS + 自绘 PNG 上下箭头(深色底上看清微调按钮)。"""
    up_url, down_url = spin_arrow_urls()
    return (
        COLOR_DIALOG_QSS
        + f"""
QSpinBox::up-arrow {{
    image: url("{up_url}");
    width: 10px;
    height: 10px;
}}
QSpinBox::down-arrow {{
    image: url("{down_url}");
    width: 10px;
    height: 10px;
}}
"""
    )


class _CheckWorker(QThread):
    """后台查最新版本:网络慢时不能把设置窗口卡住(超时最长十几秒)。"""

    found = Signal(object)   # 有新版本,携带 info 字典
    up_to_date = Signal()
    failed = Signal(str)

    def run(self):
        try:
            info = updater.check_for_update(APP_VERSION)
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # 兜底:不让线程静默死亡
            self.failed.emit(str(exc))
        else:
            if info is None:
                self.up_to_date.emit()
            else:
                self.found.emit(info)


class _DownloadWorker(QThread):
    """后台线程下载新版本安装程序,进度/结果通过信号回传主线程。"""

    progress = Signal(int, int)   # (done, total),total 可能为 0
    finished_ok = Signal(str)     # 下载成功,携带安装程序路径
    failed = Signal(str)          # 失败原因;取消时发 __cancelled__

    def __init__(self, url, dest_path, parent=None):
        super().__init__(parent)
        self._url = url
        self._dest_path = dest_path
        self._cancelled = False
        self.ok = False

    def request_cancel(self):
        self._cancelled = True

    def run(self):
        try:
            updater.download_asset(
                self._url,
                self._dest_path,
                progress_cb=lambda d, t: self.progress.emit(d, t),
                cancel_check=lambda: self._cancelled,
            )
        except updater.UpdateCancelled:
            self.failed.emit("__cancelled__")
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # 兜底:不让线程静默死亡
            self.failed.emit(str(exc))
        else:
            self.ok = True
            self.finished_ok.emit(str(self._dest_path))


def _stop_worker(worker, grace_ms=1200):
    """给后台线程短暂收尾时间,超时强制终止并等线程真正结束。

    网络请求阻塞时线程不会自己停,而 QThread 在运行中被析构会 abort 进程,
    所以退出前宁可强制终止也不能放任不管或无限等待。
    """
    if worker is None or not worker.isRunning():
        return
    if isinstance(worker, _DownloadWorker):
        worker.request_cancel()
    worker.wait(grace_ms)
    if worker.isRunning():
        worker.terminate()
        worker.wait(1000)


class SettingsWindow(FramelessToolWindow):
    """外观设置独立窗口(非模态,实时预览)。"""

    changed = Signal()  # 任何设置变动时发出,主窗口据此实时刷新
    history_requested = Signal()

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(None, resizable=False)
        ensure_app_chrome(QApplication.instance())
        # 窗口文案跟随 settings 里的语言(启动时 main.py 已全局同步,
        # 这里再确保窗口自身始终与自己的 settings 一致)
        set_language(settings.language)
        self.setWindowTitle(t("settings.title"))
        # 无边框自定义标题栏:避免系统深色标题栏关闭按钮悬停时整块大红。
        # 独立 Qt.Tool 窗口不挂父窗口,点主窗口能正常顶到最前。
        self.setStyleSheet(WINDOW_QSS + CHROME_CARD_QSS)
        self.card.setFixedWidth(336)
        self._settings = settings
        self._check_worker = None
        self._download_state = None
        self._build_ui()
        # 摆放位置在 show() 之前就会算,先把固定尺寸算好(否则默认宽度 640 会被当成超宽窗口夹到屏幕边缘)
        self.adjustSize()

    def _build_ui(self):
        root = self.card_layout
        root.setSizeConstraint(QLayout.SetFixedSize)
        root.setContentsMargins(20, 12, 20, 18)
        root.setSpacing(8)

        self._title_bar = ChromeTitleBar(t("settings.title"))
        root.addWidget(self._title_bar)

        # ---- 预设主题(迷你预览色卡 + 选中高亮环) ----
        root.addWidget(self._row_label(t("settings.presets")))
        preset_row = QHBoxLayout()
        preset_row.setSpacing(7)
        preset_row.setContentsMargins(0, 2, 0, 4)
        self._preset_chips = []
        for p in PRESETS:
            chip = _PresetChip(preset=p)
            chip.setToolTip(_preset_display_name(p))
            chip.clicked.connect(lambda checked=False, preset=p: self._apply_preset(preset))
            preset_row.addWidget(chip)
            self._preset_chips.append(chip)
        self._custom_preset_btn = _PresetChip(
            preset=self._settings.custom_preset, label=t("settings.custom_short"),
        )
        self._custom_preset_btn.clicked.connect(self._apply_custom_preset)
        preset_row.addWidget(self._custom_preset_btn)
        self._refresh_custom_preset_button()
        preset_row.addStretch()
        root.addLayout(preset_row)

        # ---- 背景颜色 / 字体颜色(并列两列,色卡 + 十六进制色值) ----
        color_row = QHBoxLayout()
        color_row.setSpacing(12)
        bg_col = QVBoxLayout()
        bg_col.setSpacing(5)
        bg_col.addWidget(self._row_label(t("settings.bg_color")))
        self._bg_btn = self._make_color_btn(QColor(self._settings.bg_color))
        self._bg_btn.clicked.connect(self._pick_bg_color)
        bg_col.addWidget(self._bg_btn)
        color_row.addLayout(bg_col, 1)
        txt_col = QVBoxLayout()
        txt_col.setSpacing(5)
        txt_col.addWidget(self._row_label(t("settings.text_color")))
        self._txt_btn = self._make_color_btn(QColor(self._settings.text_color))
        self._txt_btn.clicked.connect(self._pick_text_color)
        txt_col.addWidget(self._txt_btn)
        color_row.addLayout(txt_col, 1)
        root.addLayout(color_row)

        # ---- 字体 ----
        root.addWidget(self._row_label(t("settings.font")))
        self._font_families = sorted(QFontDatabase.families(), key=str.casefold)
        self._font_combo = _NoWheelComboBox()
        self._font_combo.setEditable(True)
        self._font_combo.setInsertPolicy(QComboBox.NoInsert)
        self._font_combo.addItems(self._font_families)
        self._font_combo.setCurrentText(self._settings.font_family)
        self._font_combo.lineEdit().setPlaceholderText(t("settings.font_search"))
        # 直接配置内置补全器(可编辑 combo 自带),不再另建 QCompleter:
        # 少一份 500+ 字体项的补全模型,打开设置窗口更快。
        completer = self._font_combo.completer()
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.popup().setStyleSheet(popup_list_qss())
        self._font_combo.textActivated.connect(self._on_font_activated)
        self._font_combo.lineEdit().editingFinished.connect(self._commit_font_text)
        root.addWidget(self._font_combo)

        # ---- 字号 + 实时字体预览 ----
        root.addWidget(self._row_label(t("settings.font_size")))
        size_row = QHBoxLayout()
        size_row.setSpacing(10)
        self._size_spin = _NoWheelSpinBox()
        self._size_spin.setRange(9, 24)
        self._size_spin.setValue(self._settings.font_size)
        self._size_spin.setSuffix(" px")
        self._size_spin.setFixedWidth(102)
        self._size_spin.valueChanged.connect(self._on_size_changed)
        size_row.addWidget(self._size_spin)
        self._font_preview = QLabel(t("settings.font_preview"))
        self._font_preview.setObjectName("fontPreview")
        self._font_preview.setAlignment(Qt.AlignCenter)
        size_row.addWidget(self._font_preview, 1)
        root.addLayout(size_row)

        # ---- 背景透明度 ----
        root.addWidget(self._row_label(t("settings.bg_opacity")))
        op_row = QHBoxLayout()
        op_row.setSpacing(12)
        self._op_slider = _NoWheelSlider(Qt.Horizontal)
        self._op_slider.setRange(MIN_BG_OPACITY, 255)
        self._op_slider.setValue(self._settings.bg_opacity)
        op_row.addWidget(self._op_slider, 1)
        self._op_label = QLabel(f"{int(self._settings.bg_opacity / 255 * 100)}%")
        self._op_label.setFixedWidth(36)
        self._op_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._op_slider.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self._op_label)
        root.addLayout(op_row)

        # ---- 保存自定义预设(右对齐,外观部分收尾) ----
        save_row = QHBoxLayout()
        save_row.setContentsMargins(0, 2, 0, 4)
        save_row.addStretch()
        save_preset_btn = QPushButton(t("settings.save_preset_btn"))
        save_preset_btn.setObjectName("actionBtn")
        save_preset_btn.setCursor(QCursor(Qt.PointingHandCursor))
        save_preset_btn.clicked.connect(self._save_custom_preset)
        save_row.addWidget(save_preset_btn)
        root.addLayout(save_row)

        root.addWidget(self._separator())

        # ---- 语言(左标签,右下拉) ----
        lang_row = QHBoxLayout()
        lang_row.addWidget(self._row_label(t("settings.language")))
        lang_row.addStretch()
        self._lang_combo = _NoWheelComboBox()
        self._lang_combo.addItem("中文", LANG_ZH)
        self._lang_combo.addItem("English", LANG_EN)
        self._lang_combo.setFixedWidth(128)
        self._lang_combo.setCurrentIndex(
            1 if self._settings.language == LANG_EN else 0,
        )
        self._lang_combo.currentIndexChanged.connect(self._on_language_changed)
        lang_row.addWidget(self._lang_combo)
        root.addLayout(lang_row)

        # ---- 开机自启(左标签,右开关;Windows 可用) ----
        auto_row = QHBoxLayout()
        auto_row.addWidget(self._row_label(t("settings.auto_start")))
        auto_row.addStretch()
        self._auto_check = _Switch()
        self._auto_check.setChecked(auto_start.is_enabled())
        self._auto_check.setEnabled(auto_start.supported())
        if not auto_start.supported():
            self._auto_check.setToolTip(
                t("settings.auto_start_unavailable"),
            )
        self._auto_check.toggled.connect(self._on_auto_start_toggled)
        auto_row.addWidget(self._auto_check)
        root.addLayout(auto_row)

        root.addWidget(self._separator())

        # ---- 查看历史任务(整行导航按钮) ----
        history_btn = _NavButton(t("settings.history_btn"))
        history_btn.clicked.connect(self.history_requested)
        root.addWidget(history_btn)

        # ---- 底部版本信息 + 检查更新(同一行收尾) ----
        foot_sep = self._separator()
        foot_sep.setStyleSheet("background: rgba(255, 255, 255, 14); border: none;")
        root.addWidget(foot_sep)
        foot_row = QHBoxLayout()
        foot_row.setSpacing(6)
        app_icon = QApplication.instance().windowIcon() if QApplication.instance() else None
        if app_icon is not None and not app_icon.isNull():
            icon_lbl = QLabel()
            icon_lbl.setPixmap(app_icon.pixmap(16, 16))
            icon_lbl.setFixedSize(16, 16)
            foot_row.addWidget(icon_lbl)
        version_label = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        version_label.setObjectName("versionLabel")
        foot_row.addWidget(version_label)
        foot_row.addStretch()
        self._update_btn = QPushButton(t("settings.check_update_btn"))
        self._update_btn.setObjectName("actionBtn")
        self._update_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._update_btn.clicked.connect(self._check_update)
        foot_row.addWidget(self._update_btn)
        root.addLayout(foot_row)

        self._sync_visual_state()
        self._install_click_blank_clear_focus()

    # ---- 点击空白处清除焦点(消掉字号框的蓝色选中高亮)----
    _FOCUS_KEEPERS = (QComboBox, QAbstractSpinBox, QLineEdit, QSlider)

    def _install_click_blank_clear_focus(self):
        self.installEventFilter(self)
        for child in self.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.MouseButtonPress
            and not isinstance(obj, self._FOCUS_KEEPERS)
        ):
            focused = self.focusWidget()
            if focused is not None:
                focused.clearFocus()
        return super().eventFilter(obj, event)

    # ---- 语言(两段式确认:确认切换 → 提示重启) ----
    def _on_language_changed(self, index):
        lang = self._lang_combo.itemData(index)
        if lang == self._settings.language:
            return
        old_index = 1 if self._settings.language == LANG_EN else 0
        lang_name = "English" if lang == LANG_EN else "中文"

        # 第一段:用旧语言确认,用户看得懂才能做决定
        box = dialogs.message_box(self)
        box.setWindowTitle(APP_NAME)
        box.setText(t("settings.lang_confirm", lang=lang_name))
        confirm_btn = box.addButton(t("common.confirm"), QMessageBox.AcceptRole)
        box.addButton(t("common.cancel"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not confirm_btn:
            # 取消:下拉框回退,不保存任何改动
            self._lang_combo.blockSignals(True)
            self._lang_combo.setCurrentIndex(old_index)
            self._lang_combo.blockSignals(False)
            return

        self._settings.language = lang
        # 不在这里切全局语言:静态文案是启动时按语言构建的,先切会让
        # footer、空列表提示这些动态文案立刻变英文,标题和提示却还是中文,
        # 界面中英混排。统一等重启后生效。
        self.changed.emit()

        # 第二段:提示重启(仍用当前语言,重启后才真正切换)
        box2 = dialogs.message_box(self)
        box2.setWindowTitle(APP_NAME)
        box2.setText(t("settings.lang_restart"))
        restart_btn = box2.addButton(t("common.restart_now"), QMessageBox.AcceptRole)
        box2.addButton(t("common.later"), QMessageBox.RejectRole)
        box2.exec()
        if box2.clickedButton() is restart_btn:
            restart_app()

# ---- 开机自启 ----
    def _on_auto_start_toggled(self, checked):
        if auto_start.set_enabled(checked):
            self.changed.emit()
            return
        # 写注册表失败:还原勾选,不给用户"已开启"的假象
        self._auto_check.blockSignals(True)
        self._auto_check.setChecked(not checked)
        self._auto_check.blockSignals(False)
        dialogs.warning(self, APP_NAME, t("settings.auto_start_failed"))

    # ---- 检查更新(后台线程:网络慢时不能把窗口卡住) ----
    def _check_update(self):
        if self._check_worker is not None and self._check_worker.isRunning():
            return
        self._update_btn.setEnabled(False)
        self._update_btn.setText(t("settings.checking_update"))
        worker = _CheckWorker(self)
        worker.found.connect(self._show_update_info)
        worker.up_to_date.connect(self._on_update_up_to_date)
        worker.failed.connect(self._on_update_check_failed)
        worker.finished.connect(self._on_update_check_finished)
        self._check_worker = worker
        worker.start()

    def _on_update_check_finished(self):
        self._update_btn.setEnabled(True)
        self._update_btn.setText(t("settings.check_update_btn"))

    def wait_for_background_tasks(self):
        """退出前收尾后台线程:先给短暂时间自然结束,超时强制终止。

        QThread 在运行中被析构会直接 abort 整个进程;但也不能无限 wait(),
        否则网络超时叠加会把退出卡住十几秒。
        """
        _stop_worker(self._check_worker)
        if self._download_state is not None:
            self._abort_download(self._download_state)

    def _on_update_up_to_date(self):
        dialogs.information(
            self, APP_NAME, t("settings.up_to_date", version=APP_VERSION),
        )

    def _on_update_check_failed(self, message):
        dialogs.warning(self, APP_NAME, message)

    def _show_update_info(self, info):
        box = dialogs.message_box(self)
        box.setWindowTitle(APP_NAME)
        box.setText(
            t(
                "settings.new_version",
                latest=info["version"], current=APP_VERSION,
            ),
        )
        if info["notes"]:
            box.setInformativeText(info["notes"][:500])
        # 一键更新仅打包态且拿到附件直链时可用,否则只留前往下载
        can_auto = getattr(sys, "frozen", False) and bool(info.get("asset_url"))
        update_btn = None
        if can_auto:
            update_btn = box.addButton(
                t("settings.update_now"), QMessageBox.AcceptRole,
            )
        open_btn = box.addButton(t("settings.open_download"), QMessageBox.ActionRole)
        box.addButton(t("settings.close"), QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is update_btn:
            self._run_update(info)
        elif clicked is open_btn and info["url"]:
            QDesktopServices.openUrl(QUrl(info["url"]))

    # ---- 一键更新 ----
    def _run_update(self, info):
        """下载新版本安装程序并交给外部脚本静默安装。

        用信号驱动的非阻塞进度条,不开嵌套 exec() 事件循环:下载途中用户
        点主窗口/托盘的退出或取消时,都能干净中止而不是卡在等下载结束。
        """
        if self._download_state is not None:
            return  # 已有下载在进行,避免重复点击开多个下载
        temp_dir = updater.make_update_dir()
        setup_path = temp_dir / f"MyToDo-Setup-v{info['version']}.exe"
        worker = _DownloadWorker(info["asset_url"], setup_path, self)
        base_label = t("settings.update_downloading", version=info["version"])
        dlg = QProgressDialog(base_label, t("common.cancel"), 0, 100, self)
        dlg.setWindowTitle(APP_NAME)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setStyleSheet(WINDOW_QSS)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        apply_window_chrome(dlg, caption_color=WINDOW_BG)

        state = {
            "worker": worker,
            "dlg": dlg,
            "info": info,
            "temp_dir": temp_dir,
            "setup_path": setup_path,
            "cancelled": False,
        }
        self._download_state = state

        def _on_progress(done, total):
            if self._download_state is not state:
                return
            if total > 0:
                dlg.setMaximum(100)
                pct = int(done * 100 / total)
                dlg.setValue(pct)
                dlg.setLabelText(f"{base_label} {pct}%")
            else:
                dlg.setMaximum(0)  # 长度未知:不定量滚动
                dlg.setLabelText(f"{base_label} {done // 1024} KB")

        def _on_ok(_path):
            worker.wait(2000)  # 等 run() 彻底返回再处理后续
            self._finish_download(state, ok=True)

        def _on_fail(msg):
            worker.wait(2000)
            self._finish_download(state, ok=False, message=str(msg))

        def _on_cancel():
            state["cancelled"] = True
            worker.request_cancel()
            # 取消也不能干等网络读超时(最长 30s):超时后强制收尾
            QTimer.singleShot(2500, lambda: self._abort_download(state))

        worker.progress.connect(_on_progress)
        worker.finished_ok.connect(_on_ok)
        worker.failed.connect(_on_fail)
        dlg.canceled.connect(_on_cancel)
        worker.start()
        dlg.show()

    def _finish_download(self, state, ok, message=""):
        if self._download_state is not state:
            return  # 已被取消超时或退出清理处理过,忽略迟到的信号
        self._download_state = None
        dlg = state["dlg"]
        dlg.blockSignals(True)
        dlg.close()
        dlg.deleteLater()

        if state["cancelled"] or message == "__cancelled__":
            shutil.rmtree(state["temp_dir"], ignore_errors=True)
            return
        if not ok or not state["worker"].ok:
            shutil.rmtree(state["temp_dir"], ignore_errors=True)
            self._update_failed_fallback(state["info"], message)
            return
        try:
            updater.prepare_and_launch_update(
                state["setup_path"], app_paths.software_dir(),
            )
        except updater.UpdateError as exc:
            shutil.rmtree(state["temp_dir"], ignore_errors=True)
            self._update_failed_fallback(state["info"], str(exc))
            return
        # 脚本已接管:退出后由它静默安装并重启程序
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _abort_download(self, state):
        """中止下载并清理临时目录,不触发安装也不弹失败提示(幂等)。"""
        if self._download_state is not state:
            # 已正常收尾(_finish_download 已销毁进度框)或已中止过:
            # 迟到的 2.5s 兜底定时器直接忽略,不能再碰已删除的 dlg
            return
        self._download_state = None
        state["cancelled"] = True
        worker = state["worker"]
        worker.request_cancel()
        _stop_worker(worker, grace_ms=600)
        dlg = state["dlg"]
        dlg.blockSignals(True)
        dlg.close()
        dlg.deleteLater()
        shutil.rmtree(state["temp_dir"], ignore_errors=True)

    def _update_failed_fallback(self, info, reason):
        """自动更新失败时提示原因,并引导前往下载页手动更新。"""
        box = dialogs.message_box(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(APP_NAME)
        box.setText(t("settings.update_failed"))
        if reason:
            box.setInformativeText(str(reason))
        open_btn = box.addButton(t("settings.open_download"), QMessageBox.AcceptRole)
        box.addButton(t("settings.close"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn and info.get("url"):
            QDesktopServices.openUrl(QUrl(info["url"]))

    # ---- 工具 ----
    def _separator(self):
        """分区之间的细横线(不用文字标题,版面更干净)。"""
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: rgba(255, 255, 255, 14); border: none;")
        return sep

    def _row_label(self, text):
        lbl = QLabel(text)
        lbl.setObjectName("fieldLabel")
        lbl.setFixedHeight(19)
        return lbl

    def _make_color_btn(self, color: QColor) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("colorBtn")
        btn.setCursor(QCursor(Qt.PointingHandCursor))
        btn.setFocusPolicy(Qt.NoFocus)
        btn.setIconSize(QSize(16, 16))
        self._paint_color_btn(btn, color)
        return btn

    def _paint_color_btn(self, btn: QPushButton, color: QColor):
        btn.setIcon(make_swatch_icon(color, 16))
        btn.setText(color.name().upper())

    def _emit_changed(self, force_font=False):
        """将当前 UI 状态写回 settings 并通知主窗口刷新。

        普通值变化不强行应用字体框里未输完的半截文字;预设应用时传
        force_font=True,确保预设指定的字体(含系统未安装的)也能生效。
        """
        self._settings.bg_color = self._bg_color.name()
        self._settings.text_color = self._txt_color.name()
        family = self._font_combo.currentText().strip()
        match = next(
            (name for name in self._font_families if name.casefold() == family.casefold()),
            None,
        )
        if match is not None:
            self._settings.font_family = match
        elif force_font:
            self._settings.font_family = family
        self._settings.font_size = self._size_spin.value()
        self._settings.bg_opacity = self._op_slider.value()
        self._sync_visual_state()
        self.changed.emit()

    def _sync_visual_state(self):
        """同步设置窗口自身的预览标签与预设选中环(不发出 changed 信号)。"""
        self._refresh_font_preview()
        self._sync_preset_selection()

    def _refresh_font_preview(self):
        font = QFont(self._settings.font_family)
        size = self._size_spin.value()
        font.setPixelSize(size)
        self._font_preview.setFont(font)
        # 窗口 QSS 的 QLabel { font-size: 12px } 在样式重算时会盖掉 setFont 的字号,
        # 用控件级 QSS 同步字号与字体族,保证预览与滑杆实时一致。
        self._font_preview.setStyleSheet(
            f'font-size: {size}px; font-family: "{self._settings.font_family}";'
        )
        self._font_preview.setToolTip(self._settings.font_family)

    def _sync_preset_selection(self):
        bg = self._settings.bg_color.lower()
        txt = self._settings.text_color.lower()
        fam = self._settings.font_family.casefold()
        size = self._size_spin.value()
        op = self._op_slider.value()

        def matches(p):
            if p is None:
                return False
            return (
                str(p.get("bg", "")).lower() == bg
                and str(p.get("text", "")).lower() == txt
                and str(p.get("font", "")).casefold() == fam
                and p.get("size") == size
                and p.get("opacity") == op
            )

        for chip, preset in zip(self._preset_chips, PRESETS):
            chip.set_selected(matches(preset))
        self._custom_preset_btn.set_selected(
            self._settings.custom_preset is not None
            and matches(self._settings.custom_preset)
        )

    # ---- 槽 ----
    def _pick_bg_color(self):
        color = self._show_color_dialog(
            QColor(self._settings.bg_color), t("settings.pick_bg"),
        )
        if color.isValid():
            self._bg_color = color
            self._paint_color_btn(self._bg_btn, color)
            self._emit_changed()
        else:
            self.changed.emit()

    def _pick_text_color(self):
        color = self._show_color_dialog(
            QColor(self._settings.text_color), t("settings.pick_text"),
        )
        if color.isValid():
            self._txt_color = color
            self._paint_color_btn(self._txt_btn, color)
            self._emit_changed()
        else:
            self.changed.emit()

    def _on_font_activated(self, family):
        if family in self._font_families:
            self._settings.font_family = family
            self._sync_visual_state()
            self.changed.emit()

    def _commit_font_text(self):
        family = self._font_combo.currentText().strip()
        match = next(
            (name for name in self._font_families if name.casefold() == family.casefold()),
            None,
        )
        self._font_combo.setCurrentText(match or self._settings.font_family)
        if match:
            self._settings.font_family = match
            self._sync_visual_state()
            self.changed.emit()

    def _on_size_changed(self, val):
        self._emit_changed()

    def _on_opacity_changed(self, val):
        self._op_label.setText(f"{int(val / 255 * 100)}%")
        self._emit_changed()

    def _apply_preset(self, preset):
        """一键应用预设主题。"""
        self._bg_color = QColor(preset["bg"])
        self._txt_color = QColor(preset["text"])
        self._paint_color_btn(self._bg_btn, self._bg_color)
        self._paint_color_btn(self._txt_btn, self._txt_color)
        self._font_combo.blockSignals(True)
        self._size_spin.blockSignals(True)
        self._op_slider.blockSignals(True)
        self._font_combo.setCurrentText(preset["font"])
        self._size_spin.setValue(preset["size"])
        self._op_slider.setValue(preset["opacity"])
        self._font_combo.blockSignals(False)
        self._size_spin.blockSignals(False)
        self._op_slider.blockSignals(False)
        self._op_label.setText(f"{int(preset['opacity'] / 255 * 100)}%")
        self._emit_changed(force_font=True)

    def _save_custom_preset(self):
        self._settings.custom_preset = {
            "name": "自定义",
            "bg": self._settings.bg_color,
            "text": self._settings.text_color,
            "font": self._settings.font_family,
            "size": self._settings.font_size,
            "opacity": self._settings.bg_opacity,
        }
        self._refresh_custom_preset_button()
        self._sync_preset_selection()
        self.changed.emit()

    def _apply_custom_preset(self):
        if self._settings.custom_preset is not None:
            self._apply_preset(self._settings.custom_preset)

    def _refresh_custom_preset_button(self):
        preset = self._settings.custom_preset
        self._custom_preset_btn.set_data(
            preset=preset, label=t("settings.custom_short"),
        )
        self._custom_preset_btn.setToolTip(
            t("settings.custom_preset_tip") if preset is not None
            else t("settings.no_custom_preset"),
        )
        self._custom_preset_btn.setEnabled(preset is not None)

    def _restore_custom_colors(self):
        for index, color in enumerate(self._settings.custom_colors):
            if index < QColorDialog.customCount():
                QColorDialog.setCustomColor(index, QColor(color))

    def _show_color_dialog(self, initial, title):
        self._restore_custom_colors()
        dialog = QColorDialog(initial, self)
        dialog.setWindowTitle(title)
        dialog.setOption(QColorDialog.DontUseNativeDialog, True)
        dialog.setStyleSheet(build_color_dialog_qss())
        apply_window_chrome(dialog)
        accepted = dialog.exec()
        self._remember_custom_colors()
        return dialog.selectedColor() if accepted else QColor()

    def _remember_custom_colors(self):
        self._settings.custom_colors = [
            QColorDialog.customColor(index).name()
            for index in range(QColorDialog.customCount())
            if QColorDialog.customColor(index).isValid()
        ]

    # ---- 初始化内部状态(从 settings 读取) ----
    @property
    def _bg_color(self):
        return QColor(self._settings.bg_color)

    @_bg_color.setter
    def _bg_color(self, c: QColor):
        self._settings.bg_color = c.name()

    @property
    def _txt_color(self):
        return QColor(self._settings.text_color)

    @_txt_color.setter
    def _txt_color(self, c: QColor):
        self._settings.text_color = c.name()
