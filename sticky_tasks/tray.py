"""系统托盘:常驻图标与菜单。

主窗口不再出现在任务栏,托盘是用户唯一的常规入口,
所以菜单必须覆盖"显示/隐藏"和"退出"。
"""

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import APP_NAME
from .i18n import t
from .ui_chrome import dark_menu_qss


class TrayManager:
    """托盘图标 + 上下文菜单;显示/隐藏与退出都转交给主窗口处理。"""

    def __init__(self, window, icon: QIcon):
        self.window = window
        self.tray = QSystemTrayIcon(window)
        self.tray.setIcon(icon)
        self.tray.setToolTip(APP_NAME)

        # 必须留成员引用:setContextMenu 不接管 QMenu 的所有权,
        # 用局部变量会被 Python 回收,表现是右键无反应且不报错。
        self.menu = QMenu()
        self.menu.setStyleSheet(dark_menu_qss())
        self.menu.addAction(t("tray.toggle"), self.toggle)
        self.menu.addAction(t("main.settings_tooltip"), window.open_settings)
        self.menu.addSeparator()
        self.menu.addAction(t("main.menu_quit"), window.request_quit)
        self.tray.setContextMenu(self.menu)

        # 左键单击直接切换:图标收进溢出区后,只留右键不够直观
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.toggle()

    def toggle(self):
        # 最小化窗口的 isVisible() 仍为 True,不能当成"已展开"去隐藏它
        if self.window.isVisible() and not self.window.isMinimized():
            self.window.hide()
        else:
            self.window.wake()

    def notify(self, title, message, msecs=6000):
        """一次性提示(首次运行说明图标在哪)。

        系统通知可能被专注助手吞掉,这里只做尽力而为,失败不影响启动。
        """
        self.tray.showMessage(title, message, QSystemTrayIcon.Information, msecs)

    def hide(self):
        """退出前调用,避免 Windows 留下"幽灵图标"。"""
        self.tray.hide()
