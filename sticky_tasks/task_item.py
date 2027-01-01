"""单个任务项:圆点(点击完成)+ 文字(右键编辑/删除)+ 行尾加号/折叠箭头。"""

from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QStackedWidget,
    QMenu, QFrame, QPlainTextEdit, QSizePolicy, QApplication,
)
from PySide6.QtCore import Signal, Qt, QEvent, QTimer, QPoint, QPointF, QRectF
from PySide6.QtGui import (
    QCursor, QTextCursor, QTextLayout, QTextOption, QPainter, QColor, QPen,
    QFont, QPalette, QKeySequence,
)

from .app_settings import Theme
from .i18n import t

ZWSP = "​"  # 零宽空格 U+200B,提供 QLabel 任意字符处的断行点

TEXT_MASK = "•••"  # 隐藏任务内容时的固定掩码:不泄露字数与行数

CHILD_INDENT = 16  # 子项相对父项的缩进宽度(与父项圆点直径同量级)
GRIP_WIDTH = 16    # 行左侧专用拖拽手柄的宽度
ROW_LEFT_PAD = 12  # 行内容左边距(与右边距一致,锁定态文字不偏心)
ROW_SPACING = 8    # 手柄/圆点/文字之间的横向间距


def wrap_for_label(text):
    """在文本的每个字符后插入零宽空格(U+200B),作为 QLabel 的断行点。

    QLabel.wordWrap 只在词边界换行;连续数字/英文等无空格长串没有
    断行点,会被当成一个词不换行、横向溢出。零宽空格提供"任意字符处
    可断行"的断点,但它零宽,渲染完全不可见,复制文本也不受影响。
    仅用于展示用的 label;store 里始终存原始文本。
    """
    # 逐字符拼接,跳过空白字符:空格/制表符本身就是断行点,不再在其后插 ZWSP。
    return "".join(
        ch if ch.isspace() else ch + ZWSP
        for ch in text
    )




class DotButton(QWidget):
    """自绘圆形完成按钮:悬停时圈内浮现对勾预览。"""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(t("task.mark_done"))
        self._hovered = False
        self._normal_color = QColor("#55555f")
        self._accent_color = QColor("#5ea0ff")
        self._pressed = False
        self.setMouseTracking(True)

    def set_theme(self, theme: Theme):
        self._normal_color = theme.icon_color
        self._accent_color = theme.accent_color
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hovered:
            # 悬停实心强调色圆 + 白勾:完成动作的视觉反馈明确、有吸引力
            fill = self._accent_color
            if self._pressed:
                fill = QColor(
                    max(0, fill.red() - 26),
                    max(0, fill.green() - 26),
                    max(0, fill.blue() - 26),
                )
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            inset = 1.6 if self._pressed else 1.8
            p.drawEllipse(QRectF(self.rect()).adjusted(inset, inset, -inset, -inset))
            pen = QPen(QColor("#ffffff"), 1.7)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            cx, cy = self.width() / 2, self.height() / 2
            p.drawLine(QPointF(cx - 3.3, cy + 0.2), QPointF(cx - 0.9, cy + 2.6))
            p.drawLine(QPointF(cx - 0.9, cy + 2.6), QPointF(cx + 3.5, cy - 2.4))
        else:
            p.setPen(QPen(self._normal_color, 1.4))
            p.setBrush(Qt.NoBrush)
            r = QRectF(self.rect()).adjusted(2.5, 2.5, -2.5, -2.5)
            p.drawEllipse(r)
        p.end()

    def enterEvent(self, event):
        self._hovered = True
        self.update()

    def leaveEvent(self, event):
        self._hovered = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = True
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            if self.rect().contains(event.position().toPoint()):
                self.clicked.emit()
            event.accept()
            return
        self._pressed = False
        super().mouseReleaseEvent(event)

