"""GUI 冒烟测试:在 offscreen 平台验证核心交互流程,不弹真实窗口。"""

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import tempfile
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QEvent, QPointF, QPoint
from PySide6.QtGui import QMouseEvent, QKeyEvent, QFont, QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from sticky_tasks.main_window import MainWindow, build_qss
from sticky_tasks.app_settings import AppSettings
from sticky_tasks.completed_panel import build_panel_qss
from sticky_tasks.task_store import TaskStore


@pytest.fixture
def app():
    return QApplication.instance() or QApplication(sys.argv)


def test_task_scrollbars_share_wider_hover_handle():
    theme = AppSettings().to_theme()
    main_qss = build_qss(theme)
    completed_qss = build_panel_qss(theme)

    for qss in (main_qss, completed_qss):
        assert "width: 9px" in qss
        assert "margin: 0 3px" in qss
        assert "QScrollBar::handle:vertical:hover" in qss
        assert "margin: 0 1px" in qss


def test_core_flow(app):
    """创建 → 完成 → 恢复 → 编辑 → 空任务删除 → 持久化。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        store.add("买牛奶")
        store.add("写报告")
        store.add("回邮件")
        w = MainWindow(store)
        w.show()
        app.processEvents()

        # 3 个活跃任务显示在列表
        assert len(w._active_items) == 3

        # 完成第一个
        first = list(w._active_items.keys())[0]
        w.on_complete(first)
        app.processEvents()
        assert len(w._active_items) == 2
        assert len(store.completed_tasks()) == 1
        assert w.footer_btn.text().startswith("已完成  1")

        # 展开已完成面板并恢复
        w.toggle_completed()
        assert w.completed_panel.isVisible()
        w.on_restore(first)
        app.processEvents()
        assert len(w._active_items) == 3
        assert len(store.completed_tasks()) == 0
        assert w.footer_btn.text().startswith("已完成  0")

        # 新建任务并填文本(默认展示 label,需先进入编辑态)
        w.add_task()
        app.processEvents()
        new_item = list(w._active_items.values())[-1]
        new_item.start_edit()
        new_item.edit.setPlainText("新任务")
        new_item._on_editing_finished()
        app.processEvents()
        assert len(w._active_items) == 4
        new_id = list(w._active_items.keys())[-1]
        assert store.get(new_id).text == "新任务"

        # 空任务失焦应被删除
        w.add_task()
        app.processEvents()
        empty_item = list(w._active_items.values())[-1]
        empty_item.start_edit()
        empty_item.edit.setPlainText("")
        empty_item._on_editing_finished()
        app.processEvents()
        assert len(w._active_items) == 4  # 空的被删,回到 4

        # 持久化:重开后活跃任务数一致
        store2 = TaskStore(Path(d) / "tasks.json")
        assert len(store2.active_tasks()) == len(store.active_tasks())


def test_empty_task_completed_is_deleted(app):
    """空任务被点完成时直接删除,不进已完成栏。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store)
        w.show()
        w.add_task()
        app.processEvents()
        empty_id = list(w._active_items.keys())[-1]
        w.on_complete(empty_id)
        app.processEvents()
        assert len(w._active_items) == 0
        assert len(store.completed_tasks()) == 0
        assert store.get(empty_id) is None


def test_empty_new_task_leaves_no_history_record(app):
    """点 + 后未输入任何内容就失焦,不应在历史记录留下空任务。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        w.add_task()
        app.processEvents()
        empty_item = list(w._active_items.values())[-1]
        empty_item.start_edit()
        empty_item._on_editing_finished()  # 模拟未输入直接点空白处失焦
        app.processEvents()

        assert len(w._active_items) == 0
        assert store.history_tasks() == []
        assert store.tasks == []


def test_persistence_reload_restores_ui(app):
    """重开后 UI 正确恢复活跃/已完成任务。"""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "tasks.json"
        s1 = TaskStore(p)
        s1.add("活跃任务")
        done = s1.add("已完成任务")
        s1.complete(done.id)

        s2 = TaskStore(p)
        w = MainWindow(s2)
        w.show()
        app.processEvents()
        assert len(w._active_items) == 1
        assert w.footer_btn.text().startswith("已完成  1")


def test_lock_hides_controls_and_unlock_restores(app):
    """锁定后隐藏控件和滚动条，分隔线随文本左移，解锁恢复。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        for index in range(20):
            store.add(f"任务 {index}")
        w = MainWindow(store)
        w.show()
        app.processEvents()
        item = list(w._active_items.values())[0]
        bar = w.scroll.verticalScrollBar()
        unlocked_separator_left = item._separator_left()
        assert item.dot.isVisible()
        assert bar.isVisible()
        assert w.scroll.verticalScrollBarPolicy() == Qt.ScrollBarAsNeeded

        w.set_locked(True)
        app.processEvents()
        assert not item.dot.isVisible()
        assert item._separator_left() == item.stack.geometry().left()
        assert item._separator_left() < unlocked_separator_left
        stack_left = item.stack.mapTo(w, QPoint()).x()
        stack_right = stack_left + item.stack.width()
        assert stack_left == w.width() - stack_right
        assert not w._inline_add_btn.isVisible()
        assert w.header.lock_btn.isVisible()
        assert w.header.lock_btn._locked
        assert not w.footer_btn.isVisible()
        assert not bar.isVisible()
        assert w.scroll.verticalScrollBarPolicy() == Qt.ScrollBarAlwaysOff

        w.unlock()
        app.processEvents()
        assert item.dot.isVisible()
        assert w.header.lock_btn.isVisible()
        assert not w.header.lock_btn._locked
        assert bar.isVisible()
        assert w.scroll.verticalScrollBarPolicy() == Qt.ScrollBarAsNeeded


def test_click_lock_icon_toggles_lock_and_unlock(app):
    """回归:点击右上锁头图标可锁定,再点一次立即解锁并恢复全部控件。

    用 QTest.mouseClick 真实走一遍事件管线(含窗口 eventFilter),
    防止锁头点击被边缘缩放逻辑吞掉、或解锁后控件可见性不刷新。
    """
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        store.add("任务一")
        w = MainWindow(store)
        w.show()
        app.processEvents()
        item = list(w._active_items.values())[0]

        QTest.mouseClick(w.header.lock_btn, Qt.LeftButton, pos=QPoint(14, 14))
        app.processEvents()
        assert w._locked
        assert not item.dot.isVisible()
        assert not w._inline_add_btn.isVisible()
        assert not w.footer_btn.isVisible()

        QTest.mouseClick(w.header.lock_btn, Qt.LeftButton, pos=QPoint(14, 14))
        app.processEvents()
        assert not w._locked
        assert item.dot.isVisible()
        assert w._inline_add_btn.isVisible()
        assert w.footer_btn.isVisible()


def test_macos_style_header_structure(app):
    """标题栏保留标语与锁头图标、底部保留行内加号。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store)

        assert w.header.title_label.text() == "JUST DO IT."
        assert w.header.height() == 40
        assert w.header.lock_btn.width() == 28
        assert w._inline_add_btn.height() == 36
        assert "QPushButton#inlineAddBtn" in w.container.styleSheet()
        assert w._inline_add_btn.text() == "新建任务"


def test_task_rows_stay_compact_when_window_grows(app):
    """窗口变高时，任务行保持紧凑，额外空间留在列表底部。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        store.add("任务一")
        store.add("任务二")
        w = MainWindow(store)
        w.show()
        app.processEvents()

        heights_before = [item.height() for item in w._active_items.values()]
        assert max(heights_before) <= 48
        w.resize(w.width(), w.height() + 240)
        app.processEvents()
        heights_after = [item.height() for item in w._active_items.values()]

        assert heights_after == heights_before


def test_edit_height_follows_task_text(app):
    """编辑框只占文本所需高度，多行内容再相应增长。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("短任务")
        w = MainWindow(store)
        w.show()
        app.processEvents()

        item = w._active_items[task.id]
        item.start_edit()
        app.processEvents()
        single_line_height = item.edit.height()
        assert not item.edit.textCursor().hasSelection()
        assert item.edit.minimumHeight() == item.edit.maximumHeight()
        assert single_line_height >= item.edit.fontMetrics().lineSpacing() + 14

        item.edit.setPlainText("第一行\n第二行\n第三行")
        app.processEvents()
        assert item.edit.height() > single_line_height
        assert item.edit.height() == item.stack.height()
        assert item.edit.verticalScrollBar().maximum() == 0
        assert item.edit.verticalScrollBar().value() == 0

        item._on_editing_finished()
        app.processEvents()
        assert item.stack.height() == item.label.height()
        assert item.height() >= item.dot.height() + 8

        item.start_edit()
        app.processEvents()
        assert item.edit.toPlainText() == "第一行\n第二行\n第三行"
        assert item.edit.height() > single_line_height
        assert not item.edit.textCursor().hasSelection()
        assert item.edit.verticalScrollBar().maximum() == 0
        assert item.edit.verticalScrollBar().value() == 0


def test_long_text_stays_visible_after_reopening_and_resizing(app):
    """长文本重新编辑和缩窄窗口后，编辑框仍完整容纳文本。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        text = "这是一段用于验证自动换行和重新编辑的较长任务文本。" * 4
        task = store.add(text)
        w = MainWindow(store)
        w.show()
        app.processEvents()

        item = w._active_items[task.id]
        item.start_edit()
        app.processEvents()
        first_height = item.edit.height()
        assert item.edit.textCursor().position() == len(text)
        assert not item.edit.textCursor().hasSelection()

        item._on_editing_finished()
        w.resize(220, w.height())
        app.processEvents()
        assert item.label.height() >= item.label.heightForWidth(item.label.width())

        item.start_edit()
        app.processEvents()
        assert item.edit.toPlainText() == text
        assert item.edit.textCursor().position() == len(text)
        assert item.edit.height() >= first_height
        assert item.edit.verticalScrollBar().maximum() == 0
        assert item.edit.verticalScrollBar().value() == 0


def test_unbreakable_long_string_wraps_and_does_not_stretch_window(app):
    """连续无空格长串(如纯数字)应换行显示,且不把任务行撑到内容宽度。

    历史 bug 1:QLabel.wordWrap 只在词边界换行,纯数字/无空格长串没有
    断行点,minimumSizeHint 返回整行宽度,把任务行和窗口撑爆。
    修复:展示文本经 _wrap_for_label 在每个字符后注入零宽空格(U+200B)
    提供断行点;label 水平方向用 QSizePolicy.Ignored,宽度不参与布局。
    store 里的文本始终是原始内容,不含零宽空格。
    """
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("1" * 364)
        store.add("正常任务")
        w = MainWindow(store)
        w.resize(320, 460)
        w.show()
        for _ in range(5):
            app.processEvents()

        item = w._active_items[task.id]
        # 数字长串确实换行了:高度超过单行行高
        assert item.label.height() > item.label.fontMetrics().lineSpacing() + 1
        # 任务行宽度受窗口约束,不被长串撑开
        assert item.width() <= w.width()
        assert item.stack.width() <= w.width()
        # 行高足够容纳全部换行后的文本
        assert item.label.height() >= item.label.heightForWidth(item.label.width())

        # 缩窄窗口后约束依然成立,且换行更多(高度增加)
        h_before = item.label.height()
        w.resize(220, w.height())
        for _ in range(5):
            app.processEvents()
        assert item.stack.width() <= w.width()
        assert item.label.height() > h_before

        # store 不被零宽空格污染
        assert "​" not in store.get(task.id).text

        # 重开后同样成立
        store2 = TaskStore(Path(d) / "tasks.json")
        w2 = MainWindow(store2)
        w2.resize(320, 460)
        w2.show()
        for _ in range(5):
            app.processEvents()
        item2 = w2._active_items[task.id]
        assert item2.stack.width() <= w2.width()
        assert item2.label.height() > item2.label.fontMetrics().lineSpacing() + 1


