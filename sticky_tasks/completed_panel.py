"""已完成任务面板:列出已完成任务,可恢复或右键删除。"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame, QScrollArea,
    QMenu, QSizePolicy,
)
from PySide6.QtCore import Signal, Qt, QRectF, QPointF
from PySide6.QtGui import QCursor, QFont, QPainter, QPen, QColor

from .app_settings import Theme, _mix
from .i18n import t
from .task_item import TEXT_MASK, wrap_for_label


def _elide(text, limit=6):
    """面板很窄,上级任务名太长就截断(完整内容挂在 tooltip 上)。"""
    if len(text) <= limit:
        return text
    return text[:limit] + "…"


PANEL_QSS = """
CompletedPanel { background: transparent; }
QFrame#completedItem {
    background: transparent;
    border-radius: 8px;
}
QFrame#completedItem:hover {
    background: rgba(255, 255, 255, 14);
}
QLabel#doneText { color: #8d94a0; font-size: 12px; background: transparent; }
QLabel#doneTextDone {
    color: #8d94a0;
    font-size: 12px;
    text-decoration: line-through;
    background: transparent;
}
QLabel#doneHint {
    color: #7d8490;
    font-size: 11px;
    background: transparent;
}
QScrollArea { border: none; background: transparent; }
QScrollArea viewport { background: transparent; }
QWidget#bodyContainer { background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 2px 0; }
QScrollBar::handle:vertical {
    background: rgba(255,255,255,36);
    border-radius: 2px;
    min-height: 20px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(255,255,255,68);
    border-radius: 3px;
    margin: 0 1px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


def build_panel_qss(t: Theme) -> str:
    """根据主题生成已完成面板 QSS。"""
    txt = _mix(t.text_color, t.bg_color, 95)
    ico = t.icon_color
    sb = t.scrollbar_color
    sbh = t.scrollbar_hover_color
    hl = t.highlight_color
    return f"""
CompletedPanel {{ background: transparent; }}
QFrame#completedItem {{
    background: transparent;
    border-radius: 8px;
}}
QFrame#completedItem:hover {{
    background: rgba({hl.red()}, {hl.green()}, {hl.blue()}, {hl.alpha() + 4});
}}
QLabel#doneText {{
    color: rgba({txt.red()},{txt.green()},{txt.blue()},215);
    font-family: "{t.font_family}";
    font-size: {max(9, t.font_size - 1)}px;
    background: transparent;
}}
QLabel#doneTextDone {{
    color: rgba({txt.red()},{txt.green()},{txt.blue()},225);
    font-family: "{t.font_family}";
    font-size: {max(9, t.font_size - 1)}px;
    text-decoration: line-through;
    background: transparent;
}}
QLabel#doneHint {{
    color: rgba({ico.red()},{ico.green()},{ico.blue()},185);
    font-family: "{t.font_family}";
    font-size: {max(9, t.font_size - 2)}px;
    background: transparent;
}}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea viewport {{ background: transparent; }}
QWidget#bodyContainer {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px 0; }}
QScrollBar::handle:vertical {{
    background: rgba({sb.red()},{sb.green()},{sb.blue()},{sb.alpha()});
    border-radius: 2px;
    min-height: 20px;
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


class _RestoreButton(QPushButton):
    """恢复按钮:自绘圆角底 + 矢量逆时针回转箭头(替代字体 ↩ 字符,大小清晰一致)。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._theme = None
        self._hovered = False
        self._pressed = False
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
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        # 不画 QPushButton 默认文本/方框,完全自绘
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        theme = self._theme
        acc = theme.accent_color if theme is not None else QColor("#5ea0ff")
        ico = theme.icon_color if theme is not None else QColor("#a0a4ae")
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._hovered:
            p.setPen(Qt.NoPen)
            c = QColor(acc)
            if self._pressed:
                c = QColor(max(0, acc.red() - 24), max(0, acc.green() - 24), max(0, acc.blue() - 24))
            p.setBrush(c)
            p.drawRoundedRect(r, 7, 7)
            icon_col = QColor("#ffffff")
        else:
            icon_col = ico
        pen = QPen(icon_col, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2, self.height() / 2 + 0.5
        rad = 4.6
        # 逆时针圆弧(从右上偏右起顺时针跨度 285° 逆时针回绕 → 留缺口在右上)
        rect_arc = QRectF(cx - rad, cy - rad, rad * 2, rad * 2)
        p.drawArc(rect_arc, 45 * 16, 285 * 16)
        # 箭头画在圆弧起点(45°,右上角),沿切线指向缺口上方
        p.drawLine(QPointF(cx + 1.6, cy - 4.8), QPointF(cx + 4.6, cy - 3.6))
        p.drawLine(QPointF(cx + 1.6, cy - 4.8), QPointF(cx + 4.8, cy - 0.8))
        p.end()


class _CompletedRow(QFrame):
    """已完成任务行:左侧完成圆标 + 文本 + 归属提示 + 恢复按钮;右键删除。"""

    delete_requested = Signal(str)

    def __init__(self, task_id):
        super().__init__()
        self.setObjectName("completedItem")
        self.setAttribute(Qt.WA_StyledBackground)
        self._task_id = task_id
        self._theme = None
        self.label = None        # 任务文本
        self.hint = None         # 行尾说明:「↳ 上级任务」
        self.btn = None          # 恢复按钮
        self.parent_text = ""    # 上级任务名(用来提示归属)
        self.with_parent = False # 恢复时是否要连带把上级也恢复

    def paintEvent(self, event):
        super().paintEvent(event)
        theme = self._theme
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        acc = theme.accent_color if theme is not None else QColor("#5ea0ff")
        # cx=15 加上 body 左外边距 6 = 面板坐标 x=21,与主列表圆点中心严格同心
        cx, cy = 15.0, self.height() / 2
        r = 5.6
        fill = QColor(acc.red(), acc.green(), acc.blue(), 95)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        pen = QPen(QColor(255, 255, 255, 220), 1.2)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(cx - 2.4, cy + 0.1), QPointF(cx - 0.6, cy + 1.8))
        p.drawLine(QPointF(cx - 0.6, cy + 1.8), QPointF(cx + 2.5, cy - 1.8))
        p.end()

    def enterEvent(self, event):
        if self.btn is not None:
            self.btn.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.btn is not None:
            self.btn.update()
        super().leaveEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_del = menu.addAction(t("task.delete"))
        if menu.exec(event.globalPos()) is act_del:
            self.delete_requested.emit(self._task_id)


class CompletedPanel(QWidget):
    restored = Signal(str)  # task_id
    deleted = Signal(str)   # task_id

    def __init__(self):
        super().__init__()
        self.setStyleSheet(PANEL_QSS)
        self.setMaximumHeight(160)
        self._row_for = {}
        self._text_for = {}  # task_id -> 任务原文(隐私模式切换时重新填充行文本)
        self._text_hidden = False
        self._theme = None

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 5, 0, 6)
        v.setSpacing(0)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body_container = QWidget()
        self.body_container.setObjectName("bodyContainer")
        self.body = QVBoxLayout(self.body_container)
        self.body.setContentsMargins(6, 0, 6, 0)
        self.body.setSpacing(2)
        self.body.addStretch()  # 末尾占位,任务顶对齐
        self.scroll.setWidget(self.body_container)
        v.addWidget(self.scroll, 1)

    def set_theme(self, theme: Theme):
        self._theme = theme
        self.setStyleSheet(build_panel_qss(theme))
        # 字体/字号变化时同步刷新已存在的行(不必等下次 set_tasks 重建)
        for row in self._row_for.values():
            row._theme = theme
            if row.label is not None:
                font = QFont(theme.font_family)
                font.setPixelSize(max(9, theme.font_size - 1))
                font.setStrikeOut(True)
                row.label.setFont(font)
            if row.hint is not None:
                font = QFont(theme.font_family)
                font.setPixelSize(max(9, theme.font_size - 2))
                row.hint.setFont(font)
            if row.btn is not None:
                row.btn.set_theme(theme)
            row.update()
        self.updateGeometry()

    def set_tasks(self, entries):
        """entries: [(task, 上级任务名, 是否连带恢复上级)]。"""
        # 清空旧行(保留末尾 stretch)
        while self.body.count() > 1:
            item = self.body.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._row_for.clear()
        self._text_for.clear()
        for task, parent_text, with_parent in entries:
            self._text_for[task.id] = task.text or ""
            row = self._make_row(task, parent_text, with_parent)
            self.body.insertWidget(self.body.count() - 1, row)
            self._row_for[task.id] = row
        self.body.activate()

    def set_text_hidden(self, hidden):
        """隐私模式:行文本与上级名称统一换掩码/还原。"""
        self._text_hidden = hidden
        for tid, row in self._row_for.items():
            if row.label is not None:
                row.label.setText(self._display_text(self._text_for.get(tid, "")))
            if row.hint is not None:
                row.hint.setText(self._hint_text(row))
                row.hint.setToolTip(self._mask(row.parent_text))

    def _mask(self, text):
        if self._text_hidden and text:
            return TEXT_MASK
        return text

    def _display_text(self, text):
        if self._text_hidden and text:
            return TEXT_MASK      # 掩码不需要断行点,保持原样
        return wrap_for_label(text if text else t("task.empty"))

    def _hint_text(self, row):
        """行尾说明:子项标出它属于哪一组。"""
        if row.parent_text:
            return f"↳ {_elide(self._mask(row.parent_text))}"
        return ""

    def content_height(self):
        """返回完整展示当前内容所需的面板高度。

        行宽统一按 scroll 外框宽度扣掉固定滚动条槽位(9px)推算——
        scroll.width() 不受内部垂直滚动条出现/消失影响,因此展开首帧与
        后续任意一次重算的可用文本宽度完全一致,恢复原文后高度精确还原。
        """
        if self.parentWidget() is not None and self.parentWidget().layout() is not None:
            self.parentWidget().layout().activate()
        self.layout().activate()
        margins = self.layout().contentsMargins()
        bm = self.body.contentsMargins()
        scroll_w = self.scroll.width()
        if scroll_w < 20:
            scroll_w = max(self.width(), 60)
        sb_w = 0 if self.scroll.verticalScrollBarPolicy() == Qt.ScrollBarAlwaysOff else 9
        row_full_w = max(40, scroll_w - sb_w)  # body_container 内容区满宽(含 body 边距)
        rows = list(self._row_for.values())
        heights = []
        for row in rows:
            lm = row.layout().contentsMargins()
            btn_w = row.btn.width() if row.btn is not None else 24
            spacing = row.layout().spacing()
            hint_w = 0
            if row.hint is not None:
                hint_w = row.hint.sizeHint().width() + spacing
            text_w = max(
                40,
                row_full_w - bm.left() - bm.right()
                - lm.left() - lm.right() - btn_w - spacing - hint_w,
            )
            lbl = row.label
            if lbl is None:
                heights.append(32 + lm.top() + lm.bottom())
                continue
            line_h = max(32, lbl.fontMetrics().lineSpacing() + 2)
            if lbl.text():
                text_h = lbl.heightForWidth(text_w)
                heights.append(max(line_h, text_h + lm.top() + lm.bottom()))
            else:
                heights.append(line_h + lm.top() + lm.bottom())
        spacing = self.body.spacing() * max(0, len(rows) - 1)
        return max(42, sum(heights) + spacing + margins.top() + margins.bottom())


    def _make_row(self, task, parent_text="", with_parent=False):
        row = _CompletedRow(task.id)
        row._theme = self._theme
        row.parent_text = parent_text
        row.with_parent = with_parent
        h = QHBoxLayout(row)
        # 左内边距 34 + body 左外边距 6 = 文字起点在面板坐标 x=40,与主列表任务文字对齐
        h.setContentsMargins(34, 4, 6, 4)
        h.setSpacing(8)
        # 注入零宽空格提供断行点:与主列表一致,连续数字/无空格长串也能换行
        lbl = QLabel(self._display_text(task.text or ""))
        lbl.setTextFormat(Qt.PlainText)
        lbl.setObjectName("doneTextDone" if task.text else "doneText")
        if self._theme is not None:
            font = QFont(self._theme.font_family)
            font.setPixelSize(max(9, self._theme.font_size - 1))
            font.setStrikeOut(True)
            lbl.setFont(font)
        lbl.setWordWrap(True)            # 长文本触碰框边自动换行
        # Ignored 使 label 的 minimumSizeHint(长串时为整行宽度)不参与布局,
        # 否则 sizeHint 会被长串撑爆,导致行高和面板 content_height 算错。
        lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        lbl.setMinimumWidth(0)
        lbl.setMaximumWidth(16777215)
        h.addWidget(lbl, 1)
        row.label = lbl

        hint_text = self._hint_text(row)
        if hint_text:
            hint = QLabel(hint_text)
            hint.setObjectName("doneHint")
            hint.setTextFormat(Qt.PlainText)
            hint.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            if self._theme is not None:
                font = QFont(self._theme.font_family)
                font.setPixelSize(max(9, self._theme.font_size - 2))
                hint.setFont(font)
            hint.setToolTip(self._mask(parent_text))   # 名字被截断时看完整内容
            h.addWidget(hint)
            row.hint = hint

        btn = _RestoreButton()
        btn.setObjectName("restoreBtn")
        btn.setFixedSize(24, 24)
        btn.setCursor(QCursor(Qt.PointingHandCursor))
        btn.setFocusPolicy(Qt.NoFocus)
        if self._theme is not None:
            btn.set_theme(self._theme)
        btn.setToolTip(
            t("completed.restore_with_parent_hint") if with_parent
            else t("completed.restore_hint")
        )
        btn.clicked.connect(lambda checked=False, tid=task.id: self.restored.emit(tid))
        h.addWidget(btn)
        row.btn = btn
        row.delete_requested.connect(self.deleted)
        return row