class ChevronButton(QWidget):
    """折叠/展开子项的小箭头:展开朝下,折叠朝右。"""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self._expanded = True
        self._hovered = False
        self._color = QColor("#8e9099")
        self._accent_color = QColor("#5ea0ff")
        self._hover_bg = QColor(255, 255, 255, 22)
        self.setMouseTracking(True)
        self._sync_tooltip()

    def set_theme(self, theme: Theme):
        self._color = theme.icon_color
        self._accent_color = theme.accent_color
        self._hover_bg = QColor(
            theme.icon_hover_color.red(), theme.icon_hover_color.green(),
            theme.icon_hover_color.blue(), 30,
        )
        self.update()

    def set_expanded(self, expanded):
        if self._expanded != bool(expanded):
            self._expanded = bool(expanded)
            self._sync_tooltip()
            self.update()

    def _sync_tooltip(self):
        key = "task.collapse" if self._expanded else "task.expand"
        self.setToolTip(t(key))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hovered:
            p.setPen(Qt.NoPen)
            p.setBrush(self._hover_bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        color = self._accent_color if self._hovered else self._color
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        cx, cy = self.width() / 2, self.height() / 2
        if self._expanded:
            p.drawLine(QPointF(cx - 3.2, cy - 1.5), QPointF(cx, cy + 1.7))
            p.drawLine(QPointF(cx, cy + 1.7), QPointF(cx + 3.2, cy - 1.5))
        else:
            p.drawLine(QPointF(cx - 1.5, cy - 3.2), QPointF(cx + 1.7, cy))
            p.drawLine(QPointF(cx + 1.7, cy), QPointF(cx - 1.5, cy + 3.2))
        p.end()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class PlusButton(QWidget):
    """行尾的小加号:给这条任务新建一个子项。

    鼠标停在整行上时才显形(平时只占位、不绘制,避免每行尾巴都挂一个符号),
    所以是否画出来由 TaskItem 的悬停状态驱动,而不是它自己的 hover。
    """
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(18, 18)
        self.setFocusPolicy(Qt.NoFocus)
        self._available = True      # 这一行能不能加子项(子项行/锁定态不能)
        self._active = False        # 行被悬停时显形
        self._hovered = False       # 鼠标停在加号本身上(铺柔和圆角底)
        self._color = QColor("#8e9099")
        self._accent_color = QColor("#5ea0ff")
        self._hover_bg = QColor(255, 255, 255, 22)
        self.setMouseTracking(True)
        self.setToolTip(t("task.add_subtask"))
        self._sync_cursor()

    def set_theme(self, theme: Theme):
        self._color = theme.icon_color
        self._accent_color = theme.accent_color
        self._hover_bg = QColor(
            theme.icon_hover_color.red(), theme.icon_hover_color.green(),
            theme.icon_hover_color.blue(), 30,
        )
        self.update()

    def set_available(self, available):
        available = bool(available)
        if available == self._available:
            return
        self._available = available
        self.setVisible(available)      # 不可用时彻底不占位,把宽度还给文字
        if not available:
            self._active = False
        self._sync_cursor()
        self.update()

    def set_active(self, active):
        active = bool(active) and self._available
        if active == self._active:
            return
        self._active = active
        self._sync_cursor()
        self.update()

    def _sync_cursor(self):
        shape = Qt.PointingHandCursor if self._active else Qt.ArrowCursor
        self.setCursor(QCursor(shape))

    def paintEvent(self, event):
        if not self._active:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hovered:
            p.setPen(Qt.NoPen)
            p.setBrush(self._hover_bg)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        pen = QPen(self._accent_color if self._hovered else self._color, 1.5)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        cx, cy = self.width() / 2, self.height() / 2
        r = 3.8
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
        p.end()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._available:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class GripButton(QWidget):
    """行左侧专用拖拽手柄。

    整行只有这里显示张开手掌光标,也只有从这里按下拖动才会触发排序/换组;
    手柄吃满行内容高度(点击目标大),锁定态隐藏。
    """

    def __init__(self, item):
        super().__init__(item)
        self._item = item
        self._hovered = False
        self._color = QColor("#8e9099")
        self._hover_bg = QColor(255, 255, 255, 22)
        self.setFixedWidth(GRIP_WIDTH)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        self.setCursor(QCursor(Qt.OpenHandCursor))
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)
        self.setToolTip(t("task.drag_handle"))

    def set_theme(self, theme: Theme):
        self._color = theme.icon_color
        self._hover_bg = QColor(
            theme.highlight_color.red(), theme.highlight_color.green(),
            theme.highlight_color.blue(), theme.highlight_color.alpha() + 14,
        )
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
        if self._hovered and not self._item._dragging:
            p.setPen(Qt.NoPen)
            p.setBrush(self._hover_bg)
            p.drawRoundedRect(
                QRectF(self.rect()).adjusted(1.0, 2.0, -1.0, -2.0), 4, 4
            )
        c = self._color
        alpha = 230 if self._hovered else 125
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c.red(), c.green(), c.blue(), alpha))
        cx, cy = self.width() / 2.0, self.height() / 2.0
        for dx in (-2.4, 2.4):
            for dy in (-4.2, 0.0, 4.2):
                p.drawEllipse(QPointF(cx + dx, cy + dy), 1.05, 1.05)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._item._locked:
            self._item._grip_press(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._item._press_global_pos is not None or self._item._dragging:
            self._item._grip_move(
                event.globalPosition().toPoint(), bool(event.buttons() & Qt.LeftButton)
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and (
            self._item._press_global_pos is not None or self._item._dragging
        ):
            self._item._finish_drag_gesture()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def event(self, event):
        if event.type() == QEvent.UngrabMouse and (
            self._item._press_global_pos is not None or self._item._dragging
        ):
            self._item._finish_drag_gesture()
        return super().event(event)

    def hideEvent(self, event):
        if self._item._press_global_pos is not None or self._item._dragging:
            self._item._finish_drag_gesture()
        super().hideEvent(event)


class _TaskLabel(QLabel):
    """支持直接框选的只读任务文本:在鼠标操作或程序改选后通知选中状态变化。"""

    selection_changed = Signal()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.selection_changed.emit()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.selection_changed.emit()

    def setSelection(self, index, length):
        super().setSelection(index, length)
        self.selection_changed.emit()


class TaskItem(QWidget):
    """一行任务。

    交互与光标严格一一对应:
    - 圆点 → 点击完成(completed);箭头 → 折叠;行尾加号 → 新建子项
    - 文字(label,IBeam 光标)→ 左键直接框选文字(Ctrl+C 复制),双击进入编辑;
      在文字上拖动永远不触发排序,也不移动窗口
    - 左侧专用手柄(grip,OpenHand 张开手掌光标)→ 唯一可拖拽排序/换组的入口,
      拖动期间全局光标为握拳(ClosedHand);行其它空白处统一 Arrow 光标,
      按下既不拖任务也不移动窗口
    - 右键 → 复制/编辑/折叠/删除 菜单;编辑提交且变化 → text_changed(task_id, text)
    - 编辑后文本被清空 → delete_requested(task_id)
    """

    completed = Signal(str)
    text_changed = Signal(str, str)
    delete_requested = Signal(str)
    collapse_toggled = Signal(str)
    subtask_requested = Signal(str)
    unparent_requested = Signal(str)
    text_selected = Signal(str)
    drag_started = Signal(str, QPoint)
    drag_moved = Signal(str, QPoint)
    drag_finished = Signal(str)

    _LABEL_PAGE, _EDIT_PAGE = 0, 1

    def __init__(self, task):
        super().__init__()
        self.task = task
        self._locked = False
        self._text_hidden = False  # 隐私模式:展示层用掩码替换任务文本
        self._hovered = False
        self._editing = False     # 编辑态:行底铺柔和强调色高亮,文本位置与 label 对齐
        self._level = task.level          # 0 = 顶层,1 = 子项
        self._has_children = False
        self._collapsed = False
        self._fit_pending = False
        self._reset_edit_scroll_pending = False
        self._ignore_focus_out = False
        self._edit_menu_open = False  # 编辑态右键菜单 exec 期间为 True
        self._press_global_pos = None
        self._dragging = False
        self._drag_cursor_override = False
        self._sep_color = QColor(255, 255, 255, 8)
        self._show_separator = self._level == 0  # 由 _sync_tree 按组内末位可见行刷新
        self._hover_color = QColor(255, 255, 255, 6)
        self._guide_color = QColor(255, 255, 255, 26)
        self._drag_color = QColor(94, 160, 255, 110)
        self._accent_color = QColor("#5ea0ff")
        self._text_color = QColor("#e9e9ef")
        self._font_family = "Segoe UI Variable"
        self._font_size = 13
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.ArrowCursor))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)

        lay = QHBoxLayout(self)
        self._layout = lay
        lay.setContentsMargins(ROW_LEFT_PAD + self._level * CHILD_INDENT, 7, 12, 7)
        lay.setSpacing(ROW_SPACING)

        # 专用拖拽手柄:独立占位列,只有它能抓手拖动排序
        self.grip = GripButton(self)
        lay.addWidget(self.grip)

        # 圆点:QPainter 手绘正圆
        self.dot = DotButton()
        self.dot.clicked.connect(lambda: self.completed.emit(self.task.id))
        lay.addWidget(self.dot)

        # 文字:展示用 QLabel;编辑用 QPlainTextEdit 懒创建(首次进入编辑才实例化,
        # 避免每行都背一个重量级文本编辑器)。样式统一由容器级 QSS 提供。
        self.stack = QStackedWidget()
        self.stack.setObjectName("taskStack")
        self.stack.setFrameShape(QFrame.NoFrame)
        self.stack.setMinimumWidth(0)
        self.stack.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)

        self.label = _TaskLabel(self._display_text())
        self.label.setObjectName("taskText")
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.PlainText)
        # IBeam 光标下必须真能选中文字:左键按下/移动/松开全部交给 QLabel 原生处理,
        # 双击才进入编辑态。锁定态同样可以选中复制,只是不能编辑。
        self.label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # Ignored 使 label 的 minimumSizeHint(长串时为整行宽度)不参与布局。
        # 连续数字/英文等无空格长串之所以能换行,靠 wrap_for_label 注入的
        # 零宽空格(U+200B)提供断行点——QLabel.wordWrap 只在词边界换行,
        # 没有断行点的纯数字串会被当成一个整体词,撑到内容宽度。
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.label.setMinimumWidth(0)
        self.label.setMaximumWidth(16777215)
        self.label.setCursor(QCursor(Qt.IBeamCursor))
        self.label.selection_changed.connect(self._on_label_selection_changed)
        self.label.installEventFilter(self)

        self.edit = None  # 懒创建,见 _ensure_edit()

        self.stack.addWidget(self.label)
        self.stack.setCurrentIndex(self._LABEL_PAGE)
        lay.addWidget(self.stack, 1)

        # 新建子项的加号:常驻占位,鼠标停在行上才画出来
        self.plus = PlusButton()
        self.plus.clicked.connect(lambda: self.subtask_requested.emit(self.task.id))
        lay.addWidget(self.plus)

        # 折叠箭头:只有父项才显示,放在加号右侧(隐藏时不占位)
        self.chev = ChevronButton()
        self.chev.clicked.connect(lambda: self.collapse_toggled.emit(self.task.id))
        self.chev.setVisible(False)
        lay.addWidget(self.chev)
        self._sync_plus()   # 子项建出来就没有下一层,先按初始层级定好占位

    # ---- 隐藏文本(隐私模式) ----
    def _display_text(self):
        """展示层文本:隐藏态用固定掩码,否则原文+断行零宽空格。"""
        if self._text_hidden:
            return TEXT_MASK
        return wrap_for_label(self.task.text or "")

    def set_text_hidden(self, hidden):
        hidden = bool(hidden)
        # 开启隐私模式时先把正在编辑的行提交并收起,否则文本框里的明文还留在屏幕上
        if hidden and self.stack.currentIndex() == self._EDIT_PAGE:
            self._on_editing_finished()
        self._text_hidden = hidden
        self.label.setText(self._display_text())
        self._schedule_fit_height()

    # ---- 层级(父项 / 子项)----
    @property
    def level(self):
        return self._level

    def set_tree_state(self, level, has_children, collapsed):
        """更新缩进、折叠箭头与父项字重。

        缩进只改左边距,子项因此共享父项的行高逻辑;父项加粗让"标题行"
        在一屏任务里能被一眼区分出来。
        """
        level = 1 if level else 0
        has_children = bool(has_children)
        collapsed = bool(collapsed)
        if (
            level == self._level
            and has_children == self._has_children
            and collapsed == self._collapsed
        ):
            return
        self._level = level
        self._show_separator = level == 0
        self._has_children = has_children
        self._collapsed = collapsed
        m = self._layout.contentsMargins()
        left = ROW_LEFT_PAD + level * CHILD_INDENT
        if m.left() != left:
            self._layout.setContentsMargins(left, m.top(), m.right(), m.bottom())
        self._apply_label_weight()
        self.chev.set_expanded(not self._collapsed)
        self.chev.setVisible(self._has_children and not self._locked)
        self._sync_plus()
        # 缩进、箭头、加号都会改变文字可用宽度,必须重新按宽度算一次行高:
        # 否则"刚变成父项"那一下箭头挤掉 26px,长文本会被裁掉最后一行。
        self._schedule_fit_height()
        self.update()

    def set_level(self, level):
        """拖拽时实时预览缩进层级,其余树状态保持不变。"""
        self.set_tree_state(level, self._has_children, self._collapsed)

    def _sync_plus(self):
        """行尾加号:子项行没有下一层,锁定态不可编辑,这两种情况都不占位。"""
        available = self._level == 0 and not self._locked
        self.plus.set_available(available)
        self.plus.set_active(available and self._hovered)

    def _apply_label_weight(self):
        font = QFont(self._font_family)
        font.setPixelSize(self._font_size)
        if self._has_children:
            font.setWeight(QFont.DemiBold)
        self.label.setFont(font)
        if self.edit is not None:
            self.edit.setFont(font)

    # ---- 分隔线 + 悬停 ----
    def _highlight_rect(self):
        """悬停/拖拽底框:子项跟着内容一起缩进,上下贴齐行边界不留缝隙。"""
        left = 4 + self._level * CHILD_INDENT
        return self.rect().adjusted(left, 0, -4, 0)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self._hovered and self.stack.currentIndex() == self._LABEL_PAGE
        if self._level > 0:
            # 子项左侧竖向引导线:用 0.5 像素对齐保证 1px 细线不发虚
            x = int(round(self._layout.contentsMargins().left() - CHILD_INDENT / 2))
            bottom = self.height() - 1 if self._show_separator else self.height() - 3
            p.setPen(QPen(self._guide_color, 1))
            p.drawLine(QPointF(x + 0.5, 2), QPointF(x + 0.5, bottom))
        base_rect = QRectF(self._highlight_rect())
        rect = base_rect.adjusted(0.5, 0.5, -0.5, -0.5)
        if self._dragging:
            fill = QColor(
                self._drag_color.red(), self._drag_color.green(),
                self._drag_color.blue(), 44,
            )
            p.setPen(QPen(self._drag_color, 1.2))
            p.setBrush(fill)
            p.drawRoundedRect(rect, 8, 8)
        elif self._editing:
            fill = QColor(
                self._accent_color.red(), self._accent_color.green(),
                self._accent_color.blue(), 22,
            )
            border = QColor(
                self._accent_color.red(), self._accent_color.green(),
                self._accent_color.blue(), 95,
            )
            p.setPen(QPen(border, 1))
            p.setBrush(fill)
            p.drawRoundedRect(rect, 8, 8)
        elif active:
            p.setPen(Qt.NoPen)
            p.setBrush(self._hover_color)
            # 顶边画在 y=0:正好贴在上一行分隔线像素下沿,中间不露出底缝
            p.drawRoundedRect(base_rect, 8, 8)
        # 分隔线画在每组最后一个可见行底部;悬停/拖拽/编辑行不画,
        # 免得线穿过圆角高亮底框。
        if self._show_separator and not (active or self._editing or self._dragging):
            p.setPen(QPen(self._sep_color, 1))
            y = self.height() - 0.5
            p.drawLine(
                QPointF(self._separator_left(), y),
                QPointF(self.width() - 12, y),
            )
        p.end()

    def _separator_left(self):
        """分隔线跟随顶层文本区域(末位子项上与父项左端对齐),圆点隐藏后自动左移。"""
        left = self.stack.geometry().left()
        return left - CHILD_INDENT if self._level == 1 else left

    def enterEvent(self, event):
        self._hovered = True
        self._sync_plus()
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        # 只按 Qt 的 Enter/Leave 判悬停:光标移到圆点/箭头/加号这些子控件上时,
        # Qt 不会给整行发 Leave,所以这里可以放心无条件清掉。
        # (曾经在这里用 QCursor.pos() 做二次判断——鼠标贴着行边界缓慢移动时,
        #  取到的位置往往还在旧行里,Leave 被吞掉,结果一路划过去每行都亮着。)
        self._hovered = False
        self._sync_plus()
        self.update()
        super().leaveEvent(event)

    # ---- 主题 ----
    def set_theme(self, theme: Theme):
        self._sep_color = theme.sep_color
        self._hover_color = theme.highlight_color
        self._guide_color = QColor(
            theme.icon_color.red(), theme.icon_color.green(),
            theme.icon_color.blue(), 34,
        )
        self._accent_color = theme.accent_color
        self._drag_color = QColor(
            theme.accent_color.red(), theme.accent_color.green(),
            theme.accent_color.blue(), 120,
        )
        self._text_color = theme.text_color
        pal = self.label.palette()
        pal.setColor(
            QPalette.Highlight,
            QColor(
                theme.accent_color.red(), theme.accent_color.green(),
                theme.accent_color.blue(), 115,
            ),
        )
        pal.setColor(QPalette.HighlightedText, theme.text_color)
        self.label.setPalette(pal)
        self._font_family = theme.font_family
        self._font_size = theme.font_size
        self.dot.set_theme(theme)
        self.chev.set_theme(theme)
        self.plus.set_theme(theme)
        self.grip.set_theme(theme)
        self._apply_label_weight()
        self._schedule_fit_height()
        self.update()

    # ---- 编辑 ----
    def _ensure_edit(self):
        """懒创建编辑框:首次进入编辑才实例化。

        大量任务行通常只有少数会被编辑,平时不背重量级的
        QPlainTextEdit(含独立文档模型),显著降低内存占用。
        """
        if self.edit is not None:
            return self.edit
        edit = QPlainTextEdit(self.task.text)
        edit.setObjectName("taskEdit")
        edit.setFrameShape(QFrame.NoFrame)
        edit.document().setDocumentMargin(0.0)
        edit.setPlaceholderText(t("task.edit_placeholder"))
        edit.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        edit.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        edit.setMinimumWidth(0)
        edit.setCursor(QCursor(Qt.IBeamCursor))
        edit.setFixedHeight(edit.fontMetrics().lineSpacing() + 14)
        edit.installEventFilter(self)
        # QPlainTextEdit 的 viewport 收到 ContextMenu 会在 C++ 内部直接调 contextMenuEvent,
        # 不经过 edit 的事件过滤器,因此 viewport 也要拦截右键
        edit.viewport().installEventFilter(self)
        edit.textChanged.connect(self._fit_edit_height)
        self.stack.addWidget(edit)
        self.edit = edit
        self._apply_label_weight()  # 父项编辑时保持同样的加粗观感
        return edit

    def _can_edit(self):
        """能否进入编辑:未锁定;隐私模式下只允许输入尚未写过内容的新任务。

        已有任务在掩码态打开编辑框会直接露出明文(双击掩码/右键编辑),必须拦住;
        新建的空白任务没有旧内容可泄露,仍允许边输边看编辑框(提交后 label 变掩码)。
        """
        if self._locked:
            return False
        if self._text_hidden and self.task.text.strip():
            return False
        return True

    def start_edit(self):
        """进入编辑态(右键菜单/新建任务/测试均调用)。"""
        if not self._can_edit():
            return
        if self._dragging:
            self._finish_drag_gesture()
        else:
            self._cancel_drag_gesture()
        self._ensure_edit()
        self.label.setSelection(0, 0)
        self._reset_edit_scroll_pending = True
        self._editing = True
        self.stack.setCurrentIndex(self._EDIT_PAGE)
        self.edit.setPlainText(self.task.text)
        self.edit.setFocus()
        self.edit.moveCursor(QTextCursor.End)
        self._fit_edit_height()
        self._schedule_fit_height()
        self.update()

    def focus_edit(self):
        """兼容旧调用。"""
        self.start_edit()

    def _on_editing_finished(self):
        if self.stack.currentIndex() != self._EDIT_PAGE:
            return
        text = self.edit.toPlainText().strip()
        if text == "":
            self._exit_edit()
            self.delete_requested.emit(self.task.id)
        elif text != self.task.text:
            self.task.text = text
            self.label.setText(self._display_text())
            self._exit_edit()
            self.text_changed.emit(self.task.id, text)
        else:
            self._exit_edit()

    def _exit_edit(self):
        self._reset_edit_scroll_pending = False
        self._edit_menu_open = False
        self._editing = False
        # QStackedLayout 先隐藏旧页再更新索引:隐藏触发的 FocusOut 进来时
        # currentIndex 仍是编辑页,不加守卫会把 Escape 取消误判成失焦保存。
        self._ignore_focus_out = True
        try:
            self.stack.setCurrentIndex(self._LABEL_PAGE)
        finally:
            self._ignore_focus_out = False
        self.stack.setMinimumHeight(0)
        self.stack.setMaximumHeight(16777215)
        self.setMinimumHeight(0)
        self.setMaximumHeight(16777215)
        self._fit_label_height()
        self._schedule_fit_height()
        self.update()

    def _side_space(self):
        """手柄/圆点/折叠箭头/加号占用的横向空间;隐藏后布局不再为它们留位。

        用状态位而非 isVisible() 判断:窗口还没显示时子控件的 isVisible()
        一律为 False,会让行高算少、文本被裁。
        """
        if self._locked:
            return 0
        space = self.grip.width() + self._layout.spacing()
        space += self.dot.width() + self._layout.spacing()
        if self._has_children:
            space += self.chev.width() + self._layout.spacing()
        if self._level == 0:
            space += self.plus.width() + self._layout.spacing()
        return space

    def _fit_label_height(self):
        """展示态按当前宽度换行，避免缩窄窗口时裁掉任务文本。"""
        m = self._layout.contentsMargins()
        w = self.width() - m.left() - m.right() - self._side_space()
        text_width = max(w, 40)
        # 重置高度约束(setFixedHeight 会污染 heightForWidth 的返回值!)
        self.label.setMinimumHeight(0)
        self.label.setMaximumHeight(16777215)
        label_h = max(
            self.label.heightForWidth(text_width),
            self.label.fontMetrics().lineSpacing() + 4,
        )
        row_h = max(label_h, self.dot.height()) + m.top() + m.bottom()
        self.label.setFixedHeight(label_h)
        self.stack.setFixedHeight(label_h)
        self.setFixedHeight(row_h)
        self.updateGeometry()

    def _fit_edit_height(self):
        """编辑框按当前宽度自动换行;首行位置与 label 精确对齐,进出编辑不跳字。

        编辑框 QSS 无边框无内边距、documentMargin 为 0,因此文字左上角 =
        edit 左上角 + viewportMargin;顶部留白取 2px(与 label 垂直居中首行偏移一致)。
        换行宽度优先取编辑态真实 viewport 宽度。QPlainTextEdit 的滚动条 pageStep
        按「viewport 高度整除以内部有效行高(约 lineSpacing+1)」计算,因此 viewport
        净高必须给到 视觉行数*(lineSpacing+2)+4 并固定上下 viewportMargin(2+4=6),
        才能保证 visual lines 都装得下、verticalScrollBar().maximum() 恒为 0。
        """
        line_h = self.edit.fontMetrics().lineSpacing()
        m = self._layout.contentsMargins()
        w = self.width() - m.left() - m.right() - self._side_space()
        vw = self.edit.viewport().width()
        if self.stack.currentIndex() == self._EDIT_PAGE and vw >= 40:
            text_width = vw
        else:
            text_width = max(w, 40)
        n_lines = self._wrapped_line_count(text_width)
        top_pad, bottom_pad = 2, 4
        vp_h = max(n_lines * (line_h + 2) + 4, line_h + 14)
        new_h = vp_h + top_pad + bottom_pad
        self.edit.setViewportMargins(0, top_pad, 0, bottom_pad)
        self.edit.setMinimumHeight(new_h)
        self.edit.setMaximumHeight(new_h)
        self.stack.setMinimumHeight(new_h)
        self.stack.setMaximumHeight(new_h)
        row_h = max(new_h, self.dot.height()) + m.top() + m.bottom()
        self.setFixedHeight(row_h)
        self.updateGeometry()

    def _wrapped_line_count(self, text_width):
        """按编辑器实际字体与任意断行规则统计全部视觉行数。"""
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        count = 0
        for block_text in self.edit.toPlainText().split("\n"):
            layout = QTextLayout(block_text or " ", self.edit.font())
            layout.setTextOption(option)
            layout.beginLayout()
            while True:
                line = layout.createLine()
                if not line.isValid():
                    break
                line.setLineWidth(text_width)
                count += 1
            layout.endLayout()
        return max(1, count)

    def _wrapped_text_height(self, text_width):
        """按编辑器实际字体和换行规则计算所有可视文本行高度。"""
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        line_h = self.edit.fontMetrics().lineSpacing()
        total = 0
        for block_text in self.edit.toPlainText().split("\n"):
            layout = QTextLayout(block_text or " ", self.edit.font())
            layout.setTextOption(option)
            layout.beginLayout()
            while True:
                line = layout.createLine()
                if not line.isValid():
                    break
                line.setLineWidth(text_width)
                total += max(line_h, int(line.height() + 0.999))
            layout.endLayout()
        return max(total, line_h)

    def _schedule_fit_height(self):
        if self._fit_pending:
            return
        self._fit_pending = True
        QTimer.singleShot(0, self._run_scheduled_fit)

    def _run_scheduled_fit(self):
        self._fit_pending = False
        self.fit_height_now()

    def fit_height_now(self):
        """按当前真实行宽立即重算并应用本行行高(展示态与编辑态自适应)。"""
        if self.stack.currentIndex() == self._EDIT_PAGE:
            self._fit_edit_height()
            if self._reset_edit_scroll_pending:
                self.edit.verticalScrollBar().setValue(0)
                self._reset_edit_scroll_pending = False
        else:
            self._fit_label_height()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._schedule_fit_height()

    # ---- 拖拽(只从左侧 GripButton 发起;行背景只做中性承接,不排序也不拖窗口)----
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            # 消费掉行背景左键按下,避免冒泡到主窗口变成拖动整个窗口
            event.accept()
            return
        super().mousePressEvent(event)

    def _grip_press(self, global_pos):
        if self._locked:
            return
        self._press_global_pos = QPoint(global_pos)

    def _grip_move(self, global_pos, left_down):
        if not left_down:
            # 左键已松开但没收到 release(如外部程序抢鼠标)的兜底
            self._finish_drag_gesture()
            return
        if self._press_global_pos is None and not self._dragging:
            return
        if not self._dragging:
            if (global_pos - self._press_global_pos).manhattanLength() > (
                QApplication.startDragDistance()
            ):
                self._activate_drag(global_pos)
        if self._dragging:
            self.drag_moved.emit(self.task.id, global_pos)

    def event(self, event):
        if event.type() in (QEvent.UngrabMouse, QEvent.WindowDeactivate):
            if self._press_global_pos is not None or self._dragging:
                self._finish_drag_gesture()
        return super().event(event)

    def hideEvent(self, event):
        if self._press_global_pos is not None or self._dragging:
            self._finish_drag_gesture()
        super().hideEvent(event)

    def _on_label_selection_changed(self):
        if self.label.hasSelectedText() and self.stack.currentIndex() == self._LABEL_PAGE:
            self.text_selected.emit(self.task.id)

    def copy_text(self):
        """复制选中文字(去掉断行零宽空格);无选中时复制整行任务文本。隐私模式只复制掩码。"""
        text = ""
        if self.stack.currentIndex() == self._EDIT_PAGE and self.edit is not None:
            text = self.edit.textCursor().selectedText().replace("\u2029", "\n")
        elif self.label.hasSelectedText():
            text = self.label.selectedText().replace(ZWSP, "").replace("\u2029", "\n")
        if not text:
            text = TEXT_MASK if self._text_hidden else (self.task.text or "")
        if not text:
            return False
        QApplication.clipboard().setText(text)
        return True

    def eventFilter(self, obj, event):
        if obj is self.label:
            et = event.type()
            if et == QEvent.MouseButtonDblClick and event.button() == Qt.LeftButton:
                if self._can_edit():
                    self.start_edit()
                    return True
                return False
            if et == QEvent.ContextMenu:
                # QLabel 自带右键菜单直接复制内部文本,会带上断行用的零宽空格;
                # 拦截后走我们自己的菜单,复制内容干净且样式统一。
                self.contextMenuEvent(event)
                return True
            if et == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                # 让 label 拿到键盘焦点以便 Ctrl+C,但绝不吞掉鼠标按下/移动/松开,
                # 否则 QLabel 的原生框选会被打断(这也是旧版光标卡箭头、选不中字的根源)。
                self.label.setFocus(Qt.MouseFocusReason)
                return False
            if et == QEvent.KeyPress and event.matches(QKeySequence.Copy):
                if self.label.hasSelectedText():
                    self.copy_text()
                return True
        edit = getattr(self, "edit", None)
        if edit is not None and (obj is edit or obj is edit.viewport()):
            if event.type() == QEvent.ContextMenu:
                self._show_edit_context_menu(event.globalPos())
                return True
        if obj is edit:
            if event.type() == QEvent.FocusOut:
                if self._edit_menu_open and event.reason() == Qt.PopupFocusReason:
                    # 自己的右键菜单抢焦点只是暂时的,菜单关闭时会把焦点还给 edit
                    return False
                if not self._ignore_focus_out:
                    self._on_editing_finished()
                return False
            if event.type() == QEvent.KeyPress:
                if event.key() in (Qt.Key_Enter, Qt.Key_Return):
                    if event.modifiers() & Qt.ShiftModifier:
                        return False
                    self._on_editing_finished()
                    return True
                if event.key() == Qt.Key_Escape:
                    # 取消编辑、不保存未提交的改动;新建的空任务取消后不留空白行
                    self._exit_edit()
                    if not self.task.text.strip():
                        self.delete_requested.emit(self.task.id)
                    return True
        return super().eventFilter(obj, event)

    def _activate_drag(self, global_pos):
        if self._press_global_pos is None or self._locked or self._dragging:
            return
        self._dragging = True
        # 用应用级 override 光标:拖动过程中无论移到文字、缝隙、别的行还是窗口外,
        # 都稳定显示握拳,不会半路变回 IBeam 或箭头。
        self._set_drag_cursor(True)
        self.update()
        self.drag_started.emit(self.task.id, global_pos)

    def _set_drag_cursor(self, active):
        if active and not self._drag_cursor_override:
            QApplication.setOverrideCursor(QCursor(Qt.ClosedHandCursor))
            self._drag_cursor_override = True
        elif not active and self._drag_cursor_override:
            QApplication.restoreOverrideCursor()
            self._drag_cursor_override = False

    def _cancel_drag_gesture(self):
        self._press_global_pos = None
        self._set_drag_cursor(False)

    def _finish_drag_gesture(self):
        was_dragging = self._dragging
        self._dragging = False
        self._cancel_drag_gesture()
        self.update()
        if was_dragging:
            self.drag_finished.emit(self.task.id)

    def _show_edit_context_menu(self, global_pos):
        """编辑态右键:弹编辑框标准菜单,期间不退出编辑,关闭后把焦点还给编辑框。

        QPlainTextEdit 自带的右键菜单由 C++ 内部 exec,弹菜单激活弹出窗口会让 edit
        收到 FocusOut(PopupFocusReason)。若照旧按失焦处理提交退出,edit 被隐藏,
        菜单却还浮在屏幕上;菜单关掉后焦点落不到已隐藏的 edit,还会出现改别的行时
        edit 收不到 FocusOut 而卡在编辑态的问题。这里自己接管 exec,只放行这次菜单
        引起的临时焦点离开,并在 aboutToHide 时显式把焦点还给仍在编辑的 edit。
        """
        if (
            self._locked
            or self._edit_menu_open
            or self.edit is None
            or self.stack.currentIndex() != self._EDIT_PAGE
        ):
            return
        menu = self.edit.createStandardContextMenu()
        if menu is None:
            return
        menu.setAttribute(Qt.WA_DeleteOnClose)
        menu.aboutToHide.connect(self._restore_focus_after_edit_menu)
        self._edit_menu_open = True
        try:
            menu.exec(global_pos)
        finally:
            # 只动 Python 属性:若嵌套事件循环里本行被外部删除,menu C++ 对象已随父对象析构
            self._edit_menu_open = False

    def _restore_focus_after_edit_menu(self):
        if (
            self._edit_menu_open
            and not self._locked
            and self.stack.currentIndex() == self._EDIT_PAGE
        ):
            self.edit.setFocus(Qt.PopupFocusReason)

    # ---- 右键菜单(仅展示态;编辑态在 eventFilter 里弹编辑框标准菜单)----
    def contextMenuEvent(self, event):
        if self._locked:
            event.ignore()
            return
        if self.stack.currentIndex() == self._EDIT_PAGE:
            event.ignore()
            return
        menu = QMenu(self)
        act_edit = menu.addAction(t("task.edit")) if self._can_edit() else None
        act_copy = menu.addAction(t("task.copy"))
        act_collapse = None
        if self._has_children:
            act_collapse = menu.addAction(
                t("task.expand") if self._collapsed else t("task.collapse")
            )
        act_unparent = None
        if self.task.parent_id:
            act_unparent = menu.addAction(t("task.unparent"))
        menu.addSeparator()
        act_del = menu.addAction(t("task.delete"))
        chosen = menu.exec(event.globalPos())
        if act_edit is not None and chosen is act_edit:
            self.start_edit()
        elif chosen is act_copy:
            self.copy_text()
        elif act_collapse is not None and chosen is act_collapse:
            self.collapse_toggled.emit(self.task.id)
        elif act_unparent is not None and chosen is act_unparent:
            self.unparent_requested.emit(self.task.id)
        elif chosen is act_del:
            self.delete_requested.emit(self.task.id)
        event.accept()

    # ---- 锁定 ----
    def set_locked(self, locked):
        if locked and self._dragging:
            self._finish_drag_gesture()
        else:
            self._cancel_drag_gesture()
        self._locked = locked
        self.dot.setVisible(not locked)
        self.grip.setVisible(not locked)
        self.chev.setVisible(self._has_children and not locked)
        self._sync_plus()
        self.setCursor(QCursor(Qt.ArrowCursor))
        # 锁定态也保留 IBeam:文字仍然可以选中复制,只是双击不进入编辑
        self.label.setCursor(QCursor(Qt.IBeamCursor))
        if locked and self.stack.currentIndex() == self._EDIT_PAGE:
            self._on_editing_finished()  # 提交而非丢弃已输入的文本
        self._schedule_fit_height()  # 圆点显隐后重算文本宽度与行高
        self.update()
