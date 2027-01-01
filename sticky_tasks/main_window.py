"""主窗口:半透明、无边框、普通层级的桌面便签。"""

import math
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QScrollArea, QFrame,
    QApplication, QMenu, QGraphicsOpacityEffect, QAbstractButton,
)
from PySide6.QtCore import (
    Qt, QEvent, QSize, QPointF, Signal, QRectF, QPropertyAnimation, QEasingCurve,
    QTimer,
)
from PySide6.QtGui import (
    QCursor, QPixmap, QPainter, QPainterPath, QColor, QIcon, QFont, QPen,
    QShortcut, QKeySequence,
)

from . import APP_NAME
from . import dialogs
from .i18n import t
from .task_store import TaskStore
from .task_item import TaskItem, GRIP_WIDTH, ROW_LEFT_PAD, ROW_SPACING
from .completed_panel import CompletedPanel
from .app_paths import SETTINGS_FILE
from .app_settings import AppSettings, Theme, _mix
from .settings_dialog import SettingsWindow
from .history_window import HistoryWindow
from .ui_chrome import build_menu_qss, ensure_app_chrome

if sys.platform == "win32":
    import ctypes
    _user32 = ctypes.WinDLL("user32")
    # 必须声明 argtypes:HWND_TOPMOST(-1)/HWND_NOTOPMOST(-2) 是 64 位
    # 指针宽度的哨兵值,不声明时 ctypes 按 32 位 int 传递,高字节
    # 为垃圾值,调用会静默失败(置顶不生效/取消不掉)。
    _user32.SetWindowPos.restype = ctypes.c_int
    _user32.SetWindowPos.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_uint,
    ]
else:
    _user32 = None

# 摘掉任务栏按钮用的扩展样式位与 SetWindowPos 标志
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
SWP_NOSIZE = 0x1
SWP_NOMOVE = 0x2
SWP_NOZORDER = 0x4
SWP_NOACTIVATE = 0x10
SWP_FRAMECHANGED = 0x20


def _set_native_topmost(widget, pinned: bool) -> bool:
    """Windows 原生改 z-order(不重建窗口、不闪烁)。不可用时返回 False。"""
    if _user32 is None or not widget.isVisible():
        return False
    HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
    SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x1, 0x2, 0x10
    return bool(_user32.SetWindowPos(
        int(widget.winId()),
        HWND_TOPMOST if pinned else HWND_NOTOPMOST,
        0, 0, 0, 0,
        SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE,
    ))


def build_qss(t: Theme) -> str:
    """根据主题动态生成 QSS。"""
    bg = t.bg_color
    # 背景用纯色:垂直渐变的色差只有约 22 个灰阶却要铺满整个窗口高度,
    # 8bit 量化下会出现一条条水平色带,中等透明度时尤其明显。
    op = t.bg_opacity
    sep = t.sep_color
    sb = t.scrollbar_color
    sbh = t.scrollbar_hover_color
    txt = t.text_color
    ico = t.icon_color
    hl = t.highlight_color
    acc = t.accent_color

    return f"""
QFrame#container {{
    background: rgba({bg.red()}, {bg.green()}, {bg.blue()}, {op});
    border: none;
    border-radius: 10px;
}}
QFrame#sectionSep {{
    background: rgba({sep.red()}, {sep.green()}, {sep.blue()}, {sep.alpha()});
    border: none;
    max-height: 1px;
}}
QLabel {{ color: {txt.name()}; font-size: {t.font_size}px; font-family: "{t.font_family}"; background: transparent; }}
QStackedWidget#taskStack {{ background: transparent; border: none; }}
QLabel#taskText {{
    background: transparent;
    border: none;
    color: {txt.name()};
    font-size: {t.font_size}px;
    font-family: "{t.font_family}";
    padding: 0px;
    selection-background-color: rgba({acc.red()}, {acc.green()}, {acc.blue()}, 115);
    selection-color: {txt.name()};
}}
QPlainTextEdit#taskEdit {{
    background: transparent;
    border: none;
    color: {txt.name()};
    font-size: {t.font_size}px;
    font-family: "{t.font_family}";
    padding: 0px;
    selection-background-color: rgba({acc.red()}, {acc.green()}, {acc.blue()}, 90);
    selection-color: {txt.name()};
}}
QLabel#titleLabel {{
    color: {t.fixed_title_color.name()};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.8px;
    font-family: "Segoe UI", "Microsoft YaHei UI";
    background: transparent;
}}
QPushButton {{ color: {txt.name()}; background: transparent; border: none; }}
QPushButton#inlineAddBtn {{
    background: transparent;
    border: none;
}}
QPushButton#footerBtn {{
    color: {t.fixed_footer_color.name()};
    font-family: "{t.font_family}";
    text-align: left;
    border: none;
    background: transparent;
    padding: 0 0 0 14px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#footerBtn:hover {{ color: {txt.name()}; }}
QPushButton#settingsBtn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 4px;
}}
QPushButton#settingsBtn:hover {{
    background: rgba({hl.red()}, {hl.green()}, {hl.blue()}, {hl.alpha() + 8});
}}
QFrame#footerBar {{
    border-top: 1px solid rgba({sep.red()}, {sep.green()}, {sep.blue()}, {sep.alpha()});
    background: transparent;
    min-height: 38px;
}}
QScrollArea#listScroll {{ border: none; background: transparent; }}
QScrollArea#listScroll viewport {{ background: transparent; }}
QWidget#listWidget {{ background: transparent; }}
QLabel#emptyHint {{
    color: rgba({ico.red()}, {ico.green()}, {ico.blue()}, 165);
    font-size: 12px;
    background: transparent;
    padding: 2px 16px 4px 40px;
}}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 6px 0; }}
QScrollBar::handle:vertical {{
    background: rgba({sb.red()},{sb.green()},{sb.blue()},{sb.alpha()});
    border-radius: 2px;
    min-height: 24px;
    margin: 0 3px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba({sbh.red()},{sbh.green()},{sbh.blue()},{sbh.alpha()});
    border-radius: 3px;
    margin: 0 1px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""


def _main_menu_qss(t: Theme) -> str:
    """主窗口内的右键/顶栏菜单配色:与便签主题协调,底色实心保证可读。"""
    bg = _mix(t.bg_color, QColor("#262830") if t.is_dark else QColor("#f4f5f9"), 150)
    fg = t.text_color
    acc = t.accent_color
    ico = t.icon_color
    return build_menu_qss(
        bg=bg.name(),
        fg=fg.name(),
        border=f"rgba({ico.red()},{ico.green()},{ico.blue()},40)",
        hover_bg=f"rgba({acc.red()},{acc.green()},{acc.blue()},{56 if t.is_dark else 40})",
        hover_fg="#ffffff" if t.is_dark else fg.name(),
        sep=f"rgba({ico.red()},{ico.green()},{ico.blue()},26)",
        disabled_fg=t.fixed_title_color.name(),
    )

EDGE = 10           # 边 resize 检测宽度(匹配 8px 外边距)
CORNER = 14         # 角 resize 检测范围(缩小避免与右下角设置按钮重叠)
MIN_W, MIN_H = 220, 200
PANEL_H = 160       # 已完成面板展开时向下扩展的高度


def _on_segment(a: QPointF, b: QPointF, dist: float) -> QPointF:
    """从 a 沿 a→b 方向取距离 dist 的点(螺母图标削角/凹曲线用)。"""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = math.hypot(dx, dy)
    if length == 0:
        return QPointF(a)
    return QPointF(a.x() + dx / length * dist, a.y() + dy / length * dist)


class _HeaderIconButton(QWidget):
    """顶栏图标按钮基类:统一悬停圆角底、激活态浅蓝徽标和按压反馈。"""

    toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor("#8e9099")
        self._hover_color = QColor("#d0d0d8")
        self._accent = QColor("#5ea0ff")
        self._hl_alpha = 22
        self._hovered = False
        self._pressed = False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)

    def set_theme(self, theme: Theme):
        self._color = theme.icon_color
        self._hover_color = theme.icon_hover_color
        self._accent = theme.accent_color
        self._hl_alpha = theme.highlight_color.alpha()
        self.update()

    def _is_active(self):
        return False

    def _state_value(self):
        return self._is_active()

    def _sync_tooltip(self):
        pass

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self._is_active()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if active or self._hovered:
            if active:
                alpha = 62 if (self._hovered or self._pressed) else 34
                bg = QColor(self._accent.red(), self._accent.green(), self._accent.blue(), alpha)
            else:
                alpha = min(255, self._hl_alpha + (18 if self._pressed else 12))
                base = self._color
                bg = QColor(base.red(), base.green(), base.blue(), alpha)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(r, 8, 8)
        if active:
            color = self._accent
        elif self._hovered:
            color = self._hover_color
        else:
            color = self._color
        self._paint_icon(p, self.width() / 2.0, self.height() / 2.0, color, active)
        p.end()

    def _paint_icon(self, p, cx, cy, color, active):
        raise NotImplementedError

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.toggled.emit(not self._state_value())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)


class LockButton(_HeaderIconButton):
    toggled = Signal(bool)

    def __init__(self, locked=False, parent=None):
        super().__init__(parent)
        self._locked = locked
        self._sync_tooltip()

    def _is_active(self):
        return self._locked

    def _state_value(self):
        return self._locked

    def set_locked(self, locked):
        self._locked = locked
        self._sync_tooltip()
        self.update()

    def _sync_tooltip(self):
        action = t("main.lock_action_on") if self._locked else t("main.lock_action_off")
        self.setToolTip(t("main.lock_tooltip", action=action))

    def _paint_icon(self, p, cx, cy, color, active):
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        top = cy - 1.0
        # 锁体
        body = QRectF(cx - 7.0, top, 14.0, 10.5)
        if active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color.red(), color.green(), color.blue(), 44))
            p.drawRoundedRect(body, 2.8, 2.8)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body, 2.8, 2.8)

        # 锁梁:锁上=双腿扣在锁体上;开锁=左腿固定在锁体,右端短一截悬在半空
        arc_rect = QRectF(cx - 4.0, top - 7.0, 8.0, 8.0)
        shackle = QPainterPath()
        shackle.moveTo(cx - 4.0, top)
        shackle.lineTo(cx - 4.0, top - 3.0)
        shackle.arcTo(arc_rect, 180.0, -180.0 if not active else -140.0)
        if not active:
            shackle.lineTo(cx + 4.0, top)
        p.drawPath(shackle)

        # 锁孔:圆点 + 短竖槽
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        ky = top + 3.6
        p.drawEllipse(QPointF(cx, ky), 1.3, 1.3)
        p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, ky + 0.8), QPointF(cx, ky + 2.7))


class PinButton(_HeaderIconButton):
    """图钉按钮:置顶/取消置顶。置顶态竖立并高亮,未置顶倾斜置灰。"""
    toggled = Signal(bool)

    def __init__(self, pinned=False, parent=None):
        super().__init__(parent)
        self._pinned = pinned
        self._sync_tooltip()

    def _is_active(self):
        return self._pinned

    def _state_value(self):
        return self._pinned

    def set_pinned(self, pinned):
        self._pinned = pinned
        self._sync_tooltip()
        self.update()

    def _sync_tooltip(self):
        self.setToolTip(
            t("main.pin_tooltip_on") if self._pinned else t("main.pin_tooltip_off"),
        )

    def _paint_icon(self, p, cx, cy, color, active):
        p.save()
        p.translate(cx, cy - 0.5)
        if not active:
            p.rotate(40.0)  # 未置顶时倾斜,像随手搁着;置顶后端正钉住
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        # 图钉主体:顶盖横线 + 略外扩的梯形钉身 + 底边 + 针尖
        body = QPainterPath()
        body.moveTo(-3.0, -6.4)
        body.lineTo(-2.4, -2.4)
        body.lineTo(-5.2, 2.0)
        body.lineTo(5.2, 2.0)
        body.lineTo(2.4, -2.4)
        body.lineTo(3.0, -6.4)
        body.closeSubpath()
        if active:
            p.fillPath(body, QColor(color.red(), color.green(), color.blue(), 56))
        p.drawPath(body)
        p.drawLine(QPointF(-4.8, -6.4), QPointF(4.8, -6.4))
        p.drawLine(QPointF(0.0, 2.0), QPointF(0.0, 7.8))
        p.restore()


class EyeButton(_HeaderIconButton):
    """眼睛按钮:一键隐藏/显示任务文本。隐藏态加斜线并高亮。"""
    toggled = Signal(bool)

    def __init__(self, hidden=False, parent=None):
        super().__init__(parent)
        self._hidden = hidden
        self._sync_tooltip()

    def _is_active(self):
        return self._hidden

    def _state_value(self):
        return self._hidden

    def set_hidden(self, hidden):
        self._hidden = hidden
        self._sync_tooltip()
        self.update()

    def _sync_tooltip(self):
        self.setToolTip(
            t("main.eye_tooltip_on") if self._hidden else t("main.eye_tooltip_off"),
        )

    def _paint_icon(self, p, cx, cy, color, active):
        pen = QPen(color, 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        # 眼眶
        eye = QPainterPath()
        eye.moveTo(cx - 8.0, cy)
        eye.quadTo(cx, cy - 7.2, cx + 8.0, cy)
        eye.quadTo(cx, cy + 7.2, cx - 8.0, cy)
        eye.closeSubpath()
        p.drawPath(eye)
        # 眼珠(隐藏态不画实心瞳孔,由斜线表达"看不见",更干净)
        if not active:
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(cx, cy), 2.5, 2.5)
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
        else:
            p.drawLine(QPointF(cx - 7.2, cy + 6.6), QPointF(cx + 7.2, cy - 6.6))


class _BrandDot(QWidget):
    """标题前的小点缀:一枚随强调色变化的圆点,给素色便签一点识别度。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(8, 8)
        self._color = QColor("#5ea0ff")

    def set_theme(self, theme: Theme):
        self._color = theme.accent_color
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(QPointF(4.0, 4.0), 2.6, 2.6)
        p.end()


