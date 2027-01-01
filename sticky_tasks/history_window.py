"""历史任务窗口:批量恢复或永久删除已完成/已删除任务。"""

from datetime import datetime

from PySide6.QtCore import Qt, Signal, QEvent, QPointF, QRectF, QSize
from PySide6.QtGui import QCursor, QFont, QFontMetricsF, QPainter, QPen, QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
    QTreeWidgetItem, QMessageBox, QAbstractItemView, QHeaderView,
    QStyledItemDelegate, QStyle, QStyleOptionViewItem, QApplication,
)

from . import dialogs
from .i18n import t
from .task_item import TEXT_MASK
from .ui_chrome import apply_window_chrome, ensure_app_chrome


HISTORY_QSS = """
HistoryWindow {
    background: #1f2026;
}
QLabel {
    color: #d8d9e2;
    font-size: 12px;
    background: transparent;
}
QLabel#title {
    color: #f0f0f6;
    font-size: 16px;
    font-weight: 600;
}
QLabel#countPill {
    color: #a6a8b6;
    background: rgba(255, 255, 255, 8);
    border: 1px solid rgba(255, 255, 255, 14);
    border-radius: 11px;
    padding: 2px 10px;
    font-size: 12px;
}
QTreeWidget {
    background: #23242b;
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
    color: #e2e3ec;
    alternate-background-color: #212229;
    outline: none;
}
QHeaderView {
    background: transparent;
    border: none;
}
QHeaderView::section {
    background: #282932;
    color: #a3a5b3;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 20);
    padding: 9px 10px;
    font-size: 12px;
    font-weight: 500;
}
QHeaderView::section:first {
    border-top-left-radius: 9px;
}
QHeaderView::section:last {
    border-top-right-radius: 9px;
}
QWidget#qt_treeview_corner {
    background: #282932;
    border: none;
    border-bottom: 1px solid rgba(255, 255, 255, 20);
    border-top-right-radius: 9px;
}
QTreeWidget::item { min-height: 32px; }
QScrollBar:vertical { background: transparent; width: 9px; margin: 4px 2px; }
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 44);
    border-radius: 2px;
    min-height: 24px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(255, 255, 255, 78);
    border-radius: 3px;
    margin: 0 1px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QPushButton {
    background: rgba(255, 255, 255, 7);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 8px;
    color: #dcdce6;
    padding: 7px 16px;
    font-size: 12px;
}
QPushButton:hover {
    background: rgba(255, 255, 255, 13);
    border-color: rgba(255, 255, 255, 32);
}
QPushButton:pressed { background: rgba(255, 255, 255, 18); }
QPushButton#primaryBtn {
    background: #5ea0ff;
    border-color: #5ea0ff;
    color: #ffffff;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background: #6eb0ff;
    border-color: #6eb0ff;
}
QPushButton#primaryBtn:pressed { background: #4c8ee8; }
QPushButton#danger {
    color: #ff9b9b;
    background: rgba(255, 110, 110, 10);
    border-color: rgba(255, 110, 110, 42);
}
QPushButton#danger:hover {
    background: rgba(255, 110, 110, 22);
    border-color: rgba(255, 110, 110, 80);
    color: #ffb4b4;
}
QPushButton:disabled {
    background: rgba(255, 255, 255, 4);
    border-color: rgba(255, 255, 255, 12);
    color: #62636e;
    font-weight: normal;
}
QPushButton#primaryBtn:disabled {
    background: rgba(255, 255, 255, 5);
    border-color: rgba(255, 255, 255, 12);
    color: #62636e;
}
QPushButton#danger:disabled {
    background: rgba(255, 255, 255, 4);
    border-color: rgba(255, 255, 255, 12);
    color: #62636e;
}
"""


