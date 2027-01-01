"""MyToDo 桌面任务便签 —— 入口。

运行:python main.py
用户数据位于 %APPDATA%\\MyToDo(旧便携版 .sticky_tasks 的数据首次启动时自动迁入)。
启动后直接显示主窗口,托盘图标常驻;再次运行程序不会开第二个实例,
而是把已有窗口叫出来;加 --tray 启动则只留托盘图标(常驻后台时用),
--show 强制显示窗口。
"""

import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, QtMsgType, QTranslator, qInstallMessageHandler
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from sticky_tasks import APP_NAME
from sticky_tasks import auto_start
from sticky_tasks.app_paths import DATA_DIR, SETTINGS_FILE, TASKS_FILE, software_dir
from sticky_tasks.app_settings import AppSettings
from sticky_tasks import dialogs
from sticky_tasks.i18n import set_language, t
from sticky_tasks.main_window import MainWindow
from sticky_tasks.single_instance import InstanceChannel, SingleInstance
from sticky_tasks.task_store import TaskStore
from sticky_tasks.tray import TrayManager
from sticky_tasks.ui_chrome import ensure_app_chrome


def _icon_file() -> "Path":
    """图标路径:源码态在软件目录 assets/;打包态 PyInstaller 会放进 _internal。"""
    candidate = software_dir() / "assets" / "icon.ico"
    if candidate.exists():
        return candidate
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidate = Path(meipass) / "assets" / "icon.ico"
    return candidate


ICON_FILE = _icon_file()
CRASH_LOG = DATA_DIR / "crash.log"
MAX_CRASH_LOG_BYTES = 256 * 1024
STARTUP_LOG = DATA_DIR / "startup.log"
MAX_STARTUP_LOG_BYTES = 64 * 1024


def _log(message: str) -> None:
    """记录启动路径上的关键判断。

    "启动后什么也看不见"这类问题(单实例锁、托盘可用性)没有日志
    只能靠猜,留一份几十行的短日志成本很低。
    """
    try:
        if STARTUP_LOG.exists() and STARTUP_LOG.stat().st_size > MAX_STARTUP_LOG_BYTES:
            STARTUP_LOG.unlink()
        with STARTUP_LOG.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except OSError:
        pass