class _InlineAddButton(QPushButton):
    """列表底部的行内「新建任务」行:+ 对齐圆点列,文字对齐任务文字列。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._theme = None
        self._hovered = False
        self.setMouseTracking(True)

    def set_theme(self, theme: Theme):
        self._theme = theme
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
        theme = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        hl = theme.highlight_color if theme is not None else QColor(255, 255, 255, 14)
        ico = theme.icon_color if theme is not None else QColor("#8e9099")
        acc = theme.accent_color if theme is not None else QColor("#5ea0ff")
        family = theme.font_family if theme is not None else self.font().family()
        size = theme.font_size if theme is not None else 13

        if self._hovered:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(hl.red(), hl.green(), hl.blue(), hl.alpha() + 8))
            p.drawRoundedRect(QRectF(4.5, 2.0, w - 9.0, h - 3.5), 8, 8)

        fg = acc if self._hovered else ico
        pen = QPen(fg, 1.7)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        dot_left = ROW_LEFT_PAD + GRIP_WIDTH + ROW_SPACING
        text_left = float(dot_left + 18 + ROW_SPACING)
        cx, cy, r = dot_left + 9.0, h / 2.0, 4.8  # cx 与上方圆点中心对齐
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))

        font = QFont(family)
        font.setPixelSize(max(11, size - 1))
        p.setFont(font)
        p.setPen(QPen(acc if self._hovered else ico))
        p.drawText(
            QRectF(text_left, 0.0, max(0.0, w - text_left - 10.0), h),
            Qt.AlignLeft | Qt.AlignVCenter,
            self.text(),
        )
        p.end()


class HeaderBar(QFrame):
    """上方栏:标题、图钉、眼睛、锁头、空白拖动区域及右键菜单。"""

    def __init__(self, window):
        super().__init__()
        self._window = window

        hl = QHBoxLayout(self)
        hl.setContentsMargins(16, 6, 10, 6)
        hl.setSpacing(7)
        # 固定高度:锁头隐藏(锁定+鼠标移出)时顶部栏不塌缩
        self.setFixedHeight(6 + 28 + 6)

        self.brand_dot = _BrandDot(self)
        hl.addWidget(self.brand_dot)

        self.title_label = QLabel("JUST DO IT.")
        self.title_label.setObjectName("titleLabel")
        hl.addWidget(self.title_label)
        hl.addStretch()

        # 图钉:置顶/取消置顶;眼睛:隐藏/显示任务文本;都在锁头左侧
        self.pin_btn = PinButton(parent=self)
        self.pin_btn.setFixedSize(28, 28)
        self.pin_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.pin_btn.toggled.connect(lambda p: window.set_always_on_top(p))
        hl.addWidget(self.pin_btn)

        self.eye_btn = EyeButton(parent=self)
        self.eye_btn.setFixedSize(28, 28)
        self.eye_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.eye_btn.toggled.connect(lambda h: window.set_text_hidden(h))
        hl.addWidget(self.eye_btn)

        # 锁头:锁定/解锁窗口(提示文案随状态切换)
        self.lock_btn = LockButton(parent=self)
        self.lock_btn.setFixedSize(28, 28)
        self.lock_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.lock_btn.toggled.connect(lambda locked: window.set_locked(locked))
        hl.addWidget(self.lock_btn)

    def contextMenuEvent(self, event):
        # 锁定态下右键菜单不响应(解锁走锁头点击)
        if self._window._locked:
            return
        self._window.show_header_menu(event.globalPos())


class MainWindow(QWidget):
    def __init__(self, store: TaskStore, settings_path: Path = None):
        super().__init__()
        ensure_app_chrome(QApplication.instance())
        self.store = store
        self._settings_path = settings_path or SETTINGS_FILE
        self.settings = AppSettings.load(self._settings_path)
        self.theme = self.settings.to_theme()
        self._drag_pos = None
        self._active_items = {}  # task_id -> TaskItem
        self._locked = False
        self.tray = None                # TrayManager 实例,由 main.py 注入
        self._can_hide_to_tray = False  # 托盘可用 → 关闭即隐藏(而不是退出)
        self._taskbar_hidden = False    # 任务栏按钮是否已摘除
        self._quitting = False          # 只有 request_quit() 置 True
        self._always_on_top = self.settings.always_on_top  # 置顶态,showEvent 里原生应用
        self._text_hidden = False  # 隐私模式(不持久化,启动默认显示)
        self._completed_expanded = False
        self._collapsed_h = None  # 已完成面板折叠时窗口高度
        self._expanded_panel_h = 0
        self._panel_lift = 0
        self._resize_dir = None
        self._resize_start_geo = None
        self._resize_origin = None
        self._edge_watch_ready = False
        self._cursor_overriding = False  # 是否已压入应用级 resize 光标
        self._settings_dirty = False
        self._save_error_shown = False
        self.store.on_save_error = self._on_save_error
        self._settings_save_timer = QTimer(self)
        self._settings_save_timer.setSingleShot(True)
        self._settings_save_timer.setInterval(180)
        self._settings_save_timer.timeout.connect(self._flush_settings_save)
        QApplication.instance().aboutToQuit.connect(self._save_settings_on_quit)
        self._dragged_task_id = None
        self._task_drag_global_pos = None
        self._task_drag_order_changed = False
        self._drag_origin_parents = {}
        self._fade_pixmap = None   # 边缘羽化缓存,避免每次重绘都画 14 层矢量图形
        self._fade_key = None
        self._task_drag_scroll_timer = QTimer(self)
        self._task_drag_scroll_timer.setInterval(40)
        self._task_drag_scroll_timer.timeout.connect(self._auto_scroll_task_drag)

        self.setWindowTitle(APP_NAME)
        self.setFont(QFont(self.theme.font_family, 10))
        # 仅无边框;置顶不用 Qt 标志而用原生 API(showEvent),
        # 避免 Qt 标志残留与原生层级不一致导致置顶无法取消
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMinimumSize(MIN_W, MIN_H)
        self.setMouseTracking(True)
        self.resize(320, 460)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        self.container = QFrame()
        self.container.setObjectName("container")
        self.container.setStyleSheet(build_qss(self.theme))
        self.setStyleSheet(_main_menu_qss(self.theme))
        # 容器内固定箭头光标,避免被窗口边缘的 resize 光标继承
        self.container.setCursor(QCursor(Qt.ArrowCursor))
        outer.addWidget(self.container)

        v = QVBoxLayout(self.container)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # ---- 标题栏(加号 + 锁头横向排列;空白处可拖动窗口,右键退出/解锁)----
        self.header = HeaderBar(self)
        # 图钉按钮初始状态跟随持久化设置
        self.header.pin_btn.set_pinned(self.settings.always_on_top)
        v.addWidget(self.header)

        # ---- 顶部分隔线 ----
        self.top_sep = QFrame()
        self.top_sep.setObjectName("sectionSep")
        self.top_sep.setFrameShape(QFrame.NoFrame)
        self.top_sep.setFixedHeight(1)
        v.addWidget(self.top_sep)

        # ---- 任务列表(可滚动)----
        self.scroll = QScrollArea()
        self.scroll.setObjectName("listScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget = QWidget()
        self.list_widget.setObjectName("listWidget")
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.list_layout.setAlignment(Qt.AlignTop)

        # ---- 行内加号:放进列表里,始终紧跟最后一个任务 ----
        self._inline_add_btn = _InlineAddButton()
        self._inline_add_btn.setObjectName("inlineAddBtn")
        self._inline_add_btn.setText(t("main.new_task_inline"))
        self._inline_add_btn.setFixedHeight(36)
        self._inline_add_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._inline_add_btn.setFocusPolicy(Qt.NoFocus)
        self._inline_add_btn.setToolTip(t("main.new_tooltip"))
        self._inline_add_btn.clicked.connect(self.add_task)
        self.list_layout.addWidget(self._inline_add_btn)

        # ---- 空列表引导提示(紧跟加号之后;不占用任务的索引空间)----
        self._empty_hint = QLabel(t("main.empty_hint"))
        self._empty_hint.setObjectName("emptyHint")
        self._empty_hint.setVisible(False)
        self.list_layout.addWidget(self._empty_hint)

        self.list_layout.addStretch()  # 末尾占位,任务顶对齐
        self.scroll.setWidget(self.list_widget)
        v.addWidget(self.scroll, 1)

        # ---- 底部:已完成按钮 + 设置齿轮(最右) ----
        self.footer_bar = QFrame()
        self.footer_bar.setObjectName("footerBar")
        footer_layout = QHBoxLayout(self.footer_bar)
        footer_layout.setContentsMargins(0, 0, 10, 0)
        footer_layout.setSpacing(6)

        self.footer_btn = QPushButton(t("main.completed_count", n=0))
        self.footer_btn.setObjectName("footerBtn")
        self.footer_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.footer_btn.setFocusPolicy(Qt.NoFocus)
        self.footer_btn.setIconSize(QSize(14, 14))
        self.footer_btn.setIcon(QIcon(self._chevron_pixmap("right")))
        self.footer_btn.clicked.connect(self.toggle_completed)
        footer_layout.addWidget(self.footer_btn, 1)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("settingsBtn")
        self.settings_btn.setFixedSize(28, 28)
        self.settings_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.settings_btn.setFocusPolicy(Qt.NoFocus)
        self.settings_btn.setToolTip(t("main.settings_tooltip"))
        self.settings_btn.setIcon(QIcon(self._gear_pixmap()))
        self.settings_btn.setIconSize(QSize(16, 16))
        self.settings_btn.clicked.connect(self.open_settings)
        footer_layout.addWidget(self.settings_btn)

        v.addWidget(self.footer_bar)

        # ---- 已完成面板(在 footer 下方,默认隐藏)----
        self.completed_panel = CompletedPanel()
        self.completed_panel.set_theme(self.theme)
        self.completed_panel.restored.connect(self.on_restore)
        self.completed_panel.deleted.connect(self.on_delete)
        self.completed_panel.setVisible(False)
        v.addWidget(self.completed_panel)

        self.load_tasks()
        self._restore_window_geometry()
        # 首次显示就按当前主题刷新所有手绘图标/按钮(否则换非默认主题后
        # 顶栏锁头、图钉、眼睛仍停留在写死的默认灰色,直到用户改一次设置)
        self.apply_theme()

        self._new_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self._new_shortcut.activated.connect(self.add_task)
        self._lock_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        self._lock_shortcut.activated.connect(self.toggle_locked)

        # 让边缘缩放对"可见深色块边缘"生效:给容器及所有子控件开鼠标追踪 + 事件过滤
        self._install_edge_watch(self.container)
        self._edge_watch_ready = True

    # ---- 边缘缩放:让 container 及子控件把鼠标事件转给窗口做边缘检测 ----
    def _watch_widget(self, w):
        w.setMouseTracking(True)
        w.installEventFilter(self)
        for c in w.findChildren(QWidget):
            c.setMouseTracking(True)
            c.installEventFilter(self)

    def _install_edge_watch(self, root):
        self._watch_widget(root)

    def eventFilter(self, obj, event):
        et = event.type()
        # footer 图标颜色随主题:hover 提亮
        if obj is self.footer_btn and not self._locked:
            if et == QEvent.Enter:
                self.footer_btn.setIcon(
                    QIcon(self._chevron_pixmap(self._chevron_dir(), color=self.theme.icon_hover_color)))
                return False
            elif et == QEvent.Leave:
                self.footer_btn.setIcon(
                    QIcon(self._chevron_pixmap(self._chevron_dir(), color=self.theme.icon_color)))
                return False
        if obj is self.settings_btn:
            if et == QEvent.Enter:
                self.settings_btn.setIcon(
                    QIcon(self._gear_pixmap(color=self.theme.icon_hover_color)))
                return False
            elif et == QEvent.Leave:
                self.settings_btn.setIcon(
                    QIcon(self._gear_pixmap(color=self.theme.icon_color)))
                return False
        if et == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            if self._resize_dir is not None or self._drag_pos is not None:
                return True
            pos = self.mapFromGlobal(event.globalPosition().toPoint())
            direction = self._edge(pos)
            if direction is not None:
                # 角落区域与 footer 按钮重叠时,优先让按钮处理点击;
                # 边(非角)仍照常启动缩放。
                corners = ("topleft", "topright", "bottomleft", "bottomright")
                if isinstance(obj, QAbstractButton) and direction in corners:
                    return False
                self._begin_edge_resize(direction, event.globalPosition().toPoint())
                return True  # 消费,防止子控件把它当普通点击
        elif et == QEvent.MouseMove:
            if self._resize_dir is not None:
                if event.buttons() & Qt.LeftButton:
                    self._do_resize(event.globalPosition().toPoint())
                else:
                    self._reset_window_interaction()
                return True
            if not event.buttons() and self._drag_pos is None and self._dragged_task_id is None:
                pos = self.mapFromGlobal(event.globalPosition().toPoint())
                direction = self._edge(pos)
                self._apply_edge_cursor(direction)
        elif et == QEvent.MouseButtonRelease:
            if self._resize_dir is not None:
                self._reset_window_interaction()
                return True
        return super().eventFilter(obj, event)

    # ---- 边缘虚化(缓存成位图,避免每次重绘都画 14 层矢量图形)----
    def paintEvent(self, event):
        super().paintEvent(event)
        if self.width() <= 0 or self.height() <= 0:
            return
        p = QPainter(self)
        p.drawPixmap(0, 0, self._edge_fade_pixmap())
        # 沿容器外沿补一圈极细描边:低透明度便签放在纯白壁纸上也有干净边界
        strength = min(1.0, self.theme.bg_opacity / 180.0)
        alpha = int((28 if self.theme.is_dark else 24) * strength)
        if alpha > 0:
            base = 255 if self.theme.is_dark else 0
            cr = QRectF(self.container.geometry()).adjusted(0.5, 0.5, -0.5, -0.5)
            p.setPen(QPen(QColor(base, base, base, alpha), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(cr, 9.5, 9.5)
        p.end()

    def _screen_dpr(self):
        """窗口所在屏幕的设备像素比(副屏高DPI下图标不糊)。"""
        try:
            screen = (
                QApplication.screenAt(self.frameGeometry().center())
                or QApplication.primaryScreen()
            )
            return (screen.devicePixelRatio() if screen else None) or 1.0
        except Exception:
            return 1.0

    def _edge_fade_pixmap(self):
        """返回当前尺寸+主题下的羽化位图,命中缓存时直接复用。"""
        key = (self.width(), self.height(), id(self.theme))
        if self._fade_pixmap is not None and self._fade_key == key:
            return self._fade_pixmap
        dpr = self._screen_dpr()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        self._paint_edge_fade(p)
        p.end()
        self._fade_pixmap = pm
        self._fade_key = key
        return pm

    def _paint_edge_fade(self, p):
        """容器边缘向外逐渐虚化(羽化),替代硬阴影。

        从容器边缘向外画多层同心圆角矩形的"环带"(外扩矩形减去容器矩形),
        越往外 alpha 越低,形成背景色→透明的柔和过渡。
        环带画法保证容器内部不被叠加任何颜色,透明度与滑杆值一致。
        阴影统一用低透明度的深中性色,避免浅色主题在壁纸上晕出一圈白雾。
        """
        cr = QRectF(self.container.geometry())
        radius = 10.0
        fade = 7.0       # 虚化区域宽度(略小于 8px 外边距)
        layers = 14
        base = QColor(8, 10, 16) if self.theme.is_dark else QColor(20, 24, 36)
        # 羽化强度随背景透明度等比缩放:低透明度时不再残留一圈可见薄雾
        fade_strength = self.theme.bg_opacity / 255.0
        peak = 52 if self.theme.is_dark else 40
        p.setPen(Qt.NoPen)
        inner = QPainterPath()
        inner.addRoundedRect(cr, radius, radius)
        for i in range(layers, 0, -1):
            expand = fade * i / layers
            # 越贴近容器边缘越不透明,最外层趋近全透明
            alpha = int(peak * fade_strength * (1.0 - (i - 1) / layers))
            rect = cr.adjusted(-expand, -expand, expand, expand)
            r = radius + expand
            ring = QPainterPath()
            ring.addRoundedRect(rect, r, r)
            p.setBrush(QColor(base.red(), base.green(), base.blue(), alpha))
            p.drawPath(ring.subtracted(inner))  # 只画容器外的那圈环

    # ---- 加载 ----
    def _update_empty_hint(self):
        """无活跃任务时显示引导提示。"""
        self._empty_hint.setVisible(not self._active_items)

    def load_tasks(self):
        # 清理上次退出时残留的空任务(新建后未输入即退出所致)。
        # 只有「没有任何后代」时才永久删除:空任务要是挂着子项(哪怕是已完成、
        # 已经进了历史的),permanent_delete 会把后代一起抹掉,历史就没了。
        empty_ids = [
            task.id for task in self.store.active_tasks()
            if not task.text.strip() and not self.store.descendants(task.id)
        ]
        if empty_ids:
            self.store.permanent_delete(empty_ids)
        for task in self.store.ordered_active():
            self._add_item_widget(task, focus=False, animate=False)
        self._sync_tree()
        self.completed_panel.set_tasks(self.store.completed_entries())
        self._update_footer()
        self._update_empty_hint()

    def _add_item_widget(self, task, focus=True, animate=True, position=None):
        item = TaskItem(task)
        item.set_theme(self.theme)
        item.set_text_hidden(self._text_hidden)
        if self._locked:
            item.set_locked(True)
        item.completed.connect(self.on_complete)
        item.text_changed.connect(self.on_text_changed)
        item.delete_requested.connect(self.on_delete)
        item.collapse_toggled.connect(self.on_toggle_collapse)
        item.subtask_requested.connect(self.on_add_subtask)
        item.unparent_requested.connect(self.on_unparent_task)
        item.text_selected.connect(self._on_item_text_selected)
        item.drag_started.connect(self._on_task_drag_started)
        item.drag_moved.connect(self._on_task_drag_moved)
        item.drag_finished.connect(self._on_task_drag_finished)
        # 插到加号按钮之前(加号始终紧跟最后一个任务)
        if position is None:
            position = self.list_layout.indexOf(self._inline_add_btn)
        self.list_layout.insertWidget(position, item)
        self._active_items[task.id] = item
        if self._edge_watch_ready:
            self._watch_widget(item)  # 新任务行也纳入边缘检测
        if animate:
            self._fade_in(item)
        if focus:
            item.start_edit()
        self._update_empty_hint()
        return item

    def _on_item_text_selected(self, task_id):
        """同一时刻只保留一行的文字选中,避免多行同时高亮、Ctrl+C 不知复制哪一行。"""
        for tid, item in self._active_items.items():
            if tid != task_id and item.label.hasSelectedText():
                item.label.setSelection(0, 0)

    def _sync_tree(self):
        """按数据层顺序刷新行顺序、缩进、折叠箭头与可见性。

        列表布局里始终保留全部活跃行(折叠的子项只是隐藏,不是移除),
        这样布局索引与树序一一对应,拖拽和缩进都不用做索引换算。
        """
        tasks = self.store.ordered_active()
        ids = {task.id for task in tasks}
        for task in tasks:
            if task.id not in self._active_items:
                self._add_item_widget(task, focus=False, animate=True)
        for tid in list(self._active_items):
            if tid not in ids:
                item = self._active_items.pop(tid)
                self.list_layout.removeWidget(item)
                item.deleteLater()

        for index, task in enumerate(tasks):
            item = self._active_items[task.id]
            current = self.list_layout.itemAt(index)
            if current is not None and current.widget() is item:
                continue
            self.list_layout.removeWidget(item)
            self.list_layout.insertWidget(index, item)

        for task in tasks:
            item = self._active_items[task.id]
            children = self.store.active_children(task.id)
            parent = self.store.get(task.parent_id) if task.parent_id else None
            item.set_tree_state(
                1 if task.parent_id else 0,
                bool(children),
                task.collapsed,
            )
            item.setVisible(not (parent is not None and parent.collapsed))

        collapsed_parents = {
            task.parent_id for task in tasks
            if task.parent_id and self.store.get(task.parent_id) is not None
            and self.store.get(task.parent_id).collapsed
        }
        visible_tasks = [t for t in tasks if t.parent_id not in collapsed_parents]
        for task in tasks:
            self._active_items[task.id]._show_separator = False
        for i, task in enumerate(visible_tasks):
            # 分割线画在每组最后一个可见行底部:子项展开时移到末位子项下,
            # 折叠时自然回到父项下,避免线夹在父项和它自己的子项中间。
            is_last_of_group = (
                i + 1 == len(visible_tasks) or not visible_tasks[i + 1].parent_id
            )
            item = self._active_items[task.id]
            item._show_separator = is_last_of_group
            item.update()
        self.list_widget.updateGeometry()
        self.list_layout.invalidate()
        self.list_layout.activate()
        # 先让父布局按真实宽度摆好各行,再同步算一遍行高并统一重排:
        # 避免每行各用 singleShot(0) 延迟改高造成的相邻行重叠 1px 与滚动条延迟刷新。
        for task in visible_tasks:
            self._active_items[task.id].fit_height_now()
        self.list_widget.updateGeometry()
        self.list_layout.invalidate()
        self.list_layout.activate()
        self.scroll.updateGeometry()
        self._update_empty_hint()

    def _fade_in(self, item):
        """新任务行淡入,完成后移除特效减少渲染开销。"""
        effect = QGraphicsOpacityEffect(item)
        effect.setOpacity(0)
        item.setGraphicsEffect(effect)
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: item.setGraphicsEffect(None))
        item._fade_anim = anim  # 持有引用,防止动画被提前回收
        anim.start()

    # ---- 操作 ----
    def add_task(self):
        if self._locked:
            return
        task = self.store.add("")
        self._add_item_widget(task, focus=True)
        self._sync_tree()

    def on_complete(self, task_id):
        task = self.store.get(task_id)
        if task is None:
            return
        children = self.store.active_children(task_id)
        if task.text.strip() == "" and not children:
            # 空任务:直接删除,不进已完成栏
            self.on_delete(task_id, permanent=True)
            return
        self.store.complete(task_id)
        self._sync_tree()
        self.completed_panel.set_tasks(self.store.completed_entries())
        self._sync_expanded_panel_height()
        self._update_footer()
        self._refresh_history_window()

    def on_restore(self, task_id):
        self.store.restore(task_id)
        self.completed_panel.set_tasks(self.store.completed_entries())
        self._sync_expanded_panel_height()
        self._sync_tree()
        self._update_footer()
        self._refresh_history_window()

    def on_text_changed(self, task_id, text):
        self.store.update_text(task_id, text)

    def _on_save_error(self, message):
        """写盘失败时提示一次(不抛异常触发崩溃框);恢复成功后重置,便于再提示。"""
        if not message:
            self._save_error_shown = False
            return
        if self._save_error_shown:
            return
        self._save_error_shown = True
        dialogs.warning(
            self, t("app.data_warning"), t("app.save_failed", error=message),
        )

    # ---- 层级操作 ----
    def on_toggle_collapse(self, task_id):
        if self._locked:
            return
        if self.store.toggle_collapse(task_id) is None:
            return
        self._sync_tree()

    def on_add_subtask(self, task_id):
        """行尾加号:给这条任务新建子项,并直接进入编辑。"""
        if self._locked:
            return
        parent = self.store.get(task_id)
        if parent is None or parent.parent_id:
            return      # 只支持两层
        task = self.store.add("", parent_id=task_id)
        self._sync_tree()
        item = self._active_items.get(task.id)
        if item is None:
            return
        item.start_edit()
        self._reveal_item(item)

    def on_unparent_task(self, task_id):
        """右键「移出分组」:把子项提为顶层任务,放在原分组后面。"""
        if self._locked:
            return
        if self.store.unparent(task_id) is None:
            return
        self._sync_tree()

    def _reveal_item(self, item):
        """把刚建的行滚进可视区:子项可能落在窗口下方看不见。"""
        def reveal():
            try:
                self.scroll.ensureWidgetVisible(item, 0, 12)
            except RuntimeError:
                pass    # 行已被删掉(新建后没输入内容)

        QTimer.singleShot(0, reveal)

    def _ordered_task_items(self):
        return [
            self.list_layout.itemAt(index).widget()
            for index in range(self.list_layout.count())
            if isinstance(self.list_layout.itemAt(index).widget(), TaskItem)
        ]

    def _on_task_drag_started(self, task_id, global_pos):
        if self._locked or task_id not in self._active_items:
            return
        # 任务拖拽与窗口移动/缩放互斥:清掉可能残留的窗口状态与边缘缩放光标
        self._drag_pos = None
        self._resize_dir = None
        self._apply_edge_cursor(None)
        self._dragged_task_id = task_id
        self._task_drag_global_pos = global_pos
        self._task_drag_order_changed = False
        self._drag_origin_parents = {
            t.id: t.parent_id for t in self.store.active_tasks()
        }
        self._task_drag_scroll_timer.start()

    def _on_task_drag_moved(self, task_id, global_pos):
        if task_id != self._dragged_task_id:
            return
        self._task_drag_global_pos = global_pos
        self._reorder_dragged_task(global_pos)

    def _dragged_block(self):
        """被拖拽的行连同它的子行:折叠时子行也得跟着走,否则结构会散。"""
        dragged_id = self._dragged_task_id
        if dragged_id is None:
            return []
        block = []
        for task in [self.store.get(dragged_id)] + self.store.children_of(dragged_id):
            if task is None:
                continue
            item = self._active_items.get(task.id)
            if item is not None:
                block.append(item)
        return block

    def _drag_signature(self):
        return [(item.task.id, item.level) for item in self._ordered_task_items()]

    @staticmethod
    def _after_group_anchor(items, block, parent_id):
        """返回排在 group parent_id 整组(含隐藏子项)之后的第一个布局行;无则 None。"""
        rest = [item for item in items if item not in block]
        last_index = -1
        for index, item in enumerate(rest):
            if item.task.id == parent_id or item.task.parent_id == parent_id:
                last_index = index
        if last_index < 0:
            return None
        if last_index + 1 < len(rest):
            return rest[last_index + 1]
        return None

    def _drop_slot(self, items, block, pointer_y):
        """算出插入位置:(插到哪一行之前, 新层级);anchor 为 None 表示插到列表末尾。

        子项拖拽规则:
        - 子项 level 始终为 1,上下拖动只在本组子项间排序,不会被甩成顶层任务;
        - 落在某条可见子项附近 -> 归入这条子项所在组并插到对应位置;
        - 落在另一个主任务标题行上 -> 归入该主任务(含空主任务、折叠主任务)组末尾,
          所以子项随时拖回任一主任务行就能归组,不会出现"回不去";
        - 想变成顶层任务走右键「移出分组」(store.unparent)。
        """
        visible = [item for item in items if item not in block and item.isVisible()]
        boundary = len(visible)
        for index, item in enumerate(visible):
            if pointer_y < item.geometry().center().y():
                boundary = index
                break
        anchor = visible[boundary] if boundary < len(visible) else None
        prev = visible[boundary - 1] if boundary > 0 else None

        dragged = block[0]
        if dragged.level == 1 and dragged.task.parent_id:
            # 列表首行上方/末行下方的空白区不属于任何任务行:保持当前位置与分组不动
            in_top_blank = (
                prev is None
                and anchor is not None
                and pointer_y < anchor.geometry().top()
            )
            in_bottom_blank = (
                anchor is None
                and prev is not None
                and pointer_y > prev.geometry().bottom()
            )
            if in_top_blank or in_bottom_blank:
                last_block_at = max(items.index(w) for w in block)
                rest = [item for item in items if item not in block]
                keep_anchor = next(
                    (item for item in rest if items.index(item) > last_block_at),
                    None,
                )
                return keep_anchor, 1
            if anchor is not None and anchor.level == 1:
                return anchor, 1
            if prev is not None and prev.level == 1:
                return anchor, 1
            # 到这里插入槽两侧都不是可见子项(夹在两个主任务标题之间):
            # 子项 level 永远为 1,不会变成顶层任务;落在哪个标题行就归哪个组。
            if prev is not None and pointer_y <= prev.geometry().bottom():
                return anchor, 1
            if prev is None and anchor is not None and pointer_y >= anchor.geometry().top():
                return self._after_group_anchor(items, block, anchor.task.id), 1
            # 其余缝隙按当前位置承接,不乱跳组
            last_block_at = max(items.index(w) for w in block)
            rest = [item for item in items if item not in block]
            keep_anchor = next(
                (item for item in rest if items.index(item) > last_block_at),
                None,
            )
            return keep_anchor, 1

        last_block_at = max(items.index(widget) for widget in block)
        current_next = next(
            (item for item in visible if items.index(item) > last_block_at),
            None,
        )
        if anchor is current_next:
            return anchor, block[0].level

        if prev is None:
            level = 0
        elif prev.level == 1:
            # 插在某个子项下面:仍属这一组的子项区(含组末尾)
            level = 1
        elif anchor is not None and anchor.level == 1:
            # 紧贴父项标题下面、第一个子项上面:归入这一组
            level = 1
        else:
            level = 0
            # 放在没有可见子项的主任务(空主任务/折叠主任务)标题行下半部:加入该组
            if prev is not None and prev.level == 0:
                on_prev_row = (
                    pointer_y < anchor.geometry().top()
                    if anchor is not None
                    else pointer_y <= prev.geometry().bottom()
                )
                if on_prev_row:
                    level = 1

        # 带子项的块只能在顶层移动:落到子项区就插到该组之前(或列表末尾)
        if level > 0 and len(block) > 1:
            level = 0
            if anchor is not None and anchor.level == 1:
                group_id = anchor.task.parent_id
                anchor = next(
                    (item for item in visible if item.task.id == group_id), None
                )
        return anchor, level

    def _reorder_dragged_task(self, global_pos):
        block = self._dragged_block()
        if not block:
            return
        dragged = block[0]
        items = self._ordered_task_items()
        if dragged not in items:
            return

        before = self._drag_signature()
        pointer_y = self.list_widget.mapFromGlobal(global_pos).y()
        anchor, level = self._drop_slot(items, block, pointer_y)

        rest = [widget for widget in items if widget not in block]
        insert_at = rest.index(anchor) if anchor is not None and anchor in rest else len(rest)
        new_order = rest[:insert_at] + list(block) + rest[insert_at:]
        if new_order != items:
            for widget in new_order:
                self.list_layout.removeWidget(widget)
            for index, widget in enumerate(new_order):
                self.list_layout.insertWidget(index, widget)
            self.list_layout.activate()
        dragged.set_level(level)
        # 标志必须"一旦变过就保持":真实拖动是一小步一小步移动的,最后几步
        # 往往不改变顺序,若每次都覆盖成 False,松手时就会丢掉整次拖动。
        if self._drag_signature() != before:
            self._task_drag_order_changed = True

    def _auto_scroll_task_drag(self):
        if self._dragged_task_id is None or self._task_drag_global_pos is None:
            self._task_drag_scroll_timer.stop()
            return
        viewport = self.scroll.viewport()
        pos = viewport.mapFromGlobal(self._task_drag_global_pos)
        margin = 28
        delta = 0
        if pos.y() < margin:
            delta = -12
        elif pos.y() > viewport.height() - margin:
            delta = 12
        if delta == 0:
            return
        bar = self.scroll.verticalScrollBar()
        old_value = bar.value()
        bar.setValue(old_value + delta)
        if bar.value() != old_value:
            self._reorder_dragged_task(self._task_drag_global_pos)

    def _on_task_drag_finished(self, task_id):
        if task_id != self._dragged_task_id:
            return
        self._task_drag_scroll_timer.stop()
        if self._task_drag_order_changed:
            rows = [(item.task.id, item.level) for item in self._ordered_task_items()]
            self.store.apply_tree_layout(rows)
            # 拖进折叠父项的新子项要展开父项让人立刻看见(与新建子项一致)
            expand_changed = False
            for task in self.store.active_tasks():
                if (
                    task.parent_id
                    and task.parent_id != self._drag_origin_parents.get(task.id)
                ):
                    parent = self.store.get(task.parent_id)
                    if parent is not None and parent.collapsed:
                        parent.collapsed = False
                        expand_changed = True
            if expand_changed:
                self.store.save()
        self._dragged_task_id = None
        self._task_drag_global_pos = None
        self._task_drag_order_changed = False
        self._drag_origin_parents = {}
        self._sync_tree()

    def on_delete(self, task_id, permanent=False):
        task = self.store.get(task_id)
        # 从未有过内容的任务(如点 + 后未输入直接取消)不留历史记录;
        # 但它要是还有后代(含已完成/已删除的子项),就不能永久删除——
        # permanent_delete 会连后代一起抹掉,把历史里的子项也带走
        if (
            task is not None
            and task.text.strip() == ""
            and not self.store.descendants(task_id)
        ):
            permanent = True
        if permanent:
            deleted = self.store.permanent_delete([task_id])
        else:
            deleted = [self.store.delete(task_id)]
        if not deleted or deleted[0] is None:
            return
        self._sync_tree()
        # 已完成任务删除后也要刷新面板
        self.completed_panel.set_tasks(self.store.completed_entries())
        self._sync_expanded_panel_height()
        self._update_footer()
        self._refresh_history_window()

    # ---- 已完成面板展开/折叠(向下扩展窗口高度,不挤压任务列表)----
    def toggle_completed(self):
        if not self._completed_expanded:
            self._collapsed_h = self.height()
            self._completed_expanded = True
            self.completed_panel.setVisible(True)
            self._expanded_panel_h = min(PANEL_H, self.completed_panel.content_height())
            self.completed_panel.setFixedHeight(self._expanded_panel_h)
            self.resize(self.width(), self._collapsed_h + self._expanded_panel_h)
            self._keep_expanded_panel_on_screen()
        else:
            self._completed_expanded = False
            self.completed_panel.setVisible(False)
            # 用户可能在展开状态下调整过高度，应保留这次调整。
            self._collapsed_h = max(MIN_H, self.height() - self._expanded_panel_h)
            self.resize(self.width(), self._collapsed_h)
            if self._panel_lift:
                self.move(self.x(), self.y() + self._panel_lift)
            self._panel_lift = 0
            self.completed_panel.setMinimumHeight(0)
            self.completed_panel.setMaximumHeight(PANEL_H)
        self._update_footer()

    def _sync_expanded_panel_height(self):
        if not self._completed_expanded:
            return
        old_height = self._expanded_panel_h
        self._expanded_panel_h = min(PANEL_H, self.completed_panel.content_height())
        self.completed_panel.setFixedHeight(self._expanded_panel_h)
        self.resize(
            self.width(),
            max(MIN_H, self.height() + self._expanded_panel_h - old_height),
        )
        if self._expanded_panel_h < old_height and self._panel_lift:
            drop = min(self._panel_lift, old_height - self._expanded_panel_h)
            self.move(self.x(), self.y() + drop)
            self._panel_lift -= drop
        self._keep_expanded_panel_on_screen()

    def _keep_expanded_panel_on_screen(self):
        screen = (
            QApplication.screenAt(self.frameGeometry().center())
            or QApplication.primaryScreen()
        )
        if screen is None:
            return
        available = screen.availableGeometry()
        overflow = max(0, self.frameGeometry().bottom() - available.bottom())
        if overflow:
            lift = min(overflow, max(0, self.y() - available.top()))
            self.move(self.x(), self.y() - lift)
            self._panel_lift += lift

    def _restore_window_geometry(self):
        width = self.settings.window_width or 320
        height = self.settings.window_height or 460
        x = self.settings.window_x
        y = self.settings.window_y
        if x is None or y is None:
            self.resize(width, height)
            return
        primary = QApplication.primaryScreen()
        target = next(
            (screen for screen in QApplication.screens()
             if screen.availableGeometry().contains(x, y)),
            primary,
        )
        if target is None:
            self.setGeometry(x, y, width, height)
            return
        available = target.availableGeometry()
        width = min(max(MIN_W, width), available.width())
        height = min(max(MIN_H, height), available.height())
        x = min(max(x, available.left()), available.right() - width + 1)
        y = min(max(y, available.top()), available.bottom() - height + 1)
        self.setGeometry(x, y, width, height)

    def _footer_text(self):
        n = len(self.store.completed_tasks())
        return t("main.completed_count", n=n)

    def _update_footer(self):
        self.footer_btn.setText(self._footer_text())
        # chevron 图标:折叠朝右 >,展开朝下 v;颜色与 footer 字体一致
        self.footer_btn.setIcon(QIcon(self._chevron_pixmap(self._chevron_dir())))

    def _chevron_dir(self):
        return "down" if self._completed_expanded else "right"

    def _chevron_pixmap(self, direction, size=14, color=None):
        """用 QPainter 画矢量 chevron:浮点坐标严格对称 + 按所在屏幕 DPR 高清渲染,不糊。"""
        if color is None:
            color = self.theme.icon_color
        dpr = self._screen_dpr()
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        pen = p.pen()
        pen.setColor(color)
        pen.setWidthF(max(1.5, size * 0.16))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)

        cx = cy = size / 2.0
        off = size * 0.20    # 顶点相对中心的横向偏移
        off2 = size * 0.32   # 两臂展开的纵向偏移
        if direction == "down":
            p.drawLine(QPointF(cx - off2, cy - off), QPointF(cx, cy + off))
            p.drawLine(QPointF(cx, cy + off), QPointF(cx + off2, cy - off))
        else:  # right
            p.drawLine(QPointF(cx - off, cy - off2), QPointF(cx + off, cy))
            p.drawLine(QPointF(cx + off, cy), QPointF(cx - off, cy + off2))
        p.end()
        return pm

    def _gear_pixmap(self, size=16, color=None):
        """画设置图标:凹边削角六边形螺母 + 中心圆孔,DPR 高清渲染。

        沿用原来的六边形螺母造型(上下为角、六条边微内凹、六个角削出小平面),
        线宽与圆孔比例调到和顶栏锁/钉/眼睛图标一致的视觉粗细。
        """
        if color is None:
            color = self.theme.icon_color
        dpr = self._screen_dpr()
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        cx = cy = size / 2.0
        center = QPointF(cx, cy)
        hex_r = size * 0.43
        stroke_w = max(1.2, size * 0.094)  # 16px 图标下约 1.5px,与顶栏图标一致
        chamfer = size * 0.095
        depth = size * 0.11
        verts = [
            QPointF(
                cx + math.cos(math.radians(90 + i * 60)) * hex_r,
                cy + math.sin(math.radians(90 + i * 60)) * hex_r,
            )
            for i in range(6)
        ]
        path = QPainterPath()
        path.moveTo(_on_segment(verts[0], verts[1], chamfer))
        for i in range(6):
            a = verts[i]
            b = verts[(i + 1) % 6]
            nxt = verts[(i + 2) % 6]
            mid = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
            path.quadTo(_on_segment(mid, center, depth), _on_segment(b, a, chamfer))
            path.lineTo(_on_segment(b, nxt, chamfer))
        path.closeSubpath()
        pen = QPen(color, stroke_w)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawEllipse(center, size * 0.115, size * 0.115)
        p.end()
        return pm

    # ---- 设置 ----
    def open_settings(self):
        win = getattr(self, "_settings_win", None)
        if win is not None:
            # 窗口已存在(可能只是被关闭隐藏),直接显示
            win.show()
            win.raise_()
            win.activateWindow()
            self._sync_floating_topmost()
            return
        # 不挂父窗口:挂父窗口会被系统当成"附属窗口",永远压在便签上面,
        # 点主窗口也顶不到最前(见 issue:三窗口叠放时主窗口无法置顶)。
        win = SettingsWindow(self.settings)
        win.changed.connect(self._on_settings_changed)
        win.history_requested.connect(self.open_history)
        self._settings_win = win
        self._place_floating(win)
        win.show()
        self._sync_floating_topmost()

    def open_history(self):
        win = getattr(self, "_history_win", None)
        if win is None:
            win = HistoryWindow(self.store)
            win.changed.connect(self._reload_task_views)
            self._history_win = win
            self._place_floating(win)
        win.refresh()
        win.set_text_hidden(self._text_hidden)
        win.set_locked(self._locked)
        win.show()
        win.raise_()
        win.activateWindow()
        self._sync_floating_topmost()

    def _refresh_history_window(self):
        """历史窗口开着时立刻同步:主窗口里完成/删除的任务要马上出现在历史里。"""
        win = getattr(self, "_history_win", None)
        if win is not None and win.isVisible():
            win.refresh()

    def _reload_task_views(self):
        for item in self._active_items.values():
            self.list_layout.removeWidget(item)
            item.deleteLater()
        self._active_items.clear()
        for task in self.store.ordered_active():
            self._add_item_widget(task, focus=False, animate=False)
        self._sync_tree()
        self.completed_panel.set_tasks(self.store.completed_entries())
        self._sync_expanded_panel_height()
        self._update_footer()

    def _on_settings_changed(self):
        """设置变动立即预览，短时间内的连续磁盘写入合并保存。"""
        self.apply_theme()
        self._settings_dirty = True
        self._settings_save_timer.start()

    def _snapshot_geometry(self):
        """把当前窗口位置/大小写入 settings(展开态折算回折叠态)。"""
        saved_height = self.height()
        saved_y = self.y()
        if self._completed_expanded:
            saved_height = max(MIN_H, saved_height - self._expanded_panel_h)
            saved_y += self._panel_lift
        self.settings.window_x = self.x()
        self.settings.window_y = saved_y
        self.settings.window_width = self.width()
        self.settings.window_height = saved_height

    def _flush_settings_save(self):
        if not self._settings_dirty:
            return
        self._settings_save_timer.stop()
        try:
            self.settings.save(self._settings_path)
        except OSError:
            # 保留 dirty 标记,下次改动或退出时再试,不抛进 Qt 定时器触发崩溃弹窗
            return
        self._settings_dirty = False

    def _save_settings_on_quit(self):
        """退出前强制保存一次。

        菜单"退出"走 QApplication.quit(),不触发 closeEvent,
        若只依赖 closeEvent,窗口位置/大小会丢失。
        """
        # 后台线程(检查更新)还在跑的话要先等它,否则进程退出时会 abort
        win = getattr(self, "_settings_win", None)
        if win is not None:
            win.wait_for_background_tasks()
        self._snapshot_geometry()
        self._settings_dirty = True
        self._flush_settings_save()

    def apply_theme(self):
        """重新从 settings 生成主题并刷新所有 UI。"""
        self.theme = self.settings.to_theme()
        t = self.theme
        # 容器 QSS 与菜单 QSS
        self.container.setStyleSheet(build_qss(t))
        self.setStyleSheet(_main_menu_qss(t))
        # 全局字体
        self.setFont(QFont(t.font_family, 10))
        # 顶栏小圆点与图标按钮
        self.header.brand_dot.set_theme(t)
        self.header.lock_btn.set_theme(t)
        self.header.pin_btn.set_theme(t)
        self.header.eye_btn.set_theme(t)
        self._inline_add_btn.set_theme(t)
        # 齿轮图标
        self.settings_btn.setIcon(QIcon(self._gear_pixmap()))
        # chevron
        self._update_footer()
        # 任务项
        for item in self._active_items.values():
            item.set_theme(t)
        # 已完成面板
        self.completed_panel.set_theme(t)
        # 主题变了,羽化缓存失效
        self._fade_pixmap = None
        self._fade_key = None
        # 边缘虚化重画
        self.update()

    # ---- 锁定/解锁 ----
    def set_locked(self, locked):
        self._locked = locked
        # 锁头位置固定在右上角;锁上时先显示,鼠标移出窗口再隐藏(见 leaveEvent)
        self.header.lock_btn.set_locked(locked)
        for btn in self._header_icon_btns():
            btn.setVisible(True)
        self._inline_add_btn.setVisible(not locked)
        self.footer_bar.setVisible(not locked)
        self.scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarAlwaysOff if locked else Qt.ScrollBarAsNeeded,
        )
        if locked and self._completed_expanded:
            self.toggle_completed()  # 锁定时收起已完成面板
        for item in list(self._active_items.values()):
            item.set_locked(locked)
        hwin = getattr(self, "_history_win", None)
        if hwin is not None:
            hwin.set_locked(locked)

    def unlock(self):
        self.set_locked(False)

    def toggle_locked(self):
        self.set_locked(not self._locked)

    def _header_icon_btns(self):
        """顶部栏右侧图标按钮组(锁定态下随鼠标进出统一显隐)。"""
        return (self.header.pin_btn, self.header.eye_btn, self.header.lock_btn)

    # ---- 图钉置顶 ----
    def _apply_topmost_native(self, pinned):
        """Windows 原生改 z-order(不重建窗口、不闪烁)。不可用时返回 False。"""
        return _set_native_topmost(self, pinned)

    def _sync_floating_topmost(self):
        """设置/历史窗口不挂主窗口,置顶态得手动同步,否则会被便签盖住。"""
        for win in (
            getattr(self, "_settings_win", None),
            getattr(self, "_history_win", None),
        ):
            if win is not None and win.isVisible():
                _set_native_topmost(win, self._always_on_top)

    def _place_floating(self, win):
        """把独立窗口摆在便签旁边:右侧优先,放不下改左侧,再夹进屏幕。"""
        screen = (
            QApplication.screenAt(self.frameGeometry().center())
            or QApplication.primaryScreen()
        )
        if screen is None:
            return
        area = screen.availableGeometry()
        hint = win.sizeHint()
        w = max(win.width(), hint.width())
        h = max(win.height(), hint.height())
        gap = 12
        x = self.frameGeometry().right() + gap
        if x + w > area.right():
            x = self.frameGeometry().left() - gap - w
        x = min(max(x, area.left()), area.right() - w + 1)
        y = min(max(self.y(), area.top()), area.bottom() - h + 1)
        win.move(x, y)

    def showEvent(self, event):
        """每次窗口(重)显示后按当前置顶设置校正层级。

        覆盖最小化还原、隐藏重显等场景,避免状态丢失或残留。
        """
        super().showEvent(event)
        self._apply_topmost_native(self._always_on_top)

    def set_always_on_top(self, pinned):
        """切换窗口置顶;状态写入 settings 跨重启保持。

        Windows 上直接走原生 SetWindowPos 改 z-order,避免
        setWindowFlags 重建窗口导致的整界面闪烁;非 Windows 退回重建方式。
        """
        self.settings.always_on_top = pinned
        self._always_on_top = pinned
        self.header.pin_btn.set_pinned(pinned)
        if not self._apply_topmost_native(pinned):
            # 非 Windows(或窗口尚未显示):重建窗口标志兼容
            flags = Qt.FramelessWindowHint
            if pinned:
                flags |= Qt.WindowStaysOnTopHint
            was_visible = self.isVisible()
            geo = self.geometry()
            self.setWindowFlags(flags)
            self.setGeometry(geo)
            if was_visible:
                self.show()
        # 独立窗口跟着一起置顶/取消置顶
        self._sync_floating_topmost()
        self._settings_dirty = True
        self._settings_save_timer.start()

    # ---- 隐藏任务文本(隐私模式) ----
    def set_text_hidden(self, hidden):
        """全视图同步掩码:主列表、已完成面板、历史窗口。"""
        self._text_hidden = hidden
        self.header.eye_btn.set_hidden(hidden)
        # 开启掩码时处于编辑态的行会提交并退出编辑(空任务可能连带自删),遍历快照
        for item in list(self._active_items.values()):
            item.set_text_hidden(hidden)
        self.completed_panel.set_text_hidden(hidden)
        # 掩码替换掉了长文本,面板高度得跟着重算,否则会空出一截
        self._sync_expanded_panel_height()
        win = getattr(self, "_history_win", None)
        if win is not None:
            win.set_text_hidden(hidden)

    def toggle_text_hidden(self):
        self.set_text_hidden(not self._text_hidden)

    def show_header_menu(self, global_pos):
        """上方栏右键菜单(锁定态不弹,见 HeaderBar)。

        任务栏按钮摘掉后 showMinimized 会让窗口再也找不回来,
        改为隐藏到托盘。
        """
        menu = QMenu(self)
        menu.addAction(t("main.menu_quit"), self.request_quit)
        if self._can_hide_to_tray:
            menu.addAction(t("main.menu_hide_tray"), self.hide)
        else:
            menu.addAction(t("main.menu_minimize"), self.showMinimized)
        menu.exec(global_pos)

    # ---- 边缘 8 方向 resize ----
    def _edge(self, pos):
        if self._locked:          # 锁定后不允许调整窗口大小
            return None
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        # 角:用更大的 CORNER 范围优先判定,便于命中对角缩放
        left_c = x < CORNER
        right_c = x > w - CORNER
        top_c = y < CORNER
        bottom_c = y > h - CORNER
        if top_c and left_c:
            return "topleft"
        if top_c and right_c:
            return "topright"
        if bottom_c and left_c:
            return "bottomleft"
        if bottom_c and right_c:
            return "bottomright"
        # 边:用较窄的 EDGE 范围
        if x < EDGE:
            return "left"
        if x > w - EDGE:
            return "right"
        if y < EDGE:
            return "top"
        if y > h - EDGE:
            return "bottom"
        return None

    def _apply_edge_cursor(self, direction):
        """用应用级 override 光标,确保能盖过 footer 等子控件自带的光标。"""
        if direction is not None:
            cur = QCursor(self._cursor_for(direction))
            if self._cursor_overriding:
                QApplication.changeOverrideCursor(cur)
            else:
                QApplication.setOverrideCursor(cur)
                self._cursor_overriding = True
        elif self._cursor_overriding:
            QApplication.restoreOverrideCursor()
            self._cursor_overriding = False

    def _cursor_for(self, direction):
        if direction in ("left", "right"):
            return Qt.SizeHorCursor
        if direction in ("top", "bottom"):
            return Qt.SizeVerCursor
        if direction in ("topleft", "bottomright"):
            return Qt.SizeFDiagCursor
        if direction in ("topright", "bottomleft"):
            return Qt.SizeBDiagCursor
        return Qt.ArrowCursor

    def _do_resize(self, global_pos):
        if self._resize_start_geo is None or self._resize_origin is None:
            return
        # 用户手动改过窗口,之前为展开面板自动让出的位移就失效了
        self._panel_lift = 0
        g = self._resize_start_geo
        dx = global_pos.x() - self._resize_origin.x()
        dy = global_pos.y() - self._resize_origin.y()
        d = self._resize_dir
        x, y, w, h = g.x(), g.y(), g.width(), g.height()
        if "left" in d:
            new_w = max(MIN_W, w - dx)
            x = g.x() + (w - new_w)
            w = new_w
        if "right" in d:
            w = max(MIN_W, w + dx)
        if "top" in d:
            new_h = max(MIN_H, h - dy)
            y = g.y() + (h - new_h)
            h = new_h
        if "bottom" in d:
            h = max(MIN_H, h + dy)
        self.setGeometry(x, y, w, h)

    # ---- 托盘常驻 ----
    def attach_tray(self, tray):
        """由 main.py 在确认托盘可用后调用;必须早于首次 show()。"""
        self.tray = tray
        self._can_hide_to_tray = True
        self._taskbar_hidden = self._apply_tool_window_exstyle()

    def _apply_tool_window_exstyle(self) -> bool:
        """摘掉任务栏按钮与 Alt+Tab 项。

        不用 Qt.Tool:setWindowFlags 会重建原生窗口,与本文件
        "置顶走原生 SetWindowPos、不碰 Qt 标志"的设计冲突。
        任务栏按钮在 show() 时按当时的扩展样式创建,所以必须先改样式。
        """
        if _user32 is None:
            return False
        get_style = getattr(_user32, "GetWindowLongPtrW", _user32.GetWindowLongW)
        set_style = getattr(_user32, "SetWindowLongPtrW", _user32.SetWindowLongW)
        get_style.restype = ctypes.c_ssize_t
        get_style.argtypes = [ctypes.c_void_p, ctypes.c_int]
        set_style.restype = ctypes.c_ssize_t
        set_style.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]

        hwnd = int(self.winId())  # 强制创建 HWND,但不会显示窗口
        style = get_style(hwnd, GWL_EXSTYLE)
        set_style(hwnd, GWL_EXSTYLE, style | WS_EX_TOOLWINDOW)
        # 让扩展样式立即生效:不移动、不改尺寸、不改 z-order
        _user32.SetWindowPos(
            hwnd, None, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
            | SWP_FRAMECHANGED,
        )
        return True

    def wake(self):
        """从托盘或第二个实例唤起窗口(最小化时先还原)。"""
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def request_quit(self):
        """唯一退出入口;不隐藏托盘图标会在 Windows 上留下幽灵图标。"""
        self._quitting = True
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        """关闭即隐藏到托盘;只有 request_quit() 或托盘不可用时才真退出。"""
        hiding = self._can_hide_to_tray and not self._quitting
        for attr in ("_settings_win", "_history_win"):
            win = getattr(self, attr, None)
            if win is None:
                continue
            if hiding:
                win.hide()
            else:
                win.close()
        self._snapshot_geometry()
        self._settings_dirty = True
        self._flush_settings_save()
        # 不复位会把 resize 光标留在应用级,窗口隐藏后整个桌面光标都不对;
        # 同时收起可能进行到一半的任务拖拽,释放它的握拳 override 光标
        self._reset_window_interaction()
        for item in list(self._active_items.values()):
            if item._press_global_pos is not None or item._dragging:
                item._finish_drag_gesture()
        if hiding:
            event.ignore()
            self.hide()
            return
        event.accept()
        super().closeEvent(event)
        QApplication.quit()  # main.py 关了 quitOnLastWindowClosed

    # ---- 拖动窗口(点标题栏/列表底部空白等非任务区拖动) + 边缘 resize----
    def _begin_edge_resize(self, direction, global_pos):
        self._resize_dir = direction
        self._resize_start_geo = self.frameGeometry()
        self._resize_origin = global_pos
        self._apply_edge_cursor(direction)
        # 显式把后续鼠标事件抓给主窗口:即使拖出窗口或在透明外圈松开,
        # release 也保证送达,不会残留 _resize_dir 或缩放光标。
        self.grabMouse()

    def _reset_window_interaction(self):
        had_grab = QWidget.mouseGrabber() is self
        self._drag_pos = None
        self._resize_dir = None
        self._resize_start_geo = None
        self._resize_origin = None
        if had_grab:
            self.releaseMouse()
        self._apply_edge_cursor(None)

    def event(self, event):
        et = event.type()
        if et == QEvent.UngrabMouse and (
            self._resize_dir is not None or self._drag_pos is not None
        ):
            # 抓取被外部夺走(弹出菜单、其它应用抢鼠标等):直接收尾,不残留状态
            self._drag_pos = None
            self._resize_dir = None
            self._resize_start_geo = None
            self._resize_origin = None
            self._apply_edge_cursor(None)
        elif et == QEvent.WindowDeactivate and (
            self._resize_dir is not None or self._drag_pos is not None
        ):
            self._reset_window_interaction()
        return super().event(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            direction = self._edge(event.position())
            global_pos = event.globalPosition().toPoint()
            if direction is not None:
                self._begin_edge_resize(direction, global_pos)
                event.accept()
                return
            if self._dragged_task_id is None and self._resize_dir is None:
                self._drag_pos = global_pos - self.frameGeometry().topLeft()
                self.grabMouse()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_dir is not None:
            if event.buttons() & Qt.LeftButton:
                self._do_resize(event.globalPosition().toPoint())
            else:
                self._reset_window_interaction()
            event.accept()
            return
        if self._drag_pos is not None:
            if event.buttons() & Qt.LeftButton:
                # 用户自己拖过窗口后,之前为展开面板自动上移的量就失效了
                self._panel_lift = 0
                self.move(event.globalPosition().toPoint() - self._drag_pos)
            else:
                self._reset_window_interaction()
            event.accept()
            return
        # 无按键:按是否在边缘更新光标
        if not event.buttons() and self._dragged_task_id is None:
            direction = self._edge(event.position())
            self._apply_edge_cursor(direction)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._reset_window_interaction()
        super().mouseReleaseEvent(event)

    # ---- 锁定态:鼠标移出窗口隐藏锁头,移入再显示 ----
    def enterEvent(self, event):
        super().enterEvent(event)
        if self._locked:
            for btn in self._header_icon_btns():
                btn.setVisible(True)


    def leaveEvent(self, event):
        super().leaveEvent(event)
        # 锁定时鼠标移出窗口即隐藏图标按钮(移入时 enterEvent 再显示)
        if self._locked:
            for btn in self._header_icon_btns():
                btn.setVisible(False)
        # 鼠标真正离开窗口且不在缩放中时,复位 resize 光标
        if self._resize_dir is None:
            self._apply_edge_cursor(None)
