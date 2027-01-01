"""窗口外观补充:Windows 深色标题栏/圆角、菜单与弹窗的统一深色样式。

应用内各窗口(便签、设置、历史)本身已经深色,若任由系统弹出默认浅色标题栏、
白色下拉补全列表或灰白菜单,观感会非常割裂。这里集中处理这些"边角外观",
全部失败静默降级(非 Windows、Win10 不支持某个 DWM 属性、offscreen 假句柄都不抛异常)。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QEvent, QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QPainter, QPen, QPixmap, QIcon
from PySide6.QtWidgets import (
    QApplication, QMenu, QMessageBox, QColorDialog, QProgressDialog,
    QWidget, QFrame, QLabel, QLayout, QVBoxLayout, QHBoxLayout,
)

from .i18n import t

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2


def apply_window_chrome(widget, caption_color: str | None = None) -> None:
    """给原生窗口设置深色标题栏与 Win11 圆角;不支持时静默跳过。

    只设置 USE_IMMERSIVE_DARK_MODE,不指定 DWMWA_CAPTION_COLOR:手动改标题栏底色
    会让系统放弃主题化按钮渲染(关闭叉号变成灰色小叉),原生深色标题栏自带亮白文字
    和正常按钮。最后发 SWP_FRAMECHANGED 让非客户区立即按新属性重绘。
    caption_color 参数保留仅为兼容旧调用签名,不再使用。
    """
    if sys.platform != "win32" or widget is None or not widget.isWindow():
        return
    try:
        import ctypes

        hwnd = int(widget.winId())
        if not hwnd:
            return
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        res = dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(DWMWA_USE_IMMERSIVE_DARK_MODE),
            ctypes.byref(dark),
            ctypes.sizeof(dark),
        )
        if res != 0:
            # Win10 1909 及更早的实验属性编号是 19
            dwm.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(19),
                ctypes.byref(dark),
                ctypes.sizeof(dark),
            )
        corner = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(DWMWA_WINDOW_CORNER_PREFERENCE),
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )
        # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
        ctypes.windll.user32.SetWindowPos(
            ctypes.c_void_p(hwnd), None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020,
        )
    except Exception:
        pass


def build_menu_qss(
    bg: str,
    fg: str,
    border: str,
    hover_bg: str,
    hover_fg: str,
    sep: str,
    disabled_fg: str,
) -> str:
    """统一风格的圆角右键/下拉菜单 QSS。"""
    return f"""
QMenu {{
    background: {bg};
    border: 1px solid {border};
    border-radius: 9px;
    padding: 5px;
}}
QMenu::item {{
    color: {fg};
    background: transparent;
    padding: 6px 24px 6px 12px;
    border-radius: 6px;
    font-size: 12px;
}}
QMenu::item:selected {{
    background: {hover_bg};
    color: {hover_fg};
}}
QMenu::item:disabled {{
    color: {disabled_fg};
    background: transparent;
}}
QMenu::separator {{
    height: 1px;
    background: {sep};
    margin: 4px 8px;
}}
"""


def dark_menu_qss() -> str:
    return build_menu_qss(
        bg="#26272f",
        fg="#e2e3ea",
        border="rgba(255,255,255,26)",
        hover_bg="rgba(94,160,255,48)",
        hover_fg="#ffffff",
        sep="rgba(255,255,255,18)",
        disabled_fg="#6c6d78",
    )


def build_tooltip_qss() -> str:
    return """
QToolTip {
    background: #26272f;
    color: #e6e7ee;
    border: 1px solid rgba(255,255,255,30);
    border-radius: 6px;
    padding: 5px 9px;
    font-size: 12px;
}
"""


def popup_list_qss() -> str:
    """下拉框/补全器弹出列表样式(作为顶层窗口弹出,需要单独挂样式)。"""
    return """