class _HistoryDelegate(QStyledItemDelegate):
    """历史列表绘制:自绘矢量勾选框、状态胶囊、统一的行选中/悬停底色。"""

    def __init__(self, parent=None):
        super().__init__(parent)

    @staticmethod
    def _check_value(value) -> int:
        # PySide6 6.11 的 Qt.CheckState 是纯 Enum,model data(CheckStateRole) 返回 int;
        # 两者直接 == 恒为 False,统一归一成 int 再比较。
        if value is None:
            return 0
        raw = value.value if hasattr(value, "value") else value
        return int(raw)

    def is_checked(self, index) -> bool:
        return self._check_value(index.data(Qt.CheckStateRole)) == 2

    @staticmethod
    def _check_rect(rect):
        top = rect.top() + (rect.height() - 15) / 2.0
        return QRectF(rect.left() + 10, top, 15, 15)

    @classmethod
    def _hit_rect(cls, rect):
        cr = cls._check_rect(rect)
        return QRectF(cr.left() - 5, cr.top() - 4, cr.width() + 10, cr.height() + 8)

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        return QSize(hint.width(), max(34, hint.height()))

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        r = QRectF(option.rect)
        selected = bool(opt.state & QStyle.State_Selected)
        hovered = bool(opt.state & QStyle.State_MouseOver)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if selected:
            painter.fillRect(r, QColor(94, 160, 255, 42))
        elif hovered:
            painter.fillRect(r, QColor(255, 255, 255, 10))
        elif index.row() % 2 == 1:
            painter.fillRect(r, QColor(255, 255, 255, 4))

        col = index.column()
        value = index.data(Qt.DisplayRole)
        text = "" if value is None else str(value)

        if col == 0:
            cr = self._check_rect(option.rect)
            checked = self.is_checked(index)
            if checked:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#5ea0ff"))
                painter.drawRoundedRect(cr, 4, 4)
                pen = QPen(QColor("#ffffff"), 1.6)
                pen.setCapStyle(Qt.RoundCap)
                pen.setJoinStyle(Qt.RoundJoin)
                painter.setPen(pen)
                cx, cy = cr.center().x(), cr.center().y()
                painter.drawLine(QPointF(cx - 3.2, cy + 0.1), QPointF(cx - 0.8, cy + 2.5))
                painter.drawLine(QPointF(cx - 0.8, cy + 2.5), QPointF(cx + 3.4, cy - 2.3))
            else:
                painter.setPen(QPen(QColor(190, 196, 214, 105), 1.2))
                painter.setBrush(QColor(255, 255, 255, 6))
                painter.drawRoundedRect(cr, 4, 4)

            tx = cr.right() + 9
            painter.setFont(opt.font)
            painter.setPen(QPen(QColor("#ffffff" if selected else "#e5e6ee")))
            fm = QFontMetricsF(opt.font)
            elided = fm.elidedText(text, Qt.ElideRight, max(0, int(r.right() - tx - 8)))
            painter.drawText(
                QRectF(tx, r.top(), max(0, r.right() - tx - 6), r.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                elided,
            )
        elif col == 2:
            kind = index.data(Qt.UserRole + 1)
            font = QFont(opt.font)
            font.setPixelSize(11)
            fm = QFontMetricsF(font)
            text_w = fm.horizontalAdvance(text)
            pill_w = min(r.width() - 20, text_w + 16)
            pill = QRectF(
                r.left() + 10,
                r.center().y() - 10.5,
                pill_w,
                21,
            )
            if kind == "deleted":
                bg = QColor(255, 120, 120, 24)
                border = QColor(255, 120, 120, 52)
                fg = QColor("#ff9f9f")
            else:
                bg = QColor(94, 160, 255, 22)
                border = QColor(94, 160, 255, 50)
                fg = QColor("#8ec2ff")
            painter.setBrush(bg)
            painter.setPen(QPen(border, 1))
            painter.drawRoundedRect(pill, 10, 10)
            painter.setFont(font)
            painter.setPen(QPen(fg))
            painter.drawText(pill, Qt.AlignCenter, text)
        else:
            painter.setFont(opt.font)
            color = "#b8b9c6" if col == 1 else "#a1a3b0"
            painter.setPen(QPen(QColor("#e8e9f2" if selected else color)))
            fm = QFontMetricsF(opt.font)
            avail = max(0, int(r.width() - 18))
            elided = fm.elidedText(text, Qt.ElideRight, avail)
            painter.drawText(
                QRectF(r.left() + 10, r.top(), r.width() - 14, r.height()),
                Qt.AlignLeft | Qt.AlignVCenter,
                elided,
            )
        painter.restore()

    def editorEvent(self, event, model, option, index):
        if (
            index.column() == 0
            and event.type() == QEvent.MouseButtonRelease
            and event.button() == Qt.LeftButton
        ):
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            if self._hit_rect(option.rect).contains(pos):
                checked = self.is_checked(index)
                new_state = 0 if checked else 2  # Qt.Unchecked=0, Qt.Checked=2
                model.setData(index, new_state, Qt.CheckStateRole)
                return True
        return super().editorEvent(event, model, option, index)


class HistoryWindow(QWidget):
    """展示历史任务，并执行批量恢复或永久删除。"""

    changed = Signal()

    def __init__(self, store, parent=None):
        super().__init__(parent)
        ensure_app_chrome(QApplication.instance())
        self.store = store
        self.setWindowTitle(t("history.title"))
        # 独立窗口(不挂父窗口):挂父窗口会被系统当成"附属窗口",
        # 永远压在父窗口上面,点主窗口也顶不到最前。
        self.setWindowFlags(Qt.Tool | Qt.WindowCloseButtonHint)
        self.setStyleSheet(HISTORY_QSS)
        self.resize(660, 460)
        self._text_hidden = False  # 隐私模式:任务文本显示为掩码
        self._locked = False       # 锁定模式:禁止从历史窗口恢复/删除
        apply_window_chrome(self, caption_color="#1f2026")
        self._build_ui()
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        apply_window_chrome(self, caption_color="#1f2026")

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title_row = QHBoxLayout()
        title = QLabel(t("history.title"))
        title.setObjectName("title")
        title_row.addWidget(title)
        title_row.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("countPill")
        title_row.addWidget(self.count_label)
        root.addLayout(title_row)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels([
            t("history.col_task"),
            t("history.col_parent"),
            t("history.col_status"),
            t("history.col_time"),
        ])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(False)  # 底色由 delegate 统一绘制,避免交替色盖住悬停
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setMouseTracking(True)
        self.tree.setItemDelegate(_HistoryDelegate(self.tree))
        self.tree.header().setStretchLastSection(False)
        # 任务列吃掉剩余宽度;其余三列按内容给固定宽度
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().resizeSection(1, 132)
        self.tree.header().resizeSection(2, 84)
        # 时间列要放得下「2026-12-06 11:52」(实测约 152px),窄了会变成省略号
        self.tree.header().resizeSection(3, 168)
        self.tree.itemChanged.connect(self._update_actions)
        root.addWidget(self.tree, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.select_all_btn = QPushButton(t("history.select_all"))
        self.select_all_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.select_all_btn.clicked.connect(self._toggle_all)
        actions.addWidget(self.select_all_btn)
        actions.addStretch()
        self.restore_btn = QPushButton(t("history.restore"))
        self.restore_btn.setObjectName("primaryBtn")
        self.restore_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.restore_btn.clicked.connect(self.restore_selected)
        actions.addWidget(self.restore_btn)
        self.delete_btn = QPushButton(t("history.delete"))
        self.delete_btn.setObjectName("danger")
        self.delete_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.delete_btn.clicked.connect(self.delete_selected)
        actions.addWidget(self.delete_btn)
        root.addLayout(actions)

    def refresh(self):
        # 保留已勾选项:主窗口那边完成任务时也会刷新,别把用户选到一半的勾去掉
        checked = set(self._checked_ids())
        self.tree.blockSignals(True)
        self.tree.clear()
        tasks = self.store.history_tasks()
        for task in tasks:
            status = (
                t("history.status_deleted") if task.deleted
                else t("history.status_completed")
            )
            stamp = task.deleted_at or task.completed_at or task.created_at
            text = task.text or t("task.empty")
            if self._text_hidden and task.text:
                text = TEXT_MASK
            parent_text = self._parent_text(task)
            item = QTreeWidgetItem([
                text,
                parent_text,
                status,
                self._format_time(stamp),
            ])
            item.setData(0, Qt.UserRole, task.id)
            item.setData(2, Qt.UserRole + 1, "deleted" if task.deleted else "completed")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(
                0, Qt.Checked if task.id in checked else Qt.Unchecked,
            )
            item.setToolTip(0, text if not self._text_hidden else "")
            item.setToolTip(1, parent_text if task.parent_id else "")
            self.tree.addTopLevelItem(item)
        self.tree.blockSignals(False)
        self.count_label.setText(t("history.count", n=len(tasks)))
        self._update_actions()

    def _parent_text(self, task):
        """历史列表按时间排序、不折叠父子,所以直接标出上级任务名。"""
        if not task.parent_id:
            return "—"
        parent = self.store.get(task.parent_id)
        if parent is None:
            return "—"
        if self._text_hidden and parent.text:
            return TEXT_MASK
        return parent.text or t("task.empty")

    def set_text_hidden(self, hidden):
        """隐私模式与主窗口同步:重新填充列表。"""
        if self._text_hidden != hidden:
            self._text_hidden = hidden
            self.refresh()

    def set_locked(self, locked):
        """锁定模式与主窗口同步:禁掉恢复/删除,防止绕过锁定改动列表。"""
        self._locked = bool(locked)
        self._update_actions()

    def _checked_ids(self):
        return [
            self.tree.topLevelItem(index).data(0, Qt.UserRole)
            for index in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(index).checkState(0) == Qt.Checked
        ]

    def _toggle_all(self):
        items = [
            self.tree.topLevelItem(index)
            for index in range(self.tree.topLevelItemCount())
        ]
        check = Qt.Unchecked if items and all(
            item.checkState(0) == Qt.Checked for item in items
        ) else Qt.Checked
        self.tree.blockSignals(True)
        for item in items:
            item.setCheckState(0, check)
        self.tree.blockSignals(False)
        self._update_actions()

    def _update_actions(self):
        count = len(self._checked_ids())
        enabled = count > 0 and not self._locked
        self.restore_btn.setEnabled(enabled)
        self.delete_btn.setEnabled(enabled)
        self.restore_btn.setText(
            t("history.restore_n", n=count) if count else t("history.restore")
        )
        self.delete_btn.setText(
            t("history.delete_n", n=count) if count else t("history.delete")
        )

    def restore_selected(self):
        if self._locked:
            return
        ids = self._checked_ids()
        if not ids:
            return
        self.store.restore_many(ids)
        self.refresh()
        self.changed.emit()

    def delete_selected(self, confirm=True):
        if self._locked:
            return
        ids = self._checked_ids()
        if not ids:
            return
        if confirm:
            answer = dialogs.question(
                self,
                t("history.delete"),
                t("history.delete_confirm", n=len(ids)),
            )
            if answer != QMessageBox.Yes:
                return
        # 历史列表每条各占一行:只永久删勾选的行,与按勾选恢复保持一致;
        # 否则确认框写着 1 条却连带抹掉未勾选(甚至更早单独删除)的子项。
        self.store.permanent_delete(ids, cascade=False)
        self.refresh()
        self.changed.emit()

    @staticmethod
    def _format_time(value):
        try:
            return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            return ""