def test_grip_drag_reorders_tasks_and_persists(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        path = root / "tasks.json"
        store = TaskStore(path)
        first = store.add("第一")
        second = store.add("第二")
        third = store.add("第三")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        item = w._active_items[first.id]
        target = w._active_items[third.id]
        win_pos = QPoint(w.pos())
        handle = item.grip
        assert handle.cursor().shape() == Qt.OpenHandCursor
        grip_local = handle.rect().center()
        press_global = handle.mapToGlobal(grip_local)
        press = QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(grip_local),
            QPointF(press_global),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(handle, press)
        assert item._dragging is False
        assert QApplication.overrideCursor() is None

        drop_global = target.mapToGlobal(QPoint(target.width() // 2, target.height() + 8))
        move = QMouseEvent(
            QEvent.MouseMove,
            QPointF(handle.mapFromGlobal(drop_global)),
            QPointF(drop_global),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(handle, move)
        app.processEvents()
        assert item._dragging is True
        assert QApplication.overrideCursor() is not None
        assert QApplication.overrideCursor().shape() == Qt.ClosedHandCursor
        assert w._drag_pos is None and w.pos() == win_pos
        assert [row.task.id for row in w._ordered_task_items()] == [second.id, third.id, first.id]

        release = QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(handle.mapFromGlobal(drop_global)),
            QPointF(drop_global),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(handle, release)
        app.processEvents()
        assert item._dragging is False
        assert QApplication.overrideCursor() is None
        assert item.label.cursor().shape() == Qt.IBeamCursor
        assert [task.id for task in TaskStore(path).active_tasks()] == [second.id, third.id, first.id]


def test_edge_hover_sets_resize_cursor(app):
    """鼠标悬停到窗口边缘/角落时,容器光标变为对应的缩放光标。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        store.add("任务一")
        w = MainWindow(store)
        w.move(0, 0)
        w.resize(300, 440)
        w.show()
        app.processEvents()

        def hover(gx, gy):
            ev = QMouseEvent(
                QEvent.MouseMove, QPointF(1, 1), QPointF(gx, gy),
                Qt.NoButton, Qt.NoButton, Qt.NoModifier,
            )
            w.eventFilter(w.container, ev)
            oc = QApplication.overrideCursor()
            return oc.shape() if oc is not None else Qt.ArrowCursor

        wd, ht = w.width(), w.height()
        assert hover(wd - 1, ht // 2) == Qt.SizeHorCursor      # 右边 → ↔
        assert hover(wd // 2, ht - 1) == Qt.SizeVerCursor      # 下边 → ↕
        assert hover(wd - 1, ht - 1) == Qt.SizeFDiagCursor     # 右下角 → ↖↘
        assert hover(1, ht - 1) == Qt.SizeBDiagCursor          # 左下角 → ↗↙
        assert hover(wd - 1, 1) == Qt.SizeBDiagCursor          # 右上角 → ↗↙
        assert hover(wd // 2, ht // 2) == Qt.ArrowCursor       # 中间 → 箭头
        w._apply_edge_cursor(None)  # 复位,避免污染后续测试


def test_collapsed_footer_bottom_edge_can_resize(app):
    """已完成栏折叠时,footer 底边仍能拖拽缩放窗口。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        store.add("任务一")
        w = MainWindow(store)
        w.move(0, 0)
        w.resize(300, 440)
        w.show()
        app.processEvents()

        old_h = w.height()
        x = w.width() // 2
        y = old_h - 1
        press = QMouseEvent(
            QEvent.MouseButtonPress, QPointF(x, y), QPointF(x, y),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        )
        assert w.eventFilter(w.footer_btn, press) is True

        move = QMouseEvent(
            QEvent.MouseMove, QPointF(x, y + 30), QPointF(x, y + 30),
            Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
        )
        assert w.eventFilter(w.footer_btn, move) is True

        release = QMouseEvent(
            QEvent.MouseButtonRelease, QPointF(x, y + 30), QPointF(x, y + 30),
            Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
        )
        assert w.eventFilter(w.footer_btn, release) is True
        assert w.height() > old_h
        w._apply_edge_cursor(None)


def test_completed_right_click_delete(app):
    """已完成任务通过右键删除信号删除后,store 与面板同步。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        t = store.add("做完的")
        store.complete(t.id)
        w = MainWindow(store)
        w.show()
        app.processEvents()
        assert len(store.completed_tasks()) == 1

        # 模拟已完成行右键 → 删除
        w.completed_panel.deleted.emit(t.id)
        app.processEvents()
        assert len(store.completed_tasks()) == 0
        assert store.get(t.id) is t
        assert t.deleted is True
        assert store.history_tasks() == [t]
        assert w.footer_btn.text().startswith("已完成  0")


def test_completed_text_is_always_plain_text(app):
    """HTML 形态的任务完成后仍按字面显示，不改变内容样式。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("<b>字面标签</b>")
        store.complete(task.id)
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        row = w.completed_panel._row_for[task.id]
        label = row.findChild(QLabel)

        assert label.textFormat() == Qt.PlainText
        # label 存的是注入零宽空格的展示文本,去掉 ZWSP 后应还原原始文本
        assert label.text().replace("​", "") == "<b>字面标签</b>"
        # store 里始终是原始文本,不含零宽空格
        assert "​" not in store.get(task.id).text


def test_completed_panel_wraps_long_unbreakable_text(app):
    """已完成面板的连续数字/无空格长串也能换行显示。

    与主列表同源 bug:QLabel.wordWrap 只在词边界换行。已完成行同样
    注入零宽空格提供断行点,label 水平方向 Ignored 防撑宽。
    """
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("2" * 200)
        store.complete(task.id)
        store.add("正常任务")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.resize(320, 460)
        w.show()
        for _ in range(5):
            app.processEvents()

        # 展开已完成面板(否则面板隐藏态宽度是残留值,断言无意义)
        w.toggle_completed()
        for _ in range(5):
            app.processEvents()

        row = w.completed_panel._row_for[task.id]
        label = row.findChild(QLabel)
        line_h = label.fontMetrics().lineSpacing()
        # 数字长串确实换行了
        assert label.height() > line_h + 1
        # 行没有被撑到内容宽度
        assert row.width() <= w.width()
        # content_height 能反映完整换行后的内容高度
        assert w.completed_panel.content_height() > line_h * 2
        # store 不被零宽空格污染
        assert "​" not in store.get(task.id).text


def test_collapsing_completed_panel_keeps_manual_height_change(app):
    """展开状态下手动调整的高度，在折叠后继续保留。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        app.processEvents()

        collapsed_h = w.height()
        w.toggle_completed()
        w.resize(w.width(), w.height() + 80)
        w.toggle_completed()

        assert w.height() == collapsed_h + 80


def test_settings_window_closes_with_main_window(app):
    """独立设置窗口不能在主窗口关闭后继续让应用驻留。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        w.open_settings()
        app.processEvents()
        settings_win = w._settings_win
        assert settings_win.isVisible()

        w.close()
        app.processEvents()
        assert not settings_win.isVisible()


def test_dot_only_completes_when_released_inside(app):
    """在圆点按下后拖出再释放，不应误完成任务。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("任务")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        app.processEvents()
        dot = w._active_items[task.id].dot

        QTest.mousePress(dot, Qt.LeftButton, pos=QPoint(9, 9))
        QTest.mouseRelease(dot, Qt.LeftButton, pos=QPoint(-2, -2))
        app.processEvents()
        assert store.get(task.id).completed is False

        QTest.mouseClick(dot, Qt.LeftButton, pos=QPoint(9, 9))
        app.processEvents()
        assert store.get(task.id).completed is True


def test_font_settings_apply_and_flush_on_immediate_close(app):
    """字体名称/字号立即生效，防抖期内退出也必须保存。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        settings_path = root / "settings.json"
        store = TaskStore(root / "tasks.json")
        task = store.add("带样式任务")
        w = MainWindow(store, settings_path=settings_path)
        w.show()
        w.settings.font_family = "Arial"
        w.settings.font_size = 16
        w._on_settings_changed()

        font = w._active_items[task.id].label.font()
        assert font.family() == "Arial"
        assert font.pixelSize() == 16

        w.close()
        loaded = AppSettings.load(settings_path)
        assert loaded.font_family == "Arial"
        assert loaded.font_size == 16


def test_double_click_task_text_starts_edit_unless_locked(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("点我编辑")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()
        item = w._active_items[task.id]

        QTest.mouseClick(item.label, Qt.LeftButton)
        app.processEvents()
        assert item.stack.currentIndex() == item._LABEL_PAGE

        QTest.mouseDClick(item.label, Qt.LeftButton)
        app.processEvents()
        assert item.stack.currentIndex() == item._EDIT_PAGE

        item._exit_edit()
        w.set_locked(True)
        QTest.mouseDClick(item.label, Qt.LeftButton)
        app.processEvents()
        assert item.stack.currentIndex() == item._LABEL_PAGE


def test_keyboard_shortcuts_create_and_toggle_lock(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        w.activateWindow()
        app.processEvents()

        QTest.keyClick(w, Qt.Key_N, Qt.ControlModifier)
        app.processEvents()
        assert len(store.active_tasks()) == 1
        new_item = list(w._active_items.values())[-1]
        new_item.edit.setPlainText("快捷键任务")
        new_item._on_editing_finished()

        QTest.keyClick(w, Qt.Key_L, Qt.ControlModifier)
        app.processEvents()
        assert w._locked
        QTest.keyClick(w, Qt.Key_N, Qt.ControlModifier)
        app.processEvents()
        assert len(store.active_tasks()) == 1


def test_deleted_task_can_be_restored_from_history_window(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("不要删我")
        second = store.add("第二个任务")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        w.on_delete(task.id)
        app.processEvents()
        assert task.deleted is True
        assert task.id not in w._active_items

        w.open_history()
        history = w._history_win
        item = history.tree.topLevelItem(0)
        assert item.data(0, Qt.UserRole) == task.id
        item.setCheckState(0, Qt.Checked)
        history.restore_selected()
        app.processEvents()
        assert store.get(task.id) is task
        assert task.deleted is False
        assert task.id in w._active_items
        visible_ids = [
            w.list_layout.itemAt(index).widget().task.id
            for index in range(2)
        ]
        assert visible_ids == [task.id, second.id]


def test_history_window_batch_permanently_deletes_selected(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        completed = store.add("完成项")
        deleted = store.add("删除项")
        store.complete(completed.id)
        store.delete(deleted.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.open_history()
        history = w._history_win

        history._toggle_all()
        history.delete_selected(confirm=False)
        app.processEvents()

        assert store.history_tasks() == []
        assert history.tree.topLevelItemCount() == 0


def test_loaded_rows_do_not_animate_but_new_rows_do(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        existing = store.add("已有任务")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        assert w._active_items[existing.id].graphicsEffect() is None
        w.add_task()
        new_item = list(w._active_items.values())[-1]
        assert new_item.graphicsEffect() is not None


def test_completed_panel_uses_content_height_and_stays_on_screen(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("已完成")
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        screen = QApplication.primaryScreen().availableGeometry()
        w.resize(320, 300)
        w.move(screen.left() + 20, screen.bottom() - w.height() + 1)
        w.show()
        app.processEvents()

        w.toggle_completed()
        app.processEvents()
        assert 42 <= w._expanded_panel_h < 160
        assert w.frameGeometry().bottom() <= screen.bottom()


def test_completed_panel_keeps_height_after_complete_restore_and_delete(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        active = store.add("待完成")
        completed = []
        for index in range(5):
            task = store.add(f"完成任务 {index}")
            store.complete(task.id)
            completed.append(task)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        w.toggle_completed()
        app.processEvents()
        initial_height = w.completed_panel.height()
        assert initial_height > 80

        w.on_complete(active.id)
        app.processEvents()
        assert w.completed_panel.height() > 80

        w.on_restore(completed[0].id)
        app.processEvents()
        assert w.completed_panel.height() > 80

        w.on_delete(completed[1].id)
        app.processEvents()
        assert w.completed_panel.height() > 80


def test_window_geometry_is_restored_and_clamped_to_screen(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        settings_path = root / "settings.json"
        settings = AppSettings(
            window_x=100000,
            window_y=100000,
            window_width=360,
            window_height=500,
        )
        settings.save(settings_path)
        w = MainWindow(TaskStore(root / "tasks.json"), settings_path=settings_path)
        screen = QApplication.primaryScreen().availableGeometry()

        assert screen.contains(w.frameGeometry().topLeft())
        assert w.width() == 360
        assert w.height() == 500


def test_empty_hint_visibility_follows_task_count(app):
    """无活跃任务时显示引导提示,有任务时隐藏。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()
        assert w._empty_hint.isVisible()

        w.add_task()
        app.processEvents()
        new_item = list(w._active_items.values())[-1]
        new_item.edit.setPlainText("第一个任务")
        new_item._on_editing_finished()
        app.processEvents()
        assert not w._empty_hint.isVisible()

        # 完成唯一任务(非空,进已完成栏)后列表又空了
        only_id = list(w._active_items.keys())[0]
        w.on_complete(only_id)
        app.processEvents()
        assert w._empty_hint.isVisible()


def test_expand_collapse_restores_exact_geometry(app):
    """展开/折叠已完成面板后,窗口几何精确回到原位。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("做完的")
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.move(120, 80)
        w.resize(300, 400)
        w.show()
        app.processEvents()
        geo = (w.x(), w.y(), w.width(), w.height())

        w.toggle_completed()
        app.processEvents()
        assert w.height() == geo[3] + w._expanded_panel_h

        w.toggle_completed()
        app.processEvents()
        assert (w.x(), w.y(), w.width(), w.height()) == geo
        assert w._panel_lift == 0


def test_expand_near_screen_bottom_lifts_and_collapse_restores(app):
    """贴屏幕底边展开时窗口上移避让,折叠后精确回到原位。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("做完的")
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        screen = QApplication.primaryScreen().availableGeometry()
        w.resize(320, 320)
        w.move(screen.left() + 40, screen.bottom() - 320 + 1)
        w.show()
        app.processEvents()
        y0, h0 = w.y(), w.height()

        w.toggle_completed()
        app.processEvents()
        assert w.frameGeometry().bottom() <= screen.bottom()
        assert w.y() < y0
        assert w._panel_lift > 0

        w.toggle_completed()
        app.processEvents()
        assert w.height() == h0
        assert w.y() == y0
        assert w._panel_lift == 0


def test_expanded_panel_shrink_then_collapse_restores(app):
    """展开期间面板内容变少(高度收缩),折叠后仍精确回到原位。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("做完的")
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        screen = QApplication.primaryScreen().availableGeometry()
        w.resize(320, 320)
        w.move(screen.left() + 40, screen.bottom() - 320 + 1)
        w.show()
        app.processEvents()
        y0, h0 = w.y(), w.height()

        w.toggle_completed()
        app.processEvents()
        expanded_h = w.height()

        # 删掉唯一的已完成任务 → 面板高度收缩
        w.on_delete(task.id)
        app.processEvents()
        assert w.height() < expanded_h

        w.toggle_completed()
        app.processEvents()
        assert w.height() == h0
        assert w.y() == y0
        assert w._panel_lift == 0


def test_edge_fade_pixmap_is_cached_until_resize_or_theme_change(app):
    """羽化位图只在尺寸/主题变化时重建。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.resize(300, 400)
        w.show()
        app.processEvents()

        pm1 = w._edge_fade_pixmap()
        pm2 = w._edge_fade_pixmap()
        assert pm1 is pm2

        w.resize(310, 400)
        app.processEvents()
        pm3 = w._edge_fade_pixmap()
        assert pm3 is not pm1


def test_single_instance_lock_blocks_second_acquire(tmp_path):
    """同一数据目录的第二个实例拿不到锁。"""
    from sticky_tasks.single_instance import SingleInstance

    first = SingleInstance(tmp_path)
    assert first.try_acquire() is True
    second = SingleInstance(tmp_path)
    assert second.try_acquire() is False


# ---- 图钉置顶 / 眼睛隐藏文本 / 最小化菜单 ----
def test_pin_toggles_stays_on_top_and_persists(app):
    """图钉切换置顶,状态写入 settings 跨重启保持。

    运行时置顶走原生 SetWindowPos(不重建窗口、不闪烁),
    故这里只验证按钮状态与持久化;启动恢复另测 windowFlags。
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        w.set_always_on_top(True)
        app.processEvents()
        assert w.header.pin_btn._pinned
        w._flush_settings_save()
        assert AppSettings.load(root / "settings.json").always_on_top is True

        w.set_always_on_top(False)
        app.processEvents()
        assert not w.header.pin_btn._pinned
        w._flush_settings_save()
        assert AppSettings.load(root / "settings.json").always_on_top is False


def test_pin_state_restored_on_startup(app):
    """重启后按 settings 恢复置顶态(状态模型 + 按钮同步)。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        AppSettings(always_on_top=True).save(root / "settings.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        assert w._always_on_top is True
        assert w.header.pin_btn._pinned


def test_eye_masks_text_across_views(app):
    """隐藏态下主列表、已完成面板、历史窗口统一显示掩码,新建任务同样掩码。"""
    from sticky_tasks.task_item import TEXT_MASK

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        store.add("保留的任务")
        done = store.add("机密任务")
        store.complete(done.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        item = list(w._active_items.values())[0]
        assert "保留的任务" in item.label.text().replace("\u200b", "")

        w.set_text_hidden(True)
        assert item.label.text() == TEXT_MASK
        w.toggle_completed()
        app.processEvents()
        row = w.completed_panel._row_for[done.id]
        assert row.findChild(QLabel).text() == TEXT_MASK

        # 隐藏态下新建并编辑任务,提交后仍为掩码(编辑框内是真实文本)
        w.add_task()
        app.processEvents()
        new_item = list(w._active_items.values())[-1]
        new_item.start_edit()
        new_item.edit.setPlainText("新增机密")
        new_item._on_editing_finished()
        app.processEvents()
        assert new_item.label.text() == TEXT_MASK

        # 历史窗口同步掩码
        w.open_history()
        hw = w._history_win
        texts = [
            hw.tree.topLevelItem(i).text(0)
            for i in range(hw.tree.topLevelItemCount())
        ]
        assert texts == [TEXT_MASK]

        # 恢复显示
        w.set_text_hidden(False)
        assert "保留的任务" in item.label.text().replace("\u200b", "")
        assert new_item.label.text().replace("\u200b", "") == "新增机密"
        assert "机密任务" in row.findChild(QLabel).text().replace("\u200b", "")


def test_header_menu_contains_quit_and_minimize(app, monkeypatch):
    """顶部栏右键菜单含退出与最小化(替换模块内 QMenu 避免真弹菜单)。"""
    from sticky_tasks import main_window as mw

    captured = {}

    class FakeMenu:
        def __init__(self, parent=None):
            self._texts = []

        def addAction(self, text, slot=None):
            self._texts.append(text)

        def exec(self, *args):
            captured["actions"] = list(self._texts)
            return None

    monkeypatch.setattr(mw, "QMenu", FakeMenu)
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show_header_menu(QPoint(0, 0))
    assert captured["actions"][-2:] == ["退出", "最小化"]


def test_locked_header_right_click_is_ignored(app, monkeypatch):
    """锁定态下右键顶部栏不弹菜单。"""
    from sticky_tasks import main_window as mw
    from PySide6.QtGui import QContextMenuEvent

    captured = {}

    class FakeMenu:
        def __init__(self, parent=None):
            pass

        def addAction(self, text, slot=None):
            pass

        def exec(self, *args):
            captured["shown"] = True
            return None

    monkeypatch.setattr(mw, "QMenu", FakeMenu)
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.set_locked(True)
        ev = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(5, 5),
        )
        w.header.contextMenuEvent(ev)
    assert "shown" not in captured


# ---- 托盘常驻 / 单实例唤醒 ----
def test_close_hides_when_tray_present_and_resets_cursor(app):
    """托盘可用时关闭=隐藏,且必须复位应用级 override 光标。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w._can_hide_to_tray = True  # 模拟 main.py 已装上托盘
        w.show()
        app.processEvents()
        w._apply_edge_cursor("left")
        assert QApplication.overrideCursor() is not None

        w.close()
        app.processEvents()

        assert w.isVisible() is False
        # 不复位会锁死整个桌面的鼠标指针
        assert QApplication.overrideCursor() is None
        w._quitting = True  # 复位,避免影响后续用例


def test_close_quits_when_no_tray(app):
    """没有托盘时必须真的关掉窗口,不能留下不可达的隐藏进程。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        assert w._can_hide_to_tray is False
        w.show()
        app.processEvents()

        w.close()
        app.processEvents()

        assert w.isVisible() is False


def test_header_menu_hides_to_tray_when_taskbar_icon_removed(app, monkeypatch):
    """任务栏按钮摘掉后,"最小化"必须换成"隐藏到托盘"。"""
    from sticky_tasks import main_window as mw

    captured = {}

    class FakeMenu:
        def __init__(self, parent=None):
            self._texts = []

        def addAction(self, text, slot=None):
            self._texts.append(text)

        def exec(self, *args):
            captured["actions"] = list(self._texts)
            return None

    monkeypatch.setattr(mw, "QMenu", FakeMenu)
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w._can_hide_to_tray = True
        w.show_header_menu(QPoint(0, 0))
    assert captured["actions"][-2:] == ["退出", "隐藏到托盘"]


def test_instance_channel_wakes_existing_instance(app, tmp_path):
    """第二个实例能通过本地套接字叫醒第一个实例(拿到确认回包才算数)。"""
    import subprocess
    import time

    from sticky_tasks.single_instance import InstanceChannel

    first = InstanceChannel(tmp_path)
    hits = []
    first.show_requested.connect(lambda: hits.append(1))
    first.host()

    root = Path(__file__).resolve().parent.parent
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from PySide6.QtCore import QCoreApplication\n"
        "from sticky_tasks.single_instance import InstanceChannel\n"
        "app = QCoreApplication(sys.argv)\n"
        "ok = InstanceChannel(Path(sys.argv[1])).notify_existing()\n"
        "sys.exit(0 if ok else 1)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=str(root),
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    deadline = time.monotonic() + 10
    while proc.poll() is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert proc.poll() is not None, "子进程唤醒调用超时未返回"
    for _ in range(50):
        app.processEvents()
    assert proc.returncode == 0
    assert hits == [1]

# ---- 两层树:子项 / 折叠 / 级联完成 / 拖拽换组 ----

def _tree_window(root):
    store = TaskStore(root / "tasks.json")
    parent = store.add("本周")
    child = store.add("写周报", parent_id=parent.id)
    other = store.add("别的")
    w = MainWindow(store, settings_path=root / "settings.json")
    w.show()
    QApplication.processEvents()
    return store, w, parent, child, other


def test_child_row_is_indented_and_parent_gets_chevron(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))

        item = w._active_items[child.id]
        assert item.level == 1
        assert item._layout.contentsMargins().left() > w._active_items[parent.id]._layout.contentsMargins().left()
        # 父项出现折叠箭头且加粗
        assert w._active_items[parent.id].chev.isVisible()
        assert not item.chev.isVisible()
        assert w._active_items[parent.id].label.font().weight() == QFont.DemiBold
        # 行顺序:父项紧跟子项
        assert [row.task.id for row in w._ordered_task_items()] == [
            parent.id, child.id, other.id,
        ]


def test_plus_button_adds_child_and_starts_edit(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))

        plus = w._active_items[other.id].plus
        assert plus.isVisible()
        QTest.mouseClick(plus, Qt.LeftButton)
        app.processEvents()

        added = store.active_children(other.id)
        assert len(added) == 1
        item = w._active_items[added[0].id]
        assert item.level == 1
        assert item.stack.currentIndex() == item._EDIT_PAGE   # 直接进入编辑
        assert [row.task.id for row in w._ordered_task_items()] == [
            parent.id, child.id, other.id, added[0].id,
        ]


def test_plus_button_expands_collapsed_parent(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        w.on_toggle_collapse(parent.id)
        app.processEvents()
        assert store.get(parent.id).collapsed is True

        QTest.mouseClick(w._active_items[parent.id].plus, Qt.LeftButton)
        app.processEvents()

        assert store.get(parent.id).collapsed is False
        added = [t for t in store.active_children(parent.id) if t.id != child.id]
        assert len(added) == 1
        assert w._active_items[added[0].id].isVisible() is True


def test_plus_button_hidden_for_children_and_when_locked(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))

        # 子项不能再往下建一层
        assert w._active_items[child.id].plus.isVisible() is False
        assert w._active_items[other.id].plus.isVisible() is True

        w.set_locked(True)
        app.processEvents()
        assert w._active_items[other.id].plus.isVisible() is False
        assert w._active_items[parent.id].chev.isVisible() is False
        w.set_locked(False)
        app.processEvents()
        assert w._active_items[other.id].plus.isVisible() is True
        assert w._active_items[parent.id].chev.isVisible() is True


def test_collapse_hides_child_rows_and_persists(app):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store, w, parent, child, other = _tree_window(root)

        w.on_toggle_collapse(parent.id)
        app.processEvents()

        assert store.get(parent.id).collapsed is True
        assert w._active_items[child.id].isVisible() is False
        assert w._active_items[parent.id].isVisible() is True
        assert w._active_items[parent.id].chev.isVisible()

        # 重新打开窗口仍保持折叠
        w.close()
        w2 = MainWindow(TaskStore(root / "tasks.json"), settings_path=root / "settings.json")
        w2.show()
        app.processEvents()
        assert w2._active_items[child.id].isVisible() is False

        w2.on_toggle_collapse(parent.id)
        app.processEvents()
        assert w2._active_items[child.id].isVisible() is True


def test_completing_parent_cascades_to_children(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))

        w.on_complete(parent.id)
        app.processEvents()

        assert [t.id for t in store.active_tasks()] == [other.id]
        assert {t.id for t in store.completed_tasks()} == {parent.id, child.id}
        assert set(w._active_items) == {other.id}

        # 恢复父项时子项一起回来
        w.on_restore(parent.id)
        app.processEvents()
        assert [row.task.id for row in w._ordered_task_items()] == [
            other.id, parent.id, child.id,
        ]


def test_tab_keeps_inserting_text_while_editing(app):
    """Tab 不再兼职调层级,编辑框里保持 Qt 默认行为。"""
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        item = w._active_items[other.id]
        item.start_edit()
        app.processEvents()

        QTest.keyClick(item.edit, Qt.Key_Backtab)
        app.processEvents()
        assert store.get(other.id).parent_id is None
        assert item.level == 0


def test_drag_into_group_changes_parent(app):
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))

        dragged = w._active_items[other.id]
        target = w._active_items[child.id]
        drop_global = target.mapToGlobal(QPoint(target.width() // 2, target.height() // 4))
        _grip_drag(app, dragged, drop_global)

        assert store.get(other.id).parent_id == parent.id
        assert [t.id for t in store.ordered_active()] == [parent.id, other.id, child.id]


def test_empty_parent_is_completed_instead_of_deleted(app):
    """名字被清空的分组点完成时,不能把子项一起永久删掉。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        parent = store.add("分组")
        child = store.add("子任务", parent_id=parent.id)
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        app.processEvents()
        store.update_text(parent.id, "")   # 用户把分组名字清空了

        w.on_complete(parent.id)
        app.processEvents()

        assert store.get(parent.id) is not None
        assert store.get(child.id) is not None
        assert store.get(child.id).completed is True
        assert w._active_items == {}


def _enter_event(widget):
    """构造一个合法的 QEnterEvent:enterEvent 只认这个类型。"""
    pos = QPointF(widget.rect().center())
    return QEnterEvent(pos, pos, QPointF(widget.mapToGlobal(widget.rect().center())))


def test_chevron_sits_right_of_plus_and_plus_uses_icon_color(app):
    """父项右侧的顺序是「加号、箭头」,加号用主题图标色而不是强调蓝。"""
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        item = w._active_items[parent.id]
        lay = item._layout

        assert lay.indexOf(item.plus) < lay.indexOf(item.chev)
        assert item.chev.isVisible() is True
        assert item.plus._color == w.theme.icon_color
        assert item.plus._color != w.theme.accent_color


def test_leaving_row_clears_hover_so_rows_do_not_stay_lit(app):
    """鼠标划过之后只能剩一行高亮:Leave 必须无条件清掉悬停态。"""
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        first = w._active_items[parent.id]
        second = w._active_items[other.id]

        first.enterEvent(_enter_event(first))
        assert first._hovered is True
        assert first.plus._active is True

        # 从下往上划过:下一行 Enter,旧一行 Leave
        second.enterEvent(_enter_event(second))
        first.leaveEvent(QEvent(QEvent.Leave))
        app.processEvents()

        assert first._hovered is False
        assert first.plus._active is False
        assert second._hovered is True
        assert [k for k, v in w._active_items.items() if v._hovered] == [other.id]


def test_history_window_shows_parent_task_name(app):
    """历史列表按时间排,父子不折叠,所以要能看出子项属于哪条任务。"""
    from sticky_tasks.task_item import TEXT_MASK

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        parent = store.add("本周")
        child = store.add("写周报", parent_id=parent.id)
        alone = store.add("独立任务")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.on_complete(parent.id)      # 父项完成会连带子项
        app.processEvents()

        w.open_history()
        history = w._history_win
        rows = {
            history.tree.topLevelItem(i).data(0, Qt.UserRole): history.tree.topLevelItem(i)
            for i in range(history.tree.topLevelItemCount())
        }
        assert rows[parent.id].text(1) == "—"
        assert rows[child.id].text(1) == "本周"
        assert rows[child.id].text(0) == "写周报"
        assert alone.id not in rows

        # 隐私模式下上级名称同样要打码
        history.set_text_hidden(True)
        rows = {
            history.tree.topLevelItem(i).data(0, Qt.UserRole): history.tree.topLevelItem(i)
            for i in range(history.tree.topLevelItemCount())
        }
        assert rows[child.id].text(0) == TEXT_MASK
        assert rows[child.id].text(1) == TEXT_MASK
        assert rows[parent.id].text(1) == "—"


def test_completed_panel_lists_each_task_and_marks_parent(app):
    """已完成面板逐条列出;子项标出上级,恢复子项时父项一起回来。"""
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        w.on_complete(parent.id)
        app.processEvents()
        w.toggle_completed()
        app.processEvents()

        # 父项和子项各占一行,子项标出它属于哪一组
        assert set(w.completed_panel._row_for) == {parent.id, child.id}
        parent_row = w.completed_panel._row_for[parent.id]
        child_row = w.completed_panel._row_for[child.id]
        assert parent_row.hint is None
        assert child_row.hint.text() == "↳ 本周"
        assert child_row.with_parent is True

        # 点子项恢复:父项作为容器一起回来,而不是把子项提升成顶层
        w.on_restore(child.id)
        app.processEvents()

        assert store.get(child.id).parent_id == parent.id
        assert [t.id for t in store.ordered_active()] == [other.id, parent.id, child.id]
        assert w.completed_panel._row_for == {}
        assert [r.task.id for r in w._ordered_task_items()] == [
            other.id, parent.id, child.id,
        ]


def test_completed_panel_restores_parent_group_from_parent_row(app):
    """点父项那一行恢复的是整组。"""
    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        w.on_complete(parent.id)
        app.processEvents()

        w.on_restore(parent.id)
        app.processEvents()

        assert [t.id for t in store.ordered_active()] == [other.id, parent.id, child.id]
        assert w.completed_panel._row_for == {}


def test_completed_panel_marks_child_completed_alone(app):
    """单独完成的子项自己占一行,标出上级;恢复后回到原分组。"""
    from sticky_tasks.task_item import TEXT_MASK

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        parent = store.add("本周")
        child = store.add("写周报", parent_id=parent.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        w.on_complete(child.id)          # 只完成子项,父项还在列表里
        app.processEvents()
        w.toggle_completed()
        app.processEvents()

        row = w.completed_panel._row_for[child.id]
        assert row.hint.text() == "↳ 本周"
        assert row.with_parent is False   # 上级还在列表里,无需连带恢复

        # 隐私模式:上级名称(含 tooltip)也要打码
        assert row.hint.toolTip() == "本周"
        w.set_text_hidden(True)
        assert row.hint.text() == f"↳ {TEXT_MASK}"
        assert row.hint.toolTip() == TEXT_MASK
        w.set_text_hidden(False)
        assert row.hint.text() == "↳ 本周"
        assert row.hint.toolTip() == "本周"

        w.on_restore(child.id)
        app.processEvents()
        assert [t.id for t in store.ordered_active()] == [parent.id, child.id]
        assert store.get(child.id).parent_id == parent.id


def test_drag_persists_when_last_moves_do_not_change_order(app):
    """真实拖动是一小步一小步走的:最后几步往往不再改变顺序,松手仍要落盘。

    曾经的 bug:每次移动都覆盖"顺序变过"标志,最后一步若是空操作就被置回 False,
    松手时整次拖动作废、行又弹回原位。
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        store.add("A")
        row_b = store.add("B")
        row_c = store.add("C")
        store.add("D")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        dragged = w._active_items[row_c.id]
        target = w._active_items[row_b.id]
        handle = dragged.grip
        grip = handle.rect().center()
        press_global = handle.mapToGlobal(grip)
        press = QMouseEvent(
            QEvent.MouseButtonPress,
            QPointF(grip),
            QPointF(press_global),
            Qt.LeftButton,
            Qt.LeftButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(handle, press)
        assert dragged._dragging is False

        drop_global = target.mapToGlobal(QPoint(target.width() // 2, target.height() // 4))
        steps = 6
        for index in range(1, steps + 1):
            pos = QPoint(
                press_global.x() + (drop_global.x() - press_global.x()) * index // steps,
                press_global.y() + (drop_global.y() - press_global.y()) * index // steps,
            )
            move = QMouseEvent(
                QEvent.MouseMove,
                QPointF(handle.mapFromGlobal(pos)),
                QPointF(pos),
                Qt.NoButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            QApplication.sendEvent(handle, move)
            app.processEvents()

        assert dragged._dragging is True
        # 到了目标位置后再晃两下(顺序不再变化),模拟松手前的停顿
        for _ in range(2):
            move = QMouseEvent(
                QEvent.MouseMove,
                QPointF(handle.mapFromGlobal(drop_global)),
                QPointF(drop_global),
                Qt.NoButton,
                Qt.LeftButton,
                Qt.NoModifier,
            )
            QApplication.sendEvent(handle, move)
            app.processEvents()

        release = QMouseEvent(
            QEvent.MouseButtonRelease,
            QPointF(handle.mapFromGlobal(drop_global)),
            QPointF(drop_global),
            Qt.LeftButton,
            Qt.NoButton,
            Qt.NoModifier,
        )
        QApplication.sendEvent(handle, release)
        app.processEvents()

        assert [it.task.text for it in w._ordered_task_items()] == ["A", "C", "B", "D"]
        assert [t.text for t in TaskStore(root / "tasks.json").active_tasks()] == [
            "A", "C", "B", "D",
        ]


def test_child_highlight_follows_indent(app):
    """子项的悬停/拖拽底框跟着缩进一块,左边不会多出一截。"""
    from sticky_tasks.task_item import CHILD_INDENT

    with tempfile.TemporaryDirectory() as d:
        store, w, parent, child, other = _tree_window(Path(d))
        parent_rect = w._active_items[parent.id]._highlight_rect()
        child_rect = w._active_items[child.id]._highlight_rect()

        assert parent_rect.left() == 4
        assert child_rect.left() == 4 + CHILD_INDENT
        assert child_rect.right() == parent_rect.right()

def test_row_height_refits_when_chevron_appears(app):
    """任务刚变成父项时,折叠箭头会占掉约 26px 宽度,行高必须重算。

    否则长文本在窄窗口里会少显示一行(最后一行被裁掉)。
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        # 22 个字在 240px 宽度下刚好折成两行,箭头一挤就变三行
        task = store.add(("一二三四五六七八九十" * 3)[:22])
        store.add("别的任务")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.resize(240, 400)
        w.show()
        app.processEvents()

        item = w._active_items[task.id]
        w.on_add_subtask(task.id)      # 变成父项:箭头出现,文字可用宽度变小
        app.processEvents()

        needed = item.label.heightForWidth(item.label.width())
        assert item.label.height() >= needed


# ---- 回归:独立窗口 / 加号悬停 / 面板让位 / 隐私模式 ----

def test_floating_windows_are_not_owned_by_main_window(app):
    """设置/历史窗口必须是不挂父窗口的独立窗口。

    挂父窗口时系统会把它们当"附属窗口",永远压在便签上面,
    三个窗口叠在一起时点主窗口也顶不到最前。
    """
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        app.processEvents()
        w.open_settings()
        w.open_history()
        app.processEvents()

        for win in (w._settings_win, w._history_win):
            assert win.parent() is None
            assert win.windowFlags() & Qt.Tool
            assert win.isVisible()

        w.close()
        app.processEvents()
        assert not w._settings_win.isVisible()
        assert not w._history_win.isVisible()


def test_floating_window_sits_beside_the_note(app):
    """独立窗口默认摆在便签右侧,不压住便签。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.move(40, 60)
        w.show()
        app.processEvents()
        w.open_settings()
        app.processEvents()

        assert w._settings_win.x() >= w.frameGeometry().right()


def test_plus_button_highlights_on_hover(app):
    """行尾加号悬停时要换成强调色,不能一直灰着。"""
    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("任务")
        w = MainWindow(store, settings_path=Path(d) / "settings.json")
        w.show()
        app.processEvents()
        plus = w._active_items[task.id].plus
        plus.set_active(True)
        normal = plus.grab().toImage()

        plus.enterEvent(QEnterEvent(QPointF(8, 8), QPointF(8, 8), QPointF(8, 8)))
        assert plus._hovered is True
        assert plus.grab().toImage() != normal

        plus.leaveEvent(QEvent(QEvent.Leave))
        assert plus._hovered is False
        assert plus.grab().toImage() == normal


def test_dragging_window_clears_panel_lift(app):
    """展开面板时自动上移过,用户再拖窗口后补偿量必须作废。

    否则退出时存的位置会比实际低一截,下次启动窗口往下跳。
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("做完的")
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        screen = QApplication.primaryScreen().availableGeometry()
        w.resize(320, 320)
        w.move(screen.left() + 40, screen.bottom() - 320 + 1)
        w.show()
        app.processEvents()
        w.toggle_completed()
        app.processEvents()
        assert w._panel_lift > 0

        # 模拟按住标题栏拖动
        w._drag_pos = QPoint(10, 10)
        w.mouseMoveEvent(QMouseEvent(
            QEvent.MouseMove,
            QPointF(10, 10),
            QPointF(60, 160),
            Qt.NoButton,
            Qt.LeftButton,
            Qt.NoModifier,
        ))
        app.processEvents()
        assert w._panel_lift == 0

        real_y = w.y()
        w._snapshot_geometry()
        assert w.settings.window_y == real_y


def test_privacy_mode_refits_expanded_panel(app):
    """眼睛切到隐藏后,已完成面板要按掩码高度重算,不能空出一大截。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        task = store.add("很长的任务" * 20)
        store.complete(task.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.resize(320, 460)
        w.show()
        app.processEvents()
        w.toggle_completed()
        app.processEvents()
        tall = w.completed_panel.height()

        w.set_text_hidden(True)
        app.processEvents()
        assert w.completed_panel.height() < tall
        assert w.completed_panel.height() == w.completed_panel.content_height()

        w.set_text_hidden(False)
        app.processEvents()
        assert w.completed_panel.height() == tall


def test_history_window_follows_interface_language(app):
    """英文界面下历史窗口不能还是中文。"""
    from sticky_tasks.history_window import HistoryWindow
    from sticky_tasks.i18n import set_language

    with tempfile.TemporaryDirectory() as d:
        store = TaskStore(Path(d) / "tasks.json")
        task = store.add("任务")
        store.complete(task.id)
        set_language("en")
        try:
            win = HistoryWindow(store)
            assert win.windowTitle() == "History"
            assert win.tree.headerItem().text(0) == "Task"
            assert win.select_all_btn.text() == "Select all"
            assert win.count_label.text() == "Items: 1"
        finally:
            set_language("zh")


def test_history_window_syncs_when_task_completed_or_deleted(app):
    """历史窗口开着时,主窗口里完成/删除的任务要立刻出现在里面。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        done = store.add("要完成的")
        gone = store.add("要删除的")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()
        w.open_history()
        app.processEvents()
        history = w._history_win
        assert history.tree.topLevelItemCount() == 0

        w.on_complete(done.id)
        app.processEvents()
        texts = [
            history.tree.topLevelItem(i).text(0)
            for i in range(history.tree.topLevelItemCount())
        ]
        assert texts == ["要完成的"]

        w.on_delete(gone.id)
        app.processEvents()
        texts = {
            history.tree.topLevelItem(i).text(0)
            for i in range(history.tree.topLevelItemCount())
        }
        assert texts == {"要完成的", "要删除的"}


def test_history_window_keeps_checks_after_refresh(app):
    """主窗口完成任务触发历史刷新时,不能把已勾选的项清掉。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        first = store.add("先完成的")
        second = store.add("后完成的")
        store.complete(first.id)
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()
        w.open_history()
        app.processEvents()
        history = w._history_win
        history.tree.topLevelItem(0).setCheckState(0, Qt.Checked)

        w.on_complete(second.id)
        app.processEvents()

        assert history._checked_ids() == [first.id]


# ---- 回归:空名字父项不能连带历史子项被永久删除 ----

def test_startup_cleanup_keeps_completed_child_of_empty_parent(app):
    """空名字父项 + 已完成的子项:启动清理不能把子项一起永久删掉。

    这种数据界面造不出来(空任务失焦即删),但手改或损坏的 tasks.json 可能有。
    """
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        parent = store.add("")
        child = store.add("写周报", parent_id=parent.id)
        store.complete(child.id)

        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        assert store.get(parent.id) is not None
        assert store.get(child.id) is not None
        assert store.get(child.id).completed is True
        w.close()


def test_deleting_empty_parent_keeps_completed_child_intact(app):
    """手动删掉空名字父项时,已完成子项不能被永久抹掉,也不该被误改成已删除。"""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        store = TaskStore(root / "tasks.json")
        w = MainWindow(store, settings_path=root / "settings.json")
        w.show()
        app.processEvents()

        # 窗口起来之后再造这种数据,避开启动清理
        parent = store.add("")
        child = store.add("写周报", parent_id=parent.id)
        store.complete(child.id)

        w.on_delete(parent.id)
        app.processEvents()

        assert store.get(child.id) is child
        assert child.deleted is False
        assert child.completed is True
        assert child in store.completed_tasks()
        assert parent.deleted is True
        w.close()


# ---- 回归测试:本轮审查修掉的 bug ----

def test_locked_window_history_cannot_unlock_or_rebuild_unlocked_rows(app, tmp_path):
    """锁定态下历史窗口不能恢复/删除;即使主列表重建也必须保持行级锁定。"""
    store = TaskStore(tmp_path / "tasks.json")
    active = store.add("活跃任务")
    done = store.add("已完成任务")
    store.complete(done.id)

    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    w.set_locked(True)
    w.open_history()
    hw = w._history_win
    app.processEvents()

    assert hw.restore_btn.isEnabled() is False
    assert hw.delete_btn.isEnabled() is False
    for index in range(hw.tree.topLevelItemCount()):
        hw.tree.topLevelItem(index).setCheckState(0, Qt.Checked)
    hw._update_actions()
    assert hw.restore_btn.isEnabled() is False
    assert hw.delete_btn.isEnabled() is False

    # 直接调用槽函数(或程序级触发)也不能绕过锁定
    hw.restore_selected()
    hw.delete_selected(confirm=False)
    assert store.get(done.id).completed is True
    assert store.get(done.id).deleted is False

    # 模拟内部重建列表:新行同样必须隐藏圆点、禁止进入编辑
    w._reload_task_views()
    app.processEvents()
    assert active.id in w._active_items
    for item in w._active_items.values():
        assert item.dot.isHidden() is True
        item.start_edit()
        assert item.stack.currentIndex() == item._LABEL_PAGE

    # 锁定状态下再打开历史窗口也要带锁定
    w.open_history()
    assert w._history_win._locked is True

    w.set_locked(False)
    assert hw.restore_btn.isEnabled() is True
    assert all(not item.dot.isHidden() for item in w._active_items.values())


def test_escape_cancels_edit_instead_of_saving_or_deleting(app, tmp_path):
    """Esc 放弃未提交改动;清空后按 Esc 不删旧任务;新建空任务按 Esc 不留空白行。"""
    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("原始内容")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    item = w._active_items[task.id]
    # 1. 修改文字后 Esc -> 保留原文
    item.start_edit()
    app.processEvents()
    item.edit.setPlainText("改动但没提交")
    QTest.keyClick(item.edit, Qt.Key_Escape)
    app.processEvents()
    assert store.get(task.id).text == "原始内容"
    assert item.stack.currentIndex() == item._LABEL_PAGE

    # 2. 清空文字后 Esc -> 不删除原任务
    item.start_edit()
    app.processEvents()
    item.edit.setPlainText("")
    QTest.keyClick(item.edit, Qt.Key_Escape)
    app.processEvents()
    assert task.id in w._active_items
    assert store.get(task.id).deleted is False
    assert store.get(task.id).text == "原始内容"
    assert store.history_tasks() == []

    # 3. Esc 之后再次编辑,Enter 仍能正常保存(守卫标志未卡住)
    item.start_edit()
    app.processEvents()
    item.edit.setPlainText("真正保存")
    QTest.keyClick(item.edit, Qt.Key_Return)
    app.processEvents()
    assert store.get(task.id).text == "真正保存"

    # 4. 新建任务输入一半按 Esc -> 取消新建,不留历史也不留空白行
    w.add_task()
    app.processEvents()
    new_item = [it for tid, it in w._active_items.items() if tid != task.id][0]
    new_id = new_item.task.id
    new_item.edit.setPlainText("打了一半不想写了")
    QTest.keyClick(new_item.edit, Qt.Key_Escape)
    app.processEvents()
    assert store.get(new_id) is None
    assert new_id not in w._active_items
    assert store.history_tasks() == []
    assert [t.id for t in store.active_tasks()] == [task.id]


def _grip_drag(app, item, drop_global):
    """从左侧专用拖拽手柄按下并拖到目标位置后松开。"""
    handle = item.grip
    press_local = handle.rect().center()
    press_global = handle.mapToGlobal(press_local)
    press = QMouseEvent(
        QEvent.MouseButtonPress,
        QPointF(press_local),
        QPointF(press_global),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    )
    QApplication.sendEvent(handle, press)
    assert item._dragging is False
    move = QMouseEvent(
        QEvent.MouseMove,
        QPointF(handle.mapFromGlobal(drop_global)),
        QPointF(drop_global),
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
    )
    QApplication.sendEvent(handle, move)
    app.processEvents()
    assert item._dragging is True
    release = QMouseEvent(
        QEvent.MouseButtonRelease,
        QPointF(handle.mapFromGlobal(drop_global)),
        QPointF(drop_global),
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
    )
    QApplication.sendEvent(handle, release)
    app.processEvents()
    assert item._dragging is False


def test_drag_only_child_small_jiggle_stays_in_group(app, tmp_path):
    """唯一子项在原行内挪动或拖到列表外空白都不会被拉出分组、变成顶层任务。"""
    store = TaskStore(tmp_path / "tasks.json")
    group = store.add("分组")
    child = store.add("独生子项", parent_id=group.id)
    other = store.add("顶层B")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    it = w._active_items[child.id]
    press_local = QPoint(it.grip.width() // 2, 2)
    press_global = it.grip.mapToGlobal(press_local)
    drop_near_self = it.mapToGlobal(QPoint(6, it.height() - 4))
    # 保证起点与终点距离超过系统拖拽阈值,确实进入拖拽但落点仍在本行槽位内
    assert (drop_near_self - press_global).manhattanLength() > QApplication.startDragDistance()
    _grip_drag(app, it, drop_near_self)
    assert store.get(child.id).parent_id == group.id
    assert w._active_items[child.id].level == 1

    # 拖到列表最下方的空白区:仍保持子项身份留在原组,不会被提成顶层
    bottom_blank = w.list_widget.mapToGlobal(QPoint(30, w.list_widget.height() + 60))
    _grip_drag(app, w._active_items[child.id], bottom_blank)
    assert store.get(child.id).parent_id == group.id
    assert w._active_items[child.id].level == 1


def test_drag_child_can_be_appended_at_end_of_group(app, tmp_path):
    """拖到某组最后一个子项之后、下一顶层行之前:归入这一组末尾。"""
    store = TaskStore(tmp_path / "tasks.json")
    group = store.add("分组")
    first_child = store.add("已有子项", parent_id=group.id)
    other = store.add("下一组")
    incoming = store.add("新加入的")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    it_child = w._active_items[first_child.id]
    drop_after_child = it_child.mapToGlobal(
        QPoint(6, it_child.height() - 2),
    )
    _grip_drag(app, w._active_items[incoming.id], drop_after_child)

    assert store.get(incoming.id).parent_id == group.id
    assert [t.id for t in store.ordered_active()] == [
        group.id, first_child.id, incoming.id, other.id,
    ]


def test_privacy_mode_closes_open_editors_so_no_plaintext_remains(app, tmp_path):
    """开启眼睛隐藏时收起正在编辑的行;空的新编辑行顺带清理不报错。"""
    from sticky_tasks.task_item import TEXT_MASK

    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("机密内容")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    item = w._active_items[task.id]
    item.start_edit()
    app.processEvents()
    item.edit.setPlainText("机密内容改")
    w.set_text_hidden(True)
    app.processEvents()

    assert item.stack.currentIndex() == item._LABEL_PAGE
    assert item.label.text() == TEXT_MASK
    assert store.get(task.id).text == "机密内容改"
    assert not item.edit.isVisibleTo(w)

    # 隐私态下再开一个空任务编辑框,然后开关隐私也不抛字典遍历异常
    w.set_text_hidden(False)
    w.add_task()
    app.processEvents()
    w.set_text_hidden(True)
    app.processEvents()
    assert [t.text for t in store.active_tasks()] == ["机密内容改"]


def test_window_starts_with_bad_typed_records_in_json(app, tmp_path):
    """tasks.json 混入 text:null 等坏记录时仍能正常开窗显示好记录。"""
    import json

    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "ok1", "text": "能显示"},
        {"id": "bad1", "text": None},
        {"id": "bad2", "text": 42},
        {"id": "ok2", "text": "第二条"},
    ], ensure_ascii=False), encoding="utf-8")
    store = TaskStore(path)
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()
    assert len(w._active_items) == 2
    assert {t.text for t in store.active_tasks()} == {"能显示", "第二条"}


def test_task_and_settings_save_failure_do_not_crash_ui(app, tmp_path, monkeypatch):
    """写任务失败走提示且不抛穿 UI;写设置失败静默保留 dirty 下次重试。"""
    import sticky_tasks.task_store as ts
    from sticky_tasks import main_window as mw

    store = TaskStore(tmp_path / "tasks.json")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    warnings = []
    monkeypatch.setattr(mw.dialogs, "warning",
                        lambda parent, title, text: warnings.append(text))

    real_write = ts.atomic_write_text

    def broken_write(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ts, "atomic_write_text", broken_write)
    w.add_task()  # 不抛异常
    assert len(warnings) == 1 and "disk full" in warnings[0]
    w.add_task()  # 连续失败不重复轰炸弹窗
    assert len(warnings) == 1

    monkeypatch.setattr(ts, "atomic_write_text", real_write)
    store.save()  # 成功后复位
    monkeypatch.setattr(ts, "atomic_write_text", broken_write)
    store.save()
    assert len(warnings) == 2

    # 设置保存写不进去(父路径被文件占用)也不抛异常
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    w._settings_path = blocker / "settings.json"
    w._settings_dirty = True
    w._flush_settings_save()
    assert w._settings_dirty is True


def test_install_shell_shows_immediately_when_tray_missing_on_force_show(monkeypatch):
    """force_show 启动时托盘暂不可用也要立刻亮窗口;--tray 静默启动则继续后台等托盘。"""
    import main as main_mod

    availability = {"ok": False}
    retries = []
    fake_timers = type(
        "FakeTimer", (), {"singleShot": staticmethod(lambda ms, cb: retries.append(cb))},
    )

    class FakeTray:
        def __init__(self, window, icon):
            self.window = window
            self.notices = []

        def notify(self, title, message):
            self.notices.append((title, message))

    monkeypatch.setattr(
        main_mod.QSystemTrayIcon, "isSystemTrayAvailable",
        staticmethod(lambda: availability["ok"]),
    )
    monkeypatch.setattr(main_mod, "TrayManager", FakeTray)
    monkeypatch.setattr(main_mod, "QTimer", fake_timers)

    class FakeWin:
        def __init__(self):
            self.tray = None
            self.shown = False
            self.attached = 0

        def isVisible(self):
            return self.shown

        def show(self):
            self.shown = True

        def attach_tray(self, tray):
            self.tray = tray
            self.attached += 1

    # 正常双击启动:立即显示窗口(尚未摘任务栏按钮),托盘就绪后重试补装托盘
    win = FakeWin()
    main_mod._install_shell(win, force_show=True, first_run=False)
    assert win.shown is True
    assert win.attached == 0
    assert len(retries) == 1

    availability["ok"] = True
    retries.pop(0)()
    assert win.attached == 1
    assert win.tray is not None
    assert win.shown is True

    # --tray 静默启动:托盘不可用时先藏着等,托盘出现后装上并保持不弹窗
    availability["ok"] = False
    silent = FakeWin()
    main_mod._install_shell(silent, force_show=False, first_run=True)
    assert silent.shown is False
    assert silent.attached == 0
    cb = retries.pop(0)

    availability["ok"] = True
    cb()
    assert silent.attached == 1
    assert silent.shown is False
    assert len(silent.tray.notices) == 1  # 首次运行气泡只弹一次


# ---- 界面视觉与对比度回归 ----

def _contrast_ratio(c1, c2) -> float:
    def rel_lum(c):
        vals = []
        for v in (c.red(), c.green(), c.blue()):
            s = v / 255.0
            vals.append(s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4)
        return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

    l1, l2 = sorted((rel_lum(c1), rel_lum(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_light_and_dark_themes_keep_muted_text_readable(app, tmp_path):
    """浅色/深色主题下标题、底部标签对比度达标,底栏悬停不再写死近白色。"""
    for bg, fg in (("#f2f2f4", "#2c2c32"), ("#1e2a22", "#e4f0e8")):
        path = tmp_path / f"settings_{bg[1:]}.json"
        AppSettings(bg_color=bg, text_color=fg).save(path)
        store = TaskStore(tmp_path / f"tasks_{bg[1:]}.json")
        store.add("示例任务")
        w = MainWindow(store, settings_path=path)
        w.show()
        app.processEvents()

        t = w.theme
        assert _contrast_ratio(t.fixed_title_color, t.bg_color) >= 3.5
        assert _contrast_ratio(t.fixed_footer_color, t.bg_color) >= 4.5
        # 启动第一帧顶栏图标就要跟随主题色,不能等用户改一次设置才刷新
        assert w.header.lock_btn._color == t.icon_color
        assert w.header.pin_btn._accent == t.accent_color
        qss = build_qss(t)
        assert "#d0d0d8" not in qss  # 旧的浅色主题悬停隐形坑
        assert f"QPushButton#footerBtn:hover {{ color: {t.text_color.name()}; }}" in qss
        w._quitting = True


def test_edit_mode_keeps_text_horizontal_position(app, tmp_path):
    """进入编辑时编辑框文字 x 与 label 文字 x 对齐(偏差 <= 1px),多行不冒滚动条。"""
    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("核对报告中的预算明细")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(320, 460)
    w.show()
    app.processEvents()

    item = w._active_items[task.id]
    label_x = item.label.mapTo(item, QPoint(0, 0)).x()
    item.start_edit()
    app.processEvents()
    edit_text_x = item.edit.viewport().mapTo(item, QPoint(0, 0)).x() + int(
        item.edit.document().documentMargin(),
    )
    assert abs(edit_text_x - label_x) <= 1

    item.edit.setPlainText("第一行内容\n第二行内容\n第三行内容")
    app.processEvents()
    assert item.edit.verticalScrollBar().maximum() == 0
    w.resize(240, 460)
    app.processEvents()
    assert item.edit.verticalScrollBar().maximum() == 0


def test_history_checkbox_real_mouse_click_toggles_and_delegate_agrees(app, tmp_path):
    """自绘勾选框:model 勾选状态、delegate 绘制状态、真实鼠标点击三者一致。"""
    store = TaskStore(tmp_path / "tasks.json")
    a = store.add("已完成的历史条目甲")
    store.complete(a.id)
    b = store.add("已删除的历史条目乙")
    store.delete(b.id)

    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    w.open_history()
    hw = w._history_win
    hw.show()
    app.processEvents()

    delegate = hw.tree.itemDelegate()
    for i in range(hw.tree.topLevelItemCount()):
        idx = hw.tree.model().index(i, 0)
        item = hw.tree.topLevelItem(i)
        item.setCheckState(0, Qt.Unchecked)
        assert delegate.is_checked(idx) is False
        item.setCheckState(0, Qt.Checked)
        assert delegate.is_checked(idx) is True
        item.setCheckState(0, Qt.Unchecked)
        app.processEvents()

    top = hw.tree.topLevelItem(0)
    rect = hw.tree.visualItemRect(top)
    check_pos = delegate._check_rect(rect).center().toPoint()
    QTest.mouseClick(hw.tree.viewport(), Qt.LeftButton, pos=check_pos)
    app.processEvents()
    assert top.checkState(0) == Qt.Checked
    assert len(hw._checked_ids()) == 1
    assert hw.restore_btn.isEnabled() is True
    assert hw.delete_btn.isEnabled() is True

    # 再点一次勾选框取消勾选
    rect = hw.tree.visualItemRect(top)
    check_pos = delegate._check_rect(rect).center().toPoint()
    QTest.mouseClick(hw.tree.viewport(), Qt.LeftButton, pos=check_pos)
    app.processEvents()
    assert top.checkState(0) == Qt.Unchecked
    assert hw.restore_btn.isEnabled() is False

    # 点击任务文字区域只选中行,不误改勾选
    text_pos = QPoint(rect.left() + 110, rect.center().y())
    QTest.mouseClick(hw.tree.viewport(), Qt.LeftButton, pos=text_pos)
    app.processEvents()
    assert top.checkState(0) == Qt.Unchecked


def test_separator_sits_at_last_visible_row_of_group(app, tmp_path):
    """展开分组时分割线落在末位子项下,折叠后收回父项下,位置随折叠同步切换。"""
    store = TaskStore(tmp_path / "tasks.json")
    t1 = store.add("上一组顶层任务")
    parent = store.add("分组父项")
    c1 = store.add("子项一", parent_id=parent.id)
    c2 = store.add("子项二", parent_id=parent.id)
    t2 = store.add("下一组顶层任务")

    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    items = w._active_items
    # 展开时:父项和子项一下面不画线,子项二下面画线
    assert items[t1.id]._show_separator is True
    assert items[parent.id]._show_separator is False
    assert items[c1.id]._show_separator is False
    assert items[c2.id]._show_separator is True
    assert items[t2.id]._show_separator is True

    # 末位子项的分割线左端与顶层文字列对齐,且高亮框上沿贴住行顶(不留缝隙)
    child_left = items[c2.id]._separator_left()
    parent_text_left = items[t2.id].stack.geometry().left()
    assert abs(child_left - parent_text_left) <= 1
    assert items[t2.id]._highlight_rect().top() == 0
    assert items[t2.id].y() - (items[c2.id].y() + items[c2.id].height()) == 0

    # 折叠父项后:分割线回到父项底部
    w.on_toggle_collapse(parent.id)
    app.processEvents()
    assert items[parent.id]._show_separator is True
    assert items[c2.id]._show_separator is False

    # 再展开恢复
    w.on_toggle_collapse(parent.id)
    app.processEvents()
    assert items[parent.id]._show_separator is False
    assert items[c2.id]._show_separator is True


def _label_drag(item, start_xy, end_xy):
    """通过真实控件事件链在文字 label 上按下-拖动-松开(不移动系统鼠标)。"""
    lbl = item.label
    p0, p1 = QPoint(*start_xy), QPoint(*end_xy)
    g0, g1 = lbl.mapToGlobal(p0), lbl.mapToGlobal(p1)
    QApplication.sendEvent(lbl, QMouseEvent(
        QEvent.MouseButtonPress, QPointF(p0), QPointF(g0),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    ))
    QApplication.sendEvent(lbl, QMouseEvent(
        QEvent.MouseMove, QPointF(p1), QPointF(g1),
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
    ))
    QApplication.sendEvent(lbl, QMouseEvent(
        QEvent.MouseButtonRelease, QPointF(p1), QPointF(g1),
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
    ))
    QApplication.processEvents()


def test_label_drag_selects_text_without_edit_sort_or_window_move(app, tmp_path):
    """I 型光标下拖动文字直接选中文字,不进入编辑、不排序、不动窗口。"""
    from sticky_tasks.task_item import ZWSP

    store = TaskStore(tmp_path / "tasks.json")
    t1 = store.add("发顺丰把快递寄出去")
    t2 = store.add("第二条任务")
    store.add("第三条任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 460)
    w.show()
    app.processEvents()

    item = w._active_items[t1.id]
    win_pos = QPoint(w.pos())
    order_before = [t.id for t in store.ordered_active()]
    assert item.label.cursor().shape() == Qt.IBeamCursor
    assert item.cursor().shape() == Qt.ArrowCursor
    assert item.grip.cursor().shape() == Qt.OpenHandCursor

    y_mid = item.label.height() // 2
    _label_drag(item, (2, y_mid), (min(item.label.width() - 4, 110), y_mid))

    assert item.label.hasSelectedText() is True
    cleaned = item.label.selectedText().replace(ZWSP, "")
    assert cleaned and cleaned in t1.text
    assert item._editing is False
    assert item._dragging is False
    assert w._dragged_task_id is None
    assert w._drag_pos is None
    assert w.pos() == win_pos
    assert [t.id for t in store.ordered_active()] == order_before
    assert QApplication.overrideCursor() is None
    assert item.label.cursor().shape() == Qt.IBeamCursor
    assert t2.id in w._active_items


def test_label_selection_exclusive_and_clean_copy_and_privacy(app, tmp_path):
    """多行不会同时残留选中;Ctrl+C/右键复制去掉零宽空格;隐私模式只复制掩码。"""
    from sticky_tasks.task_item import TEXT_MASK, ZWSP

    store = TaskStore(tmp_path / "tasks.json")
    t1 = store.add("第一条要复制的任务内容")
    t2 = store.add("第二条要复制的任务内容")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(380, 460)
    w.show()
    app.processEvents()

    i1, i2 = w._active_items[t1.id], w._active_items[t2.id]
    _label_drag(i1, (2, i1.label.height() // 2), (80, i1.label.height() // 2))
    assert i1.label.hasSelectedText() is True

    _label_drag(i2, (2, i2.label.height() // 2), (90, i2.label.height() // 2))
    assert i2.label.hasSelectedText() is True
    assert i1.label.hasSelectedText() is False, "切到另一行选中时上一行选中应被清掉"

    expected_sel = i2.label.selectedText().replace(ZWSP, "")
    QApplication.sendEvent(i2.label, QKeyEvent(
        QEvent.KeyPress, Qt.Key_C, Qt.ControlModifier, "c",
    ))
    clip = QApplication.clipboard().text()
    assert clip == expected_sel
    assert ZWSP not in clip

    # 没有选中文字时复制整行原文(不含零宽空格)
    i2.label.setSelection(0, 0)
    assert i2.copy_text() is True
    assert QApplication.clipboard().text() == t2.text

    # 隐私模式下绝不把明文复制到剪贴板
    w.set_text_hidden(True)
    app.processEvents()
    assert i2.copy_text() is True
    assert QApplication.clipboard().text() == TEXT_MASK


def test_double_click_enters_edit_but_locked_only_selects(app, tmp_path):
    """双击文字进入编辑;锁定态文字可选中复制但不能编辑、不能拖任务。"""
    store = TaskStore(tmp_path / "tasks.json")
    t1 = store.add("双击编辑测试任务")
    store.add("另一条任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 460)
    w.show()
    app.processEvents()

    item = w._active_items[t1.id]
    lbl = item.label
    p = lbl.rect().center()
    g = lbl.mapToGlobal(p)
    QApplication.sendEvent(lbl, QMouseEvent(
        QEvent.MouseButtonDblClick, QPointF(p), QPointF(g),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    ))
    app.processEvents()
    assert item._editing is True
    item._exit_edit()
    app.processEvents()

    w.set_locked(True)
    app.processEvents()
    assert item.label.cursor().shape() == Qt.IBeamCursor
    assert item.cursor().shape() == Qt.ArrowCursor
    assert item.grip.isVisible() is False

    _label_drag(item, (2, item.label.height() // 2), (70, item.label.height() // 2))
    assert item.label.hasSelectedText() is True
    assert item._editing is False

    p = item.label.rect().center()
    g = item.label.mapToGlobal(p)
    QApplication.sendEvent(item.label, QMouseEvent(
        QEvent.MouseButtonDblClick, QPointF(p), QPointF(g),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    ))
    assert item._editing is False

    # 锁定态行背景也不触发任务拖拽
    bg = QPoint(6, item.height() // 2)
    gb = item.mapToGlobal(bg)
    QApplication.sendEvent(item, QMouseEvent(
        QEvent.MouseButtonPress, QPointF(bg), QPointF(gb),
        Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
    ))
    QApplication.sendEvent(item, QMouseEvent(
        QEvent.MouseMove, QPointF(bg.x(), bg.y() + 30), QPointF(gb.x(), gb.y() + 30),
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
    ))
    assert item._dragging is False
    QApplication.sendEvent(item, QMouseEvent(
        QEvent.MouseButtonRelease, QPointF(bg.x(), bg.y() + 30), QPointF(gb.x(), gb.y() + 30),
        Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
    ))

    w.set_locked(False)
    app.processEvents()
    assert item.cursor().shape() == Qt.ArrowCursor
    assert item.grip.isVisible() is True
    assert item.grip.cursor().shape() == Qt.OpenHandCursor


def test_only_handle_drags_tasks_and_row_background_stays_neutral(app, tmp_path):
    """张开手掌只在左侧手柄出现;行其它留白处为普通箭头,按下拖动不排序也不动窗口。"""
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    t1 = store.add("甲任务")
    t2 = store.add("乙任务")
    t3 = store.add("丙任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.move(200, 150)
    w.resize(340, 460)
    w.show()
    app.processEvents()

    item = w._active_items[t1.id]
    h = item.height()
    g_right = item.grip.geometry().right()
    d_left = item.dot.geometry().left()
    between_grip_dot = (g_right + d_left) // 2
    candidates = [
        QPoint(3, h // 2),                                   # 手柄左侧边距
        QPoint(between_grip_dot, h // 2),                    # 手柄与圆点之间间隙
        QPoint(item.width() // 2, 2),                        # 行上留白
        QPoint(item.width() // 2, h - 2),                    # 两任务之间的下留白
        QPoint(item.dot.geometry().right() + 3, h // 2),     # 圆点与文字之间间隙
    ]
    for pt in candidates:
        assert item.rect().contains(pt)
        assert item.childAt(pt) is None, f"{pt} 应落在 TaskItem 背景而非子控件上"
        assert item.cursor().shape() == Qt.ArrowCursor, f"{pt} 处行背景不得显示张开手掌"

    order_before = [t.id for t in store.active_tasks()]
    win_pos = QPoint(w.pos())
    for pt in candidates:
        g0 = item.mapToGlobal(pt)
        g1 = QPoint(g0.x(), g0.y() + 28)
        QApplication.sendEvent(item, QMouseEvent(
            QEvent.MouseButtonPress, QPointF(pt), QPointF(g0),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        ))
        QApplication.sendEvent(item, QMouseEvent(
            QEvent.MouseMove, QPointF(item.mapFromGlobal(g1)), QPointF(g1),
            Qt.NoButton, Qt.LeftButton, Qt.NoModifier,
        ))
        app.processEvents()
        assert item._dragging is False, f"非手柄位置 {pt} 不得触发任务拖拽"
        assert QApplication.overrideCursor() is None
        assert w._drag_pos is None and w.pos() == win_pos, f"在 {pt} 拖动不得移动窗口"
        QApplication.sendEvent(item, QMouseEvent(
            QEvent.MouseButtonRelease, QPointF(item.mapFromGlobal(g1)), QPointF(g1),
            Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
        ))
        app.processEvents()
        assert item._press_global_pos is None
        assert [t.id for t in store.active_tasks()] == order_before
        assert w.pos() == win_pos

    # 正对照:同样距离拖左侧手柄确实改变顺序并落盘,且全程不移动窗口
    third_row = w._active_items[t3.id]
    drop_below = third_row.mapToGlobal(QPoint(20, third_row.height() + 8))
    _grip_drag(app, item, drop_below)
    new_order = [t.id for t in store.active_tasks()]
    assert new_order == [t2.id, t3.id, t1.id]
    assert [t.id for t in TaskStore(path).active_tasks()] == new_order
    assert [it.task.id for it in w._ordered_task_items()] == new_order
    assert w.pos() == win_pos


def test_window_drag_resize_state_never_sticks(app, tmp_path):
    """窗口移动/边缘缩放:正常路径与抓取丢失、窗口失活路径都能复位光标和状态。"""
    store = TaskStore(tmp_path / "tasks.json")
    store.add("一条任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.move(100, 100)
    w.resize(320, 440)
    w.show()
    app.processEvents()

    try:
        # 边缘缩放按下:事件过滤器处理,随后抓取丢失(UngrabMouse)也必须清理
        x, y = w.width() // 2, w.height() - 1
        press = QMouseEvent(
            QEvent.MouseButtonPress, QPointF(x, y), QPointF(w.mapToGlobal(QPoint(x, y))),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        )
        assert w.eventFilter(w.footer_btn, press) is True
        assert w._resize_dir == "bottom"
        assert QApplication.overrideCursor() is not None
        w.event(QEvent(QEvent.UngrabMouse))
        assert w._resize_dir is None and w._drag_pos is None
        assert QApplication.overrideCursor() is None

        # 窗口拖动(非边缘空白按下):窗口失活(WindowDeactivate)时复位并释放鼠标抓取
        w.mousePressEvent(QMouseEvent(
            QEvent.MouseButtonPress, QPointF(160, 200), QPointF(260, 300),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        ))
        assert w._drag_pos is not None
        w.event(QEvent(QEvent.WindowDeactivate))
        assert w._drag_pos is None
        assert QWidget.mouseGrabber() is not w
        assert QApplication.overrideCursor() is None
    finally:
        w._reset_window_interaction()



# ---- 回归:本轮排查修复的 7 个 bug ----

def test_cancel_download_late_abort_timer_is_noop(app, tmp_path, monkeypatch):
    """取消下载后进度框已被销毁,迟到的 2.5s 兜底定时器不能再碰它抛 RuntimeError。"""
    import time
    import shiboken6
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QPushButton
    from sticky_tasks import settings_dialog as sd
    from sticky_tasks import updater

    timers = []
    fake_timer_cls = type(
        "FakeTimerCls", (), {"singleShot": staticmethod(lambda ms, cb: timers.append((ms, cb)))},
    )
    monkeypatch.setattr(sd, "QTimer", fake_timer_cls)
    monkeypatch.setattr(updater, "make_update_dir", lambda: tmp_path / "dl")

    def fake_download(url, dest, progress_cb=None, cancel_check=None):
        deadline = time.time() + 5
        while time.time() < deadline:
            if cancel_check and cancel_check():
                raise updater.UpdateCancelled("cancelled")
            time.sleep(0.01)
        raise updater.UpdateError("timeout")

    monkeypatch.setattr(updater, "download_asset", fake_download)

    win = sd.SettingsWindow(AppSettings())
    win.show()
    app.processEvents()
    try:
        win._run_update({"version": "9.9.9", "asset_url": "https://example.invalid/a.exe"})
        state = win._download_state
        assert state is not None
        buttons = state["dlg"].findChildren(QPushButton)
        assert len(buttons) == 1
        buttons[0].click()  # 真实点击进度框「取消」按钮,走 canceled -> _on_cancel

        deadline = time.time() + 3
        while time.time() < deadline and win._download_state is not None:
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            app.processEvents()
            time.sleep(0.01)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()

        assert win._download_state is None, "取消后下载应及时正常收尾"
        assert not shiboken6.isValid(state["dlg"]), "进度框此时应已被销毁"

        # 手动触发当时排程的 2.5s 兜底回调:旧代码这里必抛 RuntimeError
        for ms, cb in timers:
            if ms == 2500:
                cb()
        assert win._download_state is None
    finally:
        win.wait_for_background_tasks()
        win.close()


def test_privacy_mode_blocks_editing_existing_task_via_all_entries(app, tmp_path, monkeypatch):
    """隐私模式下双击掩码/直接 start_edit/右键菜单都不能打开已有任务的明文编辑框;新建空任务仍可输入。"""
    from PySide6.QtGui import QContextMenuEvent
    from sticky_tasks import task_item as ti
    from sticky_tasks.task_item import TEXT_MASK

    menus = []

    class FakeMenu:
        def __init__(self, parent=None):
            self.handles = []

        def addAction(self, text, slot=None):
            handle = object()
            self.handles.append((text, handle))
            return handle

        def addSeparator(self):
            pass

        def exec(self, *args):
            menus.append([text for text, _ in self.handles])
            # 模拟用户点了菜单第一项(若有「编辑」它就是第一项)
            return self.handles[0][1] if self.handles else None

    store = TaskStore(tmp_path / "tasks.json")
    secret = store.add("绝密：给老板准备惊喜派对")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    w.set_text_hidden(True)
    app.processEvents()

    try:
        item = w._active_items[secret.id]
        assert item.label.text() == TEXT_MASK

        # 1) 双击掩码
        p = item.label.rect().center()
        g = item.label.mapToGlobal(p)
        QApplication.sendEvent(item.label, QMouseEvent(
            QEvent.MouseButtonDblClick, QPointF(p), QPointF(g),
            Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
        ))
        app.processEvents()
        assert item._editing is False and item.stack.currentIndex() == item._LABEL_PAGE

        # 2) 直接调 start_edit
        item.start_edit()
        assert item._editing is False

        # 3) 右键菜单:不提供「编辑」项(即使有第一项触发也不会进编辑)
        monkeypatch.setattr(ti, "QMenu", FakeMenu)
        ev = QContextMenuEvent(
            QContextMenuEvent.Reason.Mouse, QPoint(5, 5), item.mapToGlobal(QPoint(20, 20)),
        )
        item.contextMenuEvent(ev)
        from sticky_tasks.i18n import t
        assert menus and t("task.edit") not in menus[-1]
        assert item._editing is False

        # 4) 既有测试约定:隐私模式下新建空任务仍允许输入文本,提交后变掩码
        w.add_task()
        app.processEvents()
        new_items = [it for tid, it in w._active_items.items() if tid != secret.id]
        assert len(new_items) == 1
        assert new_items[0]._editing is True
        new_items[0].edit.setPlainText("新机密")
        new_items[0]._on_editing_finished()
        assert new_items[0].label.text() == TEXT_MASK
        assert new_items[0].task.text == "新机密"

        # 5) 关掉隐私模式后原任务恢复可编辑
        w.set_text_hidden(False)
        item.start_edit()
        assert item._editing is True
        assert item.edit.toPlainText() == "绝密：给老板准备惊喜派对"
    finally:
        w.close()


def test_history_permanent_delete_only_deletes_checked_rows(app, tmp_path, monkeypatch):
    """历史窗口只勾选父项删除时,确认条数与实际删除一致,不连带抹掉未勾选的子项行。"""
    from PySide6.QtWidgets import QMessageBox
    from sticky_tasks import history_window as hw_mod
    from sticky_tasks.i18n import t

    store = TaskStore(tmp_path / "tasks.json")
    parent = store.add("父项")
    child = store.add("早先单独删除的子项", parent_id=parent.id)
    store.delete(child.id)
    store.delete(parent.id)

    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.open_history()
    hw = w._history_win
    app.processEvents()

    asked = []

    def fake_question(parent, title, text, default=QMessageBox.No):
        asked.append(text)
        return QMessageBox.Yes

    monkeypatch.setattr(hw_mod.dialogs, "question", fake_question)
    try:
        assert hw.tree.topLevelItemCount() == 2
        for index in range(hw.tree.topLevelItemCount()):
            it = hw.tree.topLevelItem(index)
            if it.data(0, Qt.UserRole) == parent.id:
                it.setCheckState(0, Qt.Checked)

        assert hw.delete_btn.text() == t("history.delete_n", n=1)
        hw.delete_selected(confirm=True)
        app.processEvents()

        assert asked == [t("history.delete_confirm", n=1)]
        assert store.get(parent.id) is None, "勾选并确认删除的父项应被永久删除"
        assert store.get(child.id) is not None, "未勾选子项不能被连带永久删除"
        assert store.get(child.id).deleted is True
    finally:
        hw.close()
        w._can_hide_to_tray = False
        w.close()


def test_window_starts_with_bad_timestamp_types_in_json(app, tmp_path):
    """时间戳字段为数字等坏类型时跳过坏记录,主窗口照常启动、好记录不丢。"""
    import json

    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "ok1", "text": "活跃任务"},
        {"id": "ok2", "text": "正常完成", "completed": True,
         "completed_at": "2026-01-01T10:00:00"},
        {"id": "bad1", "text": "坏完成时间", "completed": True, "completed_at": 123456},
        {"id": "bad2", "text": "坏删除时间", "deleted": True, "deleted_at": 999},
        {"id": "bad3", "text": "字符串false", "completed": "false"},
    ], ensure_ascii=False), encoding="utf-8")

    store = TaskStore(path)
    assert store.load_warning is None
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()
    try:
        assert set(w._active_items) == {"ok1"}
        assert [t.id for t in store.completed_tasks()] == ["ok2"]
        assert w.store.history_tasks() == [store.get("ok2")]
    finally:
        w.close()


def test_tray_toggle_and_wake_restore_minimized_window(app, tmp_path):
    """最小化后第一次点托盘图标应是恢复显示而不是隐藏;wake() 也要解除最小化。"""
    from sticky_tasks.tray import TrayManager

    store = TaskStore(tmp_path / "tasks.json")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()
    tray = TrayManager.__new__(TrayManager)
    tray.window = w

    try:
        w.showMinimized()
        app.processEvents()
        assert w.isVisible() and w.isMinimized()

        tray.toggle()
        app.processEvents()
        assert w.isVisible() and not w.isMinimized()

        w.showMinimized()
        app.processEvents()
        assert w.isMinimized()
        w.wake()
        app.processEvents()
        assert w.isVisible() and not w.isMinimized()

        # 正常显示状态下点托盘仍是隐藏/显示切换
        tray.toggle()
        assert not w.isVisible()
        tray.toggle()
        assert w.isVisible()
    finally:
        w._can_hide_to_tray = False
        w.close()


# ---- 回归:子任务拖拽限定在分组内、可回到空主任务、右键移出分组 ----

def test_child_can_change_group_and_return_to_emptied_parent(app, tmp_path):
    """子任务拖到别的主任务行上才换组;即使原主任务已无子项,拖回其行上也能归组。"""
    store = TaskStore(tmp_path / "tasks.json")
    p1 = store.add("P1")
    c1 = store.add("C1", parent_id=p1.id)
    p2 = store.add("P2空主任务")
    p3 = store.add("P3")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 600)
    w.show()
    app.processEvents()

    def drop_on_row(task_id, text, frac=0.5):
        target = next(
            it for it in w._ordered_task_items() if it.task.text == text
        )
        py = target.geometry().y() + int(target.geometry().height() * frac)
        _grip_drag(
            app, w._active_items[task_id],
            w.list_widget.mapToGlobal(QPoint(30, py)),
        )

    # 拖到 P2 标题行 -> 明确换组到 P2(原 P1 变成没有子项的普通顶层任务)
    drop_on_row(c1.id, "P2空主任务", 0.5)
    assert store.get(c1.id).parent_id == p2.id
    assert store.get(c1.id).level == 1
    assert [t.id for t in store.ordered_active()] == [p1.id, p2.id, c1.id, p3.id]
    assert w._active_items[p2.id]._has_children is True
    assert w._active_items[p1.id]._has_children is False

    # 再拖回已经没有子项的 P1 行上 -> 回得去
    drop_on_row(c1.id, "P1", 0.5)
    assert store.get(c1.id).parent_id == p1.id
    assert [t.id for t in store.ordered_active()] == [p1.id, c1.id, p2.id, p3.id]
    assert w._active_items[p1.id]._has_children is True


def test_child_drag_onto_collapsed_parent_joins_and_expands_it(app, tmp_path):
    """子任务拖到折叠主任务行上可归入该组,父项自动展开让拖入的子项立即可见。"""
    store = TaskStore(tmp_path / "tasks.json")
    p1 = store.add("P1")
    c1 = store.add("C1", parent_id=p1.id)
    p2 = store.add("P2")
    store.add("C2", parent_id=p2.id)
    store.toggle_collapse(p2.id)
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 600)
    w.show()
    app.processEvents()

    it_p2 = w._active_items[p2.id]
    py = it_p2.geometry().center().y()
    _grip_drag(
        app, w._active_items[c1.id],
        w.list_widget.mapToGlobal(QPoint(30, py)),
    )

    assert store.get(c1.id).parent_id == p2.id
    assert store.get(p2.id).collapsed is False
    assert w._active_items[c1.id].isVisibleTo(w.list_widget)


def test_top_level_drag_onto_empty_parent_bottom_half_joins_it(app, tmp_path):
    """顶层任务拖到空主任务下半部可归入该组,上半部仍是排在其前面。"""
    store = TaskStore(tmp_path / "tasks.json")
    a = store.add("A")
    b = store.add("空主任务B")
    c = store.add("C")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 600)
    w.show()
    app.processEvents()

    it_b = w._active_items[b.id]
    # 上半部:仍是顶层并排(放在 B 前面)
    py_top = it_b.geometry().y() + int(it_b.geometry().height() * 0.25)
    _grip_drag(
        app, w._active_items[a.id],
        w.list_widget.mapToGlobal(QPoint(30, py_top)),
    )
    assert store.get(a.id).parent_id is None

    # 下半部:归入 B
    it_b = w._active_items[b.id]
    py_bottom = it_b.geometry().y() + int(it_b.geometry().height() * 0.75)
    _grip_drag(
        app, w._active_items[a.id],
        w.list_widget.mapToGlobal(QPoint(30, py_bottom)),
    )
    assert store.get(a.id).parent_id == b.id
    assert [t.id for t in store.ordered_active()] == [b.id, a.id, c.id]


def test_unparent_context_menu_promotes_child_only(app, tmp_path, monkeypatch):
    """子项右键有「移出分组」并提为顶层;顶层菜单没有该项;锁定态不弹菜单不执行。"""
    from PySide6.QtGui import QContextMenuEvent
    from sticky_tasks import task_item as ti_mod
    from sticky_tasks.i18n import t

    menus = []

    class FakeMenu:
        def __init__(self, parent=None):
            self.acts = []

        def addAction(self, text, slot=None):
            handle = object()
            self.acts.append((text, handle))
            return handle

        def addSeparator(self):
            pass

        def exec(self, *args):
            menus.append(list(self.acts))
            for text, handle in self.acts:
                if text == t("task.unparent"):
                    return handle
            return None

    monkeypatch.setattr(ti_mod, "QMenu", FakeMenu)
    store = TaskStore(tmp_path / "tasks.json")
    parent = store.add("分组")
    c1 = store.add("子1", parent_id=parent.id)
    c2 = store.add("子2", parent_id=parent.id)
    top = store.add("顶层")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    ev = QContextMenuEvent(QContextMenuEvent.Reason.Mouse, QPoint(5, 5), QPoint(50, 50))
    w._active_items[top.id].contextMenuEvent(ev)
    assert t("task.unparent") not in [text for text, _ in menus[-1]]

    w._active_items[c1.id].contextMenuEvent(ev)
    app.processEvents()
    assert t("task.unparent") in [text for text, _ in menus[-1]]
    assert store.get(c1.id).parent_id is None
    assert w._active_items[c1.id].level == 0
    assert [it.task.id for it in w._ordered_task_items()] == [
        parent.id, c2.id, c1.id, top.id,
    ]
    # 已持久化
    assert TaskStore(tmp_path / "tasks.json").get(c1.id).parent_id is None

    # 锁定态:子项也不弹菜单、不改变层级
    count_before = len(menus)
    w.set_locked(True)
    w._active_items[c2.id].contextMenuEvent(ev)
    assert len(menus) == count_before
    assert store.get(c2.id).parent_id == parent.id


def test_child_drag_stationary_pointer_does_not_oscillate(app, tmp_path):
    """同一鼠标位置连发多次移动,行顺序与层级必须稳定(不来回抖动)。"""
    store = TaskStore(tmp_path / "tasks.json")
    tops = [store.add(f"T{i}") for i in range(3)]
    for t in tops[:2]:
        for j in range(2):
            store.add(f"{t.text}-子{j}", parent_id=t.id)
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 600)
    w.show()
    app.processEvents()

    children = [t for t in store.active_tasks() if t.parent_id]
    max_h = w.list_widget.height()
    for child in children:
        cid = child.id
        w._on_task_drag_started(cid, w._active_items[cid].mapToGlobal(QPoint(8, 8)))
        for py in range(-10, max_h + 40, 9):
            gpos = w.list_widget.mapToGlobal(QPoint(40, py))
            sigs = []
            for _ in range(3):
                w._on_task_drag_moved(cid, gpos)
                sigs.append(tuple(w._drag_signature()))
            assert sigs[1:] == [sigs[1], sigs[1]], f"抖动于 child={cid}, py={py}: {sigs}"
        w._on_task_drag_finished(cid)
        app.processEvents()
        assert store.get(cid).parent_id is not None


@pytest.mark.parametrize("where", ["viewport", "edit"])
def test_edit_right_click_menu_keeps_editing_and_restores_focus(app, tmp_path, where):
    """编辑态右键:弹编辑框菜单但不退出编辑,菜单关闭后焦点回到编辑框还能接着输入。

    原 bug:菜单弹出激活弹出窗口让 edit 收到 FocusOut(PopupFocusReason),旧代码不区分
    reason 直接提交并切回 label 页,留下一个还浮在屏幕上的编辑菜单;菜单关掉后焦点落
    在 label 上,之后的 FocusOut 也不再发给已隐藏的 edit,会把编辑态卡死或双行同编。
    """
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QContextMenuEvent, QFocusEvent, QTextCursor

    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("初始文本")
    other = store.add("另一任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(420, 300)
    w.show()
    app.processEvents()

    try:
        item = w._active_items[task.id]
        other_item = w._active_items[other.id]
        app.clipboard().setText("剪贴板内容")
        item.start_edit()
        item.edit.setPlainText("草稿文本")
        item.edit.moveCursor(QTextCursor.End)
        app.processEvents()

        seen = {}
        errors = []
        orig_cs = item.edit.createStandardContextMenu

        def wrapped_cs(*args, **kwargs):
            menu = orig_cs(*args, **kwargs)

            def inside_menu_loop():
                try:
                    # 模拟 Windows 弹出窗口激活时发来的焦点离开
                    app.sendEvent(
                        item.edit,
                        QFocusEvent(QEvent.FocusOut, Qt.PopupFocusReason),
                    )
                    app.processEvents()
                    seen["editing_during_menu"] = item._editing
                    seen["page_during_menu"] = (
                        item.stack.currentIndex() == item._EDIT_PAGE
                    )
                    seen["committed_too_early"] = task.text != "初始文本"
                    paste_act = next(
                        a for a in menu.actions() if a.objectName() == "edit-paste"
                    )
                    seen["paste_enabled"] = paste_act.isEnabled()
                    paste_act.trigger()
                except Exception as exc:  # noqa: BLE001 - 捕获后退出模态循环再抛
                    errors.append(exc)
                finally:
                    menu.close()

            menu.aboutToShow.connect(lambda: QTimer.singleShot(0, inside_menu_loop))
            return menu

        item.edit.createStandardContextMenu = wrapped_cs
        target = item.edit.viewport() if where == "viewport" else item.edit
        gpos = target.mapToGlobal(QPoint(8, 8))
        try:
            app.sendEvent(
                target,
                QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(8, 8), gpos),
            )
            app.processEvents()
        finally:
            item.edit.__dict__.pop("createStandardContextMenu", None)

        assert not errors, errors
        assert seen.get("editing_during_menu") is True
        assert seen.get("page_during_menu") is True
        assert seen.get("committed_too_early") is False
        assert seen.get("paste_enabled") is True

        # 菜单关闭后仍在编辑态,焦点回到编辑框,粘贴已生效
        assert item._editing is True
        assert item.stack.currentIndex() == item._EDIT_PAGE
        assert item.label.isVisible() is False
        assert "剪贴板内容" in item.edit.toPlainText()
        assert app.focusWidget() is item.edit
        assert item.edit.hasFocus() is True

        # 接着输入并点走(失焦提交),正常退出编辑且保存完整文本
        cur = item.edit.textCursor()
        cur.movePosition(QTextCursor.End)
        cur.insertText("后续输入")
        expected = item.edit.toPlainText()
        other_item.label.setFocus(Qt.MouseFocusReason)
        app.processEvents()
        assert item._editing is False
        assert item.stack.currentIndex() == item._LABEL_PAGE
        assert task.text == expected
    finally:
        w.close()


class _FakeEditMenu:
    """带真实 Signal 的假菜单,用来同步模拟菜单弹出期间的事件与关闭流程。"""

    def __init__(self, exec_body=None):
        from PySide6.QtCore import QObject, Signal

        class _Emitter(QObject):
            aboutToHide = Signal()

        self._emitter = _Emitter()
        self.aboutToHide = self._emitter.aboutToHide
        self._exec_body = exec_body
        self.exec_positions = []

    def setAttribute(self, *args):
        pass

    def exec(self, *args):
        self.exec_positions.append(args[0] if args else None)
        if self._exec_body is not None:
            self._exec_body(self)


def test_edit_context_menu_consumed_on_edit_and_viewport(app, tmp_path, monkeypatch):
    """edit 与 edit.viewport() 的 ContextMenu 事件都被消费,不走 C++ 默认菜单。"""
    from PySide6.QtGui import QContextMenuEvent

    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("内容")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    try:
        item = w._active_items[task.id]
        item.start_edit()
        app.processEvents()

        menus = []

        def make_fake():
            def on_exec(m):
                m.aboutToHide.emit()

            m = _FakeEditMenu(on_exec)
            menus.append(m)
            return m

        monkeypatch.setattr(item.edit, "createStandardContextMenu", make_fake)

        expected_positions = []
        for target in (item.edit, item.edit.viewport()):
            ce = QContextMenuEvent(
                QContextMenuEvent.Mouse, QPoint(3, 4), target.mapToGlobal(QPoint(3, 4))
            )
            expected_positions.append(ce.globalPos())
            assert item.eventFilter(target, ce) is True
            assert item._edit_menu_open is False
            assert item._editing is True
            assert item.stack.currentIndex() == item._EDIT_PAGE

        assert len(menus) == 2
        assert [m.exec_positions[0] for m in menus] == expected_positions

        # 展示态或锁定态调用 _show_edit_context_menu 不应弹菜单
        item._exit_edit()
        item._show_edit_context_menu(QPoint(0, 0))
        assert len(menus) == 2

        # 菜单 exec 尚未返回时外部把窗口锁定(编辑已退出):菜单关闭不能把焦点抢给隐藏 edit
        item._locked = False
        item.set_locked(False)
        item.start_edit()
        item.edit.setPlainText("锁定时草稿")
        observed = {}

        def lock_during_exec(m):
            item.set_locked(True)
            item.label.setFocus(Qt.OtherFocusReason)
            m.aboutToHide.connect(
                lambda: observed.setdefault("focus_on_hidden_edit", item.edit.hasFocus())
            )
            m.aboutToHide.emit()

        monkeypatch.setattr(
            item.edit, "createStandardContextMenu", lambda: _FakeEditMenu(lock_during_exec)
        )
        item._show_edit_context_menu(QPoint(0, 0))
        assert observed.get("focus_on_hidden_edit") is False
        assert item._edit_menu_open is False
        assert item.stack.currentIndex() == item._LABEL_PAGE
    finally:
        w.close()


def test_right_click_other_task_while_editing_commits_and_closes_edit(app, tmp_path):
    """编辑 A 时去右键任务 B 的 label:A 提交草稿并退出编辑,弹出的是 B 的任务菜单。"""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QMenu

    from sticky_tasks.i18n import t

    store = TaskStore(tmp_path / "tasks.json")
    ta = store.add("A 原文")
    tb = store.add("B 原文")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(420, 300)
    w.show()
    app.processEvents()

    seen = {}
    errors = []

    def inspect_and_close_b_menu():
        try:
            popups = [m for m in app.topLevelWidgets() if isinstance(m, QMenu) and m.isVisible()]
            seen["visible_menus"] = len(popups)
            seen["menu_texts"] = (
                [a.text() for a in popups[0].actions() if not a.isSeparator()]
                if popups
                else []
            )
            seen["a_committed"] = ta.text
            seen["a_editing"] = ia._editing
            seen["a_page_is_label"] = ia.stack.currentIndex() == ia._LABEL_PAGE
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            for m in app.topLevelWidgets():
                if isinstance(m, QMenu) and m.isVisible():
                    m.close()

    try:
        ia = w._active_items[ta.id]
        ib = w._active_items[tb.id]
        ia.start_edit()
        ia.edit.setPlainText("A 的草稿")
        app.processEvents()

        QTimer.singleShot(0, inspect_and_close_b_menu)
        ev = QContextMenuEvent(
            QContextMenuEvent.Mouse, QPoint(5, 5), ib.label.mapToGlobal(QPoint(5, 5))
        )
        app.sendEvent(ib.label, ev)
        app.processEvents()

        assert not errors, errors
        assert seen["visible_menus"] == 1
        assert t("task.edit") in seen["menu_texts"]  # 是任务菜单,不是输入框菜单
        assert seen["a_committed"] == "A 的草稿"
        assert seen["a_editing"] is False
        assert seen["a_page_is_label"] is True

        assert ia._editing is False and ib._editing is False
        assert sum(1 for it in w._active_items.values() if it._editing) == 0
    finally:
        for m in app.topLevelWidgets():
            if isinstance(m, QMenu) and m.isVisible():
                m.close()
        w.close()


def test_unrelated_popup_focus_out_still_finishes_edit(app, tmp_path):
    """非本编辑菜单引起的 PopupFocusReason 失焦仍按普通失焦处理:提交并退出编辑。"""
    from PySide6.QtGui import QFocusEvent

    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("原文")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.show()
    app.processEvents()

    try:
        item = w._active_items[task.id]
        item.start_edit()
        item.edit.setPlainText("失焦提交的内容")
        app.processEvents()

        app.sendEvent(item.edit, QFocusEvent(QEvent.FocusOut, Qt.PopupFocusReason))
        app.processEvents()
        assert item._editing is False
        assert item.stack.currentIndex() == item._LABEL_PAGE
        assert task.text == "失焦提交的内容"
    finally:
        w.close()


# ---- 简约外观去味:无装饰蓝点/蓝勾、恢复箭头、柔和关闭叉、柔外投影 ----


def test_header_brand_dot_removed_and_title_aligned(app, tmp_path):
    """JUST DO IT 左侧没有蓝色点缀圆点,标题贴在顶栏左边距处(锁定态也不乱跑)。"""
    store = TaskStore(tmp_path / "tasks.json")
    store.add("任务一")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(360, 420)
    w.show()
    app.processEvents()

    try:
        assert not hasattr(w.header, "brand_dot")
        assert not [
            c for c in w.header.findChildren(QWidget) if type(c).__name__ == "_BrandDot"
        ]
        assert w.header.title_label.isVisible()
        assert w.header.title_label.text() == "JUST DO IT."
        expected_x = w.container.mapTo(w, QPoint(0, 0)).x() + (
            w.header.layout().contentsMargins().left()
        )
        assert w.header.title_label.mapTo(w, QPoint(0, 0)).x() == expected_x

        w.set_locked(True)
        app.processEvents()
        assert w.header.title_label.isVisible()
        assert w.header.title_label.mapTo(w, QPoint(0, 0)).x() == expected_x
    finally:
        w.close()


def test_completed_rows_no_blue_badge_and_text_aligned(app, tmp_path):
    """已完成行左侧不再画蓝勾圆标,文字左缘与主列表任务文字精确对齐。"""
    from PySide6.QtGui import QImage

    store = TaskStore(tmp_path / "tasks.json")
    a1 = store.add("活跃一")
    store.add("活跃二")
    p = store.add("父任务")
    c1 = store.add("已完成顶层")
    c2 = store.add("已完成子项", parent_id=p.id)
    store.complete(c1.id)
    store.complete(c2.id)
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.resize(380, 480)
    w.show()
    if not w._completed_expanded:
        w.toggle_completed()
    app.processEvents()

    try:
        active_item = w._active_items[a1.id]
        active_text_x = active_item.label.mapTo(w, QPoint(0, 0)).x()
        rows = list(w.completed_panel._row_for.values())
        assert len(rows) == 2
        for row in rows:
            # 不再自绘任何蓝底白勾圆标(QFrame 默认背景即可)
            assert "paintEvent" not in type(row).__dict__
            assert row.label.mapTo(w, QPoint(0, 0)).x() == active_text_x

            # 左侧让位区域里也没有蓝色圆点像素
            im = row.grab().toImage()
            margin_right = row.layout().contentsMargins().left() - 4
            blue_pixels = 0
            for x in range(0, max(1, margin_right)):
                for y in range(0, im.height(), 2):
                    c = im.pixelColor(x, y)
                    if c.alpha() > 80 and c.blue() > c.red() + 50 and c.blue() > 120:
                        blue_pixels += 1
            assert blue_pixels == 0
    finally:
        w.close()


def _max_alpha_near(im, x, y, r=2):
    best = 0
    for xx in range(max(0, x - r), min(im.width(), x + r + 1)):
        for yy in range(max(0, y - r), min(im.height(), y + r + 1)):
            best = max(best, im.pixelColor(xx, yy).alpha())
    return best


def test_restore_button_arrow_connected_and_hover_soft(app, tmp_path):
    """恢复按钮画完整的逆时针回转箭头(箭头两翼与圆弧都有笔画),悬停不铺实色蓝块。"""
    from PySide6.QtGui import QImage, QRegion
    from sticky_tasks.completed_panel import _RestoreButton

    btn = _RestoreButton()
    btn.set_theme(AppSettings().to_theme())
    btn.resize(24, 24)

    def render_btn():
        im = QImage(24, 24, QImage.Format_ARGB32)
        im.fill(Qt.transparent)
        btn.render(im, QPoint(0, 0), QRegion(), QWidget.RenderFlags(0))
        return im

    im = render_btn()
    scale = 14.5 / 24.0

    def to_widget(lx, ly):
        return round(12 + (lx - 12) * scale), round(12 + (ly - 12) * scale)

    # 箭头竖翼(1,7)、横翼(4,10)、底部圆弧(12,21)、右侧圆弧(21,12) 都要画出来
    for pt in ((1, 7), (4, 10), (12, 21), (21, 12)):
        wx, wy = to_widget(*pt)
        assert _max_alpha_near(im, wx, wy) > 110, f"缺少笔画点 {pt} -> ({wx},{wy})"

    # 悬停态只铺柔和浅色底,不是不透明的强调色蓝块
    btn._hovered = True
    im_hover = render_btn()
    bg_px = im_hover.pixelColor(2, 12)
    assert 0 < bg_px.alpha() < 80, f"悬停底过实 alpha={bg_px.alpha()}"


def _send_click(widget, local_pt):
    global_pt = widget.mapToGlobal(local_pt)
    for et, btns in (
        (QEvent.MouseButtonPress, Qt.LeftButton),
        (QEvent.MouseButtonRelease, Qt.NoButton),
    ):
        app = QApplication.instance()
        app.sendEvent(
            widget,
            QMouseEvent(
                et, QPointF(local_pt), QPointF(global_pt),
                Qt.LeftButton, btns, Qt.NoModifier,
            ),
        )


def test_tool_windows_custom_close_and_esc(app, tmp_path):
    """设置/历史窗口无边框 + 柔和小叉:无大红悬停,点击小叉和 Esc 都能关闭(隐藏)。"""
    from PySide6.QtGui import QColor, QImage, QKeyEvent, QRegion
    from sticky_tasks.settings_dialog import SettingsWindow
    from sticky_tasks.history_window import HistoryWindow

    store = TaskStore(tmp_path / "tasks.json")
    store.add("一条历史")
    s = store.active_tasks()[0]
    store.complete(s.id)

    for win in (SettingsWindow(AppSettings()), HistoryWindow(store)):
        try:
            flags = win.windowFlags()
            assert flags & Qt.Tool
            assert flags & Qt.FramelessWindowHint
            assert not (flags & Qt.WindowCloseButtonHint)
            win.show()
            app.processEvents()
            assert win.isVisible()

            cb = win._title_bar.close_button
            renders = []
            for hov, pr in ((False, False), (True, False), (True, True)):
                cb._hovered, cb._pressed = hov, pr
                im = QImage(26, 26, QImage.Format_ARGB32)
                im.fill(QColor("#1f2026"))
                cb.render(im, QPoint(0, 0), QRegion(), QWidget.RenderFlags(0))
                renders.append(im)
                red_px = sum(
                    1
                    for x in range(26)
                    for y in range(26)
                    if (
                        im.pixelColor(x, y).red() > 150
                        and im.pixelColor(x, y).green() < 90
                        and im.pixelColor(x, y).blue() < 90
                    )
                )
                assert red_px == 0, "关闭按钮出现大红底色"
            cb._hovered = cb._pressed = False

            # 普通态有清晰的叉笔画;悬停底只比底色略亮一点(不铺大红/大色块)
            stroke_px = sum(
                1
                for x in range(7, 19)
                for y in range(7, 19)
                if renders[0].pixelColor(x, y).red() > 100
            )
            assert stroke_px > 8
            delta = renders[1].pixelColor(4, 13).red() - renders[0].pixelColor(4, 13).red()
            assert 0 < delta < 35

            # 点小叉关闭,且不会误触发拖动
            cb._hovered = False
            _send_click(cb, QPoint(13, 13))
            app.processEvents()
            assert not win.isVisible()
            assert win._drag_offset is None

            win.show()
            app.processEvents()
            assert win.isVisible()
            app.sendEvent(
                win,
                QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier),
            )
            app.processEvents()
            assert not win.isVisible()
        finally:
            win.close()

    sw = SettingsWindow(AppSettings())
    assert sw.width() == 336
    sw.close()


def test_history_title_drag_and_edge_resize_fallback(app, tmp_path, monkeypatch):
    """无边框历史窗口:标题栏按住可拖动,右边缘可缩放(startSystem* 不可用时手动兜底)。"""
    from PySide6.QtGui import QWindow
    from sticky_tasks.history_window import HistoryWindow

    monkeypatch.setattr(QWindow, "startSystemMove", lambda self: False)
    monkeypatch.setattr(QWindow, "startSystemResize", lambda self, edges: False)

    store = TaskStore(tmp_path / "tasks.json")
    win = HistoryWindow(store)
    try:
        win.move(120, 90)
        win.show()
        app.processEvents()

        bar = win._title_bar
        title_right = bar.title_label.geometry().right()
        close_left = bar.close_button.geometry().left()
        lx = (title_right + close_left) // 2
        local0 = QPointF(lx, 13)
        global0 = QPointF(bar.mapToGlobal(QPoint(int(lx), 13)))

        app.sendEvent(
            bar,
            QMouseEvent(
                QEvent.MouseButtonPress, local0, global0,
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
            ),
        )
        assert win._drag_offset is not None
        app.sendEvent(
            bar,
            QMouseEvent(
                QEvent.MouseMove, local0 + QPointF(35, 24), global0 + QPointF(35, 24),
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
            ),
        )
        assert (win.x(), win.y()) == (155, 114)
        app.sendEvent(
            bar,
            QMouseEvent(
                QEvent.MouseButtonRelease, local0 + QPointF(35, 24), global0 + QPointF(35, 24),
                Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
            ),
        )
        assert win._drag_offset is None

        # 右边缘拖动缩放
        wpos = QPoint(win.width() - 3, win.height() // 2)
        assert win.edge_at(wpos) & Qt.RightEdge
        card_local = win.card.mapFrom(win, wpos)
        gpos0 = QPointF(win.card.mapToGlobal(card_local))
        start_w = win.width()
        app.sendEvent(
            win.card,
            QMouseEvent(
                QEvent.MouseButtonPress, QPointF(card_local), gpos0,
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
            ),
        )
        assert win._manual_resize is not None
        app.sendEvent(
            win.card,
            QMouseEvent(
                QEvent.MouseMove, QPointF(card_local) + QPointF(40, 0), gpos0 + QPointF(40, 0),
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier,
            ),
        )
        assert win.width() == start_w + 40
        app.sendEvent(
            win.card,
            QMouseEvent(
                QEvent.MouseButtonRelease, QPointF(card_local) + QPointF(40, 0), gpos0 + QPointF(40, 0),
                Qt.LeftButton, Qt.NoButton, Qt.NoModifier,
            ),
        )
        assert win._manual_resize is None
    finally:
        win.close()


def test_edge_shadow_soft_no_black_ring_on_light_theme(app, tmp_path):
    """浅色背景高不透明度放在浅色桌面上:容器外侧不再有浓黑羽化圈。"""
    from PySide6.QtGui import QImage, QPainter, QColor

    store = TaskStore(tmp_path / "tasks.json")
    store.add("浅色任务")
    w = MainWindow(store, settings_path=tmp_path / "settings.json")
    w.settings.bg_color = "#F2F2F4"
    w.settings.text_color = "#2A2D35"
    w.settings.bg_opacity = 245
    w.apply_theme()
    w.resize(340, 420)
    w.show()
    app.processEvents()

    try:
        wallpaper = QColor("#D5DCE6")
        im = QImage(w.width(), w.height(), QImage.Format_ARGB32)
        im.fill(wallpaper)
        p = QPainter(im)
        w.render(p, QPoint(0, 0))
        p.end()

        x_edge = w.container.geometry().left() - 1  # 紧贴容器外侧的像素(外层透明边距内)
        y_mid = w.height() // 2
        near = im.pixelColor(x_edge, y_mid)
        avg = (near.red() + near.green() + near.blue()) / 3
        assert avg > 175, f"容器外侧出现暗带,亮度={avg}"

        outer = im.pixelColor(0, y_mid)
        assert abs(outer.red() - wallpaper.red()) < 12
        assert abs(outer.green() - wallpaper.green()) < 12

        # 位图 alpha 剖面单调向外递减,且边缘外侧不堆叠高 alpha
        pm_img = w._edge_fade_pixmap().toImage()
        alphas = [pm_img.pixelColor(x, y_mid).alpha() for x in range(0, 8)]
        assert alphas == sorted(alphas)  # 从外到内平滑递增
        assert alphas[0] < 8 and alphas[-1] < 40
    finally:
        w.close()