QListView, QTreeView {
    background: #272830;
    border: 1px solid rgba(255,255,255,26);
    border-radius: 8px;
    padding: 4px;
    outline: none;
    color: #e4e5ec;
    font-size: 12px;
    selection-background-color: rgba(94, 160, 255, 64);
    selection-color: #ffffff;
}
QListView::item, QTreeView::item {
    min-height: 24px;
    padding: 2px 8px;
    border-radius: 5px;
}
QListView::item:hover, QTreeView::item:hover {
    background: rgba(255, 255, 255, 14);
}
"""


class _PopupChromeFilter(QObject):
    """给后弹出的菜单、消息框、颜色对话框、进度框补 DWM 深色标题栏/圆角。"""

    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.Polish, QEvent.Show):
            try:
                if isinstance(obj, QMenu):
                    apply_window_chrome(obj)
                elif isinstance(obj, QMessageBox):
                    apply_window_chrome(obj, caption_color="#23242b")
                elif isinstance(obj, QColorDialog):
                    apply_window_chrome(obj, caption_color="#23242b")
                elif isinstance(obj, QProgressDialog):
                    apply_window_chrome(obj, caption_color="#23242b")
            except RuntimeError:
                pass
        return super().eventFilter(obj, event)


def ensure_app_chrome(app=None) -> None:
    """幂等安装应用级菜单/tooltip 样式与弹出窗口外观过滤器。"""
    if app is None:
        app = QApplication.instance()
    if app is None or app.property("_mytodo_chrome_installed"):
        return
    app.setProperty("_mytodo_chrome_installed", True)
    base = dark_menu_qss() + "\n" + build_tooltip_qss() + "\n" + popup_list_qss()
    app.setStyleSheet(base)
    app._mytodo_chrome_filter = _PopupChromeFilter(app)
    app.installEventFilter(app._mytodo_chrome_filter)


def make_swatch_icon(color: QColor, size: int = 16, border: str = "rgba(255,255,255,60)") -> QIcon:
    """画一枚圆角纯色色卡图标(带细边框,白色色块在浅色底上也看得清)。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(color)
    bc = QColor(border)
    p.setPen(QPen(bc, 1))
    p.drawRoundedRect(QRectF(0.5, 0.5, size - 1, size - 1), 4, 4)
    p.end()
    return QIcon(pm)


def spin_arrow_urls(color: str = "#c8cad6") -> tuple[str, str]:
    """返回微调框上/下小箭头 PNG 的本地路径(url 正斜杠形式)。

    Qt QSS 的 ::up-arrow/::down-arrow 不支持 data: URI,也不能往纯 C++ QSpinBox
    实例塞 paintEvent 覆写(PySide6 不对实例属性里的 paintEvent 做虚函数派发),
    因此生成两枚 2x 抗锯齿 PNG 交给 QSS `image: url(...)` 画。
    放在 %LOCALAPPDATA%/MyToDo/ui_assets 下,不占用用户数据目录。
    """
    folder = Path(
        os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    ) / "MyToDo" / "ui_assets"
    folder.mkdir(parents=True, exist_ok=True)
    urls = []
    for name, up in (("spin_up.png", True), ("spin_down.png", False)):
        path = folder / name
        if not path.exists():
            img = QImage(24, 24, QImage.Format_ARGB32)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(color), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if up:
                p.drawLine(QPointF(7.0, 15.0), QPointF(12.0, 9.0))
                p.drawLine(QPointF(12.0, 9.0), QPointF(17.0, 15.0))
            else:
                p.drawLine(QPointF(7.0, 9.0), QPointF(12.0, 15.0))
                p.drawLine(QPointF(12.0, 15.0), QPointF(17.0, 9.0))
            p.end()
            img.save(str(path), "PNG")
        urls.append(path.as_posix())
    return urls[0], urls[1]


CHROME_CARD_QSS = (
    "QFrame#chromeCard {"
    "  background: #1f2026;"
    "  border: 1px solid rgba(255, 255, 255, 22);"
    "  border-radius: 10px;"
    "}"
)