def _handle_exception(exc_type, exc_value, exc_tb):
    """全局崩溃兜底:堆栈追加写入 crash.log,并给用户一个提示。"""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # 超过体积上限时只保留后半部分,避免无限增长
        if CRASH_LOG.exists() and CRASH_LOG.stat().st_size > MAX_CRASH_LOG_BYTES:
            old = CRASH_LOG.read_text(encoding="utf-8", errors="replace")
            CRASH_LOG.write_text(old[len(old) // 2:], encoding="utf-8")
        with CRASH_LOG.open("a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now().isoformat()} =====\n")
            f.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
    except OSError:
        pass
    dialogs.critical(
        None, APP_NAME, t("app.crash"),
    )
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def _qt_message_handler(mode, context, message):
    """把 Qt 的告警写进 startup.log。

    Windows 上托盘图标注册失败时 Qt 只往 stderr 打一行警告,而
    pythonw.exe 没有 stderr——不接管就只能看到"图标没出现"。
    """
    if mode in (
        QtMsgType.QtWarningMsg,
        QtMsgType.QtCriticalMsg,
        QtMsgType.QtFatalMsg,
    ):
        _log(f"qt: {message}")


def _install_qt_translator(app: QApplication, lang: str) -> None:
    """中文界面加载 Qt 自带 qtbase_zh_CN 翻译包。

    颜色选择器(非原生对话框)、QMessageBox 标准 Yes/No 按钮、进度框 Cancel
    都是 Qt 内置控件自带的英文串,装上官方翻译包后才能显示中文。
    """
    if lang != "zh":
        return
    tr = QTranslator(app)
    candidates = []
    try:
        from PySide6.QtCore import QLibraryInfo

        candidates.append(str(QLibraryInfo.path(QLibraryInfo.TranslationsPath)))
    except Exception:
        pass
    try:
        import PySide6

        candidates.append(str(Path(PySide6.__file__).resolve().parent / "translations"))
    except Exception:
        pass
    for directory in candidates:
        if tr.load("qtbase_zh_CN", directory):
            app.installTranslator(tr)
            app._mytodo_qt_translator = tr  # 必须持有引用,防止被 GC 卸载
            return


def _install_shell(window, force_show, first_run, attempts=0):
    """装上托盘后才决定是否摘掉任务栏按钮。

    顺序不可颠倒:按钮摘了、托盘又没装上,窗口就再也没有入口
    (既没有任务栏按钮,也没有托盘图标)。但正常启动(force_show)
    也不能干等托盘:先亮出窗口保留任务栏按钮,后台再补装托盘;
    只有 --tray 静默启动才安心在后台等 shell 就绪。
    """
    if QSystemTrayIcon.isSystemTrayAvailable():
        attached_now = window.tray is None
        if attached_now:
            window.attach_tray(TrayManager(window, QIcon(str(ICON_FILE))))
            _log(f"tray attached (attempt {attempts})")
        if force_show:
            if not window.isVisible():
                window.show()
        elif first_run and attached_now:
            # --tray 静默启动且是首次运行:给一次气泡说明图标在哪
            window.tray.notify(APP_NAME, t("tray.first_run_hint"))
        return
    if force_show and not window.isVisible():
        # 用户点了图标要窗口,先让窗口出现(此时还没摘任务栏按钮)
        window.show()
    if attempts < 15:  # 登录初期 shell 可能还没就绪,最多等约 30 秒
        QTimer.singleShot(
            2000,
            lambda: _install_shell(window, force_show, first_run, attempts + 1),
        )
        return
    _log(f"tray never available after {attempts} attempts, showing window")
    window.show()  # 完全没有托盘可用:退回带任务栏按钮的普通窗口,保证可达


def main():
    sys.excepthook = _handle_exception
    qInstallMessageHandler(_qt_message_handler)
    _log(f"start argv={sys.argv[1:]} frozen={bool(getattr(sys, 'frozen', False))}")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    # 主窗口可能始终不显示,生命周期由显式退出路径决定
    app.setQuitOnLastWindowClosed(False)
    ensure_app_chrome(app)
    # 界面语言在构建任何窗口前确定(改语言后重启生效)
    boot_settings = AppSettings.load(SETTINGS_FILE)
    set_language(boot_settings.language)
    _install_qt_translator(app, boot_settings.language)
    if ICON_FILE.exists():
        app.setWindowIcon(QIcon(str(ICON_FILE)))
    # 自启开着就顺手把启动命令里的路径改对(用户换过安装目录也能自愈)
    auto_start.heal_path()

    # 双击即见窗口;--tray 只留托盘(常驻后台),--show 强制显示
    # (语言切换重启、安装后首启都会带 --show)
    force_show = "--show" in sys.argv or "--tray" not in sys.argv
    first_run = not SETTINGS_FILE.exists()  # 配置在首次退出时才落盘

    # 单实例保护:测试环境可设 STICKY_SKIP_SINGLE_INSTANCE=1 跳过;
    # --restarting 为自动重启的新进程,等待旧进程释放锁而不是立即报错
    guard = None
    data_writable = True
    channel = InstanceChannel(DATA_DIR)
    # 唤醒信号可能在主窗口建成之前就到了(通道先于窗口开始监听),
    # 先记一笔,等窗口建好再补一次显示
    pending_wake = []

    def _remember_early_wake():
        pending_wake.append(1)

    channel.show_requested.connect(_remember_early_wake)
    if not os.environ.get("STICKY_SKIP_SINGLE_INSTANCE"):
        guard = SingleInstance(DATA_DIR)
        wait_ms = 5000 if "--restarting" in sys.argv else 0
        if guard.try_acquire(wait_ms):
            _log("lock acquired")
        elif channel.notify_existing():
            # 已有实例:把它的窗口唤起来就退出,这是正常的"再次打开"
            _log("woke existing instance")
            return
        elif not guard.exists():
            # 锁文件根本没被创建出来:目录不可写(受限环境/权限),
            # 这跟"已有实例"是两回事,误报会把用户彻底挡在门外
            data_writable = False
            _log("data dir not writable, running without single-instance guard")
        elif guard.take_over():
            # 唤不动的锁只可能是残留(崩溃 / PID 复用 / 旧版本实例),
            # 卡在这里弹窗会让用户彻底打不开程序
            _log("stale lock removed, took over")
        else:
            # 唤不动又清不掉:确实有个活进程占着锁却没在监听。
            # 死锁在这里等于软件打不开,交给用户决定。
            _log(f"lock blocked by {guard.holder_info()}")
            if dialogs.choice(
                None,
                APP_NAME,
                t("app.running", name=APP_NAME),
                accept_text=t("app.start_anyway"),
                reject_text=t("main.menu_quit"),
            ):
                _log("user chose to start anyway (single instance bypassed)")
            else:
                return
        if not channel.host():
            _log("wake channel listen failed")
    store = TaskStore(TASKS_FILE)
    window = MainWindow(store, settings_path=SETTINGS_FILE)
    # 窗口已就绪:摘掉临时监听再接 window.wake,避免每次唤醒都往 pending_wake 里堆
    channel.show_requested.disconnect(_remember_early_wake)
    channel.show_requested.connect(window.wake)
    if pending_wake:
        pending_wake.clear()
        window.wake()
    _install_shell(window, force_show, first_run)
    if not data_writable:
        # 目录不可写时任务改动会在保存时全部丢失,必须让用户当场知道
        def _warn_readonly():
            window.wake()
            dialogs.warning(
                window, APP_NAME, t("app.data_readonly", path=str(DATA_DIR)),
            )

        QTimer.singleShot(0, _warn_readonly)
    if store.load_warning:
        # 数据异常必须让用户看见,不能被"静默启动"吞掉
        def _warn_load_failure():
            window.wake()
            dialogs.warning(
                window, t("app.data_warning"), store.load_warning,
            )

        QTimer.singleShot(0, _warn_load_failure)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
