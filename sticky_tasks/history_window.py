"""历史任务窗口:批量恢复或永久删除已完成/已删除任务。"""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTreeWidget,
    QTreeWidgetItem, QMessageBox, QAbstractItemView, QHeaderView,
)

from . import dialogs
from .i18n import t
from .task_item import TEXT_MASK


HISTORY_QSS = """
HistoryWindow { background: #1e1f24; }
QLabel { color: #c8c8d2; font-size: 12px; }
QLabel#title { color: #e4e4ea; font-size: 15px; font-weight: 600; }
QTreeWidget {
    background: #24252b;
    border: 1px solid rgba(255,255,255,18);
    border-radius: 6px;
    color: #dedee6;
    alternate-background-color: #212228;
    outline: none;
}
QTreeWidget::item { min-height: 30px; padding: 2px 4px; }
QTreeWidget::item:selected { background: #365c89; }
QHeaderView::section {
    background: #292a31;
    color: #9fa0aa;
    border: none;
    border-bottom: 1px solid rgba(255,255,255,18);
    padding: 7px 6px;
    font-size: 11px;
}
QPushButton {
    background: rgba(255,255,255,8);
    border: 1px solid rgba(255,255,255,18);
    border-radius: 6px;
    color: #d8d8e0;
    padding: 6px 14px;
}
QPushButton:hover { background: rgba(255,255,255,14); }
QPushButton#danger { color: #ff9c9c; }
QPushButton:disabled { color: #666872; }
"""


class HistoryWindow(QWidget):
    """展示历史任务，并执行批量恢复或永久删除。"""

    changed = Signal()

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(t("history.title"))
        # 独立窗口(不挂主窗口):挂父窗口会被系统当成"附属窗口",
        # 永远压在父窗口上面,点主窗口也顶不到最前。
        self.setWindowFlags(Qt.Tool | Qt.WindowCloseButtonHint)
        self.setStyleSheet(HISTORY_QSS)
        self.resize(620, 440)
        self._text_hidden = False  # 隐私模式:任务文本显示为掩码
        self._build_ui()
        self.refresh()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 14)
        root.setSpacing(10)

        title_row = QHBoxLayout()
        title = QLabel(t("history.title"))
        title.setObjectName("title")
        title_row.addWidget(title)
        title_row.addStretch()
        self.count_label = QLabel()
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
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.header().setStretchLastSection(False)
        # 任务列吃掉剩余宽度;其余三列按内容给固定宽度
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().resizeSection(1, 130)
        self.tree.header().resizeSection(2, 70)
        # 时间列要放得下「2026-12-06 11:52」(实测约 152px),窄了会变成省略号
        self.tree.header().resizeSection(3, 170)
        self.tree.itemChanged.connect(self._update_actions)
        root.addWidget(self.tree, 1)

        actions = QHBoxLayout()
        self.select_all_btn = QPushButton(t("history.select_all"))
        self.select_all_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self.select_all_btn.clicked.connect(self._toggle_all)
        actions.addWidget(self.select_all_btn)
        actions.addStretch()
        self.restore_btn = QPushButton(t("history.restore"))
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
            item = QTreeWidgetItem([
                text,
                self._parent_text(task),
                status,
                self._format_time(stamp),
            ])
            item.setData(0, Qt.UserRole, task.id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(
                0, Qt.Checked if task.id in checked else Qt.Unchecked,
            )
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
        self.restore_btn.setEnabled(count > 0)
        self.delete_btn.setEnabled(count > 0)
        self.restore_btn.setText(
            t("history.restore_n", n=count) if count else t("history.restore")
        )
        self.delete_btn.setText(
            t("history.delete_n", n=count) if count else t("history.delete")
        )

    def restore_selected(self):
        ids = self._checked_ids()
        if not ids:
            return
        self.store.restore_many(ids)
        self.refresh()
        self.changed.emit()

    def delete_selected(self, confirm=True):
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
        self.store.permanent_delete(ids)
        self.refresh()
        self.changed.emit()

    @staticmethod
    def _format_time(value):
        try:
            return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            return ""