class ChromeCloseButton(QWidget):
    """简洁的关闭叉号:悬停只是柔和的浅色圆角小底,不像系统深色标题栏那样整块大红。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(26, 26)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(t("settings.close"))
        self.setMouseTracking(True)
        self._hovered = False
        self._pressed = False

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
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        self._pressed = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hovered or self._pressed:
            r = QRectF(self.rect()).adjusted(2.0, 2.0, -2.0, -2.0)
            alpha = 28 if self._pressed else 16
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, alpha))
            p.drawRoundedRect(r, 7.0, 7.0)
        color = QColor("#eef0f6") if self._hovered else QColor("#a5a7b4")
        pen = QPen(color, 1.4)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        d = 4.3
        p.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
        p.drawLine(QPointF(cx - d, cy + d), QPointF(cx + d, cy - d))
        p.end()


class ChromeTitleBar(QWidget):
    """自定义标题栏:可按住拖动窗口(优先系统级拖动),右侧放柔和小叉关闭。"""

    def __init__(self, title_text="", parent=None):
        super().__init__(parent)
        hl = QHBoxLayout(self)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(10)
        self.title_label = QLabel(title_text)
        self.title_label.setObjectName("chromeTitle")
        hl.addWidget(self.title_label)
        hl.addStretch()
        self.close_button = ChromeCloseButton(self)
        self.close_button.clicked.connect(self._close_window)
        hl.addWidget(self.close_button)

    def add_trailing(self, widget):
        """在弹簧之后、关闭按钮之前插入右侧附属控件(如数量胶囊)。"""
        lay = self.layout()
        lay.insertWidget(lay.count() - 1, widget)

    def _close_window(self):
        win = self.window()
        if win is not None:
            win.close()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            win = self.window()
            if hasattr(win, "start_drag"):
                win.start_drag(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        win = self.window()
        if event.buttons() & Qt.LeftButton and hasattr(win, "move_drag"):
            win.move_drag(event.globalPosition().toPoint(), True)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            win = self.window()
            if hasattr(win, "end_drag"):
                win.end_drag()
        super().mouseReleaseEvent(event)


class FramelessToolWindow(QWidget):
    """无边框工具窗口基类(设置/历史共用):

    保留 Qt.Tool(不进任务栏),用卡片圆角外框替代原生标题栏,去掉系统大红叉;
    支持标题栏拖动与边缘缩放(优先 QWindow.startSystemMove/Resize,不支持时手动兜底),
    Esc 或关闭叉走 close()(默认只是隐藏,下次主窗口复用再 show)。
    """

    EDGE = 8
    CORNER = 14

    def __init__(self, parent=None, resizable=False):
        super().__init__(parent)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self.card = QFrame(self)
        self.card.setObjectName("chromeCard")
        self.card.setAttribute(Qt.WA_StyledBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if not resizable:
            outer.setSizeConstraint(QLayout.SetFixedSize)
        outer.addWidget(self.card)
        self.card_layout = QVBoxLayout(self.card)

        self._resizable = resizable
        self._drag_offset = None
        self._manual_resize = None
        self.card.setMouseTracking(True)
        self.card.installEventFilter(self)

    # ---- 拖动移动 ----
    def start_drag(self, global_pos: QPoint):
        self._drag_offset = None
        handle = self.windowHandle()
        if handle is not None and handle.startSystemMove():
            return
        self._drag_offset = QPoint(global_pos) - self.pos()

    def move_drag(self, global_pos: QPoint, left_down: bool):
        if self._drag_offset is None:
            return
        if not left_down:
            self._drag_offset = None
            return
        self.move(QPoint(global_pos) - self._drag_offset)

    def end_drag(self):
        self._drag_offset = None

    # ---- 边缘缩放 ----
    def edge_at(self, pos: QPoint) -> Qt.Edges:
        if not self._resizable:
            return Qt.Edges()
        w, h = self.width(), self.height()
        edges = Qt.Edges()
        if pos.x() < self.EDGE:
            edges |= Qt.LeftEdge
        elif pos.x() >= w - self.EDGE:
            edges |= Qt.RightEdge
        if pos.y() < self.EDGE:
            edges |= Qt.TopEdge
        elif pos.y() >= h - self.EDGE:
            edges |= Qt.BottomEdge
        return edges

    @staticmethod
    def _edge_cursor(edges: Qt.Edges):
        has_l = bool(edges & Qt.LeftEdge)
        has_r = bool(edges & Qt.RightEdge)
        has_t = bool(edges & Qt.TopEdge)
        has_b = bool(edges & Qt.BottomEdge)
        if (has_l and has_t) or (has_r and has_b):
            return Qt.SizeFDiagCursor
        if (has_l and has_b) or (has_r and has_t):
            return Qt.SizeBDiagCursor
        if has_l or has_r:
            return Qt.SizeHorCursor
        if has_t or has_b:
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    def _begin_edge_resize(self, global_pos: QPoint, edges: Qt.Edges):
        handle = self.windowHandle()
        if handle is not None and handle.startSystemResize(edges):
            return
        self._manual_resize = (QRect(self.geometry()), QPoint(global_pos), edges)

    def _do_manual_resize(self, global_pos: QPoint):
        if self._manual_resize is None:
            return
        geo, start_gpos, edges = self._manual_resize
        delta = QPoint(global_pos) - start_gpos
        g = QRect(geo)
        min_w = max(self.minimumWidth(), 420)
        min_h = max(self.minimumHeight(), 260)
        if edges & Qt.LeftEdge:
            g.setLeft(min(geo.right() - min_w + 1, geo.left() + delta.x()))
        if edges & Qt.RightEdge:
            g.setRight(max(geo.left() + min_w - 1, geo.right() + delta.x()))
        if edges & Qt.TopEdge:
            g.setTop(min(geo.bottom() - min_h + 1, geo.top() + delta.y()))
        if edges & Qt.BottomEdge:
            g.setBottom(max(geo.top() + min_h - 1, geo.bottom() + delta.y()))
        self.setGeometry(g)

    def eventFilter(self, obj, event):
        if obj is self.card:
            et = event.type()
            gpos = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else QPoint()
            if et == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                edges = self.edge_at(self.mapFromGlobal(gpos))
                if edges:
                    self._begin_edge_resize(gpos, edges)
                    return True
            elif et == QEvent.MouseMove:
                if self._manual_resize is not None:
                    if event.buttons() & Qt.LeftButton:
                        self._do_manual_resize(gpos)
                    else:
                        self._manual_resize = None
                    return True
                if self._drag_offset is not None:
                    self.move_drag(gpos, bool(event.buttons() & Qt.LeftButton))
                    return True
                wpos = self.mapFromGlobal(gpos)
                self.card.setCursor(self._edge_cursor(self.edge_at(wpos)))
            elif et == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                self._manual_resize = None
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()
            event.accept()
            return
        super().keyPressEvent(event)
