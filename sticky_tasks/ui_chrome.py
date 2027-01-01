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

from PySide6.QtCore import QObject, QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QColorDialog, QProgressDialog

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
