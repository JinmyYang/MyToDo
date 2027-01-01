"""单实例锁与唤醒通道测试:第二个进程既要被挡住,又要能叫出第一个。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

from pathlib import Path

import pytest
from PySide6.QtCore import QSysInfo
from PySide6.QtWidgets import QApplication

from sticky_tasks.single_instance import InstanceChannel, SingleInstance


@pytest.fixture
def app():
    return QApplication.instance() or QApplication(sys.argv)


def _notify_from_subprocess(app, tmp_path, attempts=4, wait_ms=400):
    """在独立子进程里调 notify_existing(与真实双开一致,不互相抢同进程 GIL)。"""
    import subprocess
    import time

    root = Path(__file__).resolve().parent.parent
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from PySide6.QtCore import QCoreApplication\n"
        "from sticky_tasks.single_instance import InstanceChannel\n"
        "app = QCoreApplication(sys.argv)\n"
        f"ok = InstanceChannel(Path(sys.argv[1])).notify_existing(attempts={int(attempts)}, wait_ms={int(wait_ms)})\n"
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
    return proc.returncode == 0


def _write_lock(path, pid, hostname):
    (path / "app.lock").write_text(
        f"{pid}\npython\n{hostname}\n{QSysInfo.bootUniqueId()}\n",
        encoding="utf-8",
    )


def test_second_instance_cannot_acquire(app, tmp_path):
    first = SingleInstance(tmp_path)
    assert first.try_acquire() is True

    second = SingleInstance(tmp_path)
    assert second.try_acquire() is False


def test_take_over_breaks_unverifiable_lock(app, tmp_path):
    """锁记录来自别的主机时 QLockFile 无法判断死活,必须能强清。

    这对应"PID 被别的 python 进程复用"等同等情况:文件没人持有,
    但 Qt 认定仍然有效,不让开就会让用户彻底打不开程序。
    """
    _write_lock(tmp_path, 2147483647, "ANOTHER-HOST")
    guard = SingleInstance(tmp_path)
    assert guard.try_acquire() is False  # 判定不了,先当作被占用
    assert guard.take_over() is True

    other = SingleInstance(tmp_path)
    assert other.try_acquire() is False  # 接管之后锁仍然有效


def test_exists_distinguishes_lock_from_write_failure(app, tmp_path):
    """tryLock 失败可能是"有人占着",也可能是"根本写不进去"。"""
    guard = SingleInstance(tmp_path)
    assert guard.exists() is False
    assert guard.try_acquire() is True
    assert guard.exists() is True


def test_holder_info_reports_recorded_owner(app, tmp_path):
    """卡住时要能说出是谁占着锁,否则用户只能猜。"""
    _write_lock(tmp_path, 4242, "ANOTHER-HOST")
    guard = SingleInstance(tmp_path)
    info = guard.holder_info()
    assert "4242" in info
    assert "python" in info


def test_notify_reports_missing_instance(app, tmp_path):
    channel = InstanceChannel(tmp_path)
    assert channel.notify_existing(attempts=1, wait_ms=200) is False


def test_notify_wakes_hosted_instance(app, tmp_path):
    first = InstanceChannel(tmp_path)
    hits = []
    first.show_requested.connect(lambda: hits.append(1))
    assert first.host() is True

    assert _notify_from_subprocess(app, tmp_path) is True
    for _ in range(50):
        app.processEvents()
    assert hits == [1]


def test_notify_rejects_pipe_without_event_loop(app, tmp_path):
    """管道还在监听但事件循环不处理连接(如退出卡在 aboutToQuit):不算唤醒成功。"""
    from PySide6.QtNetwork import QLocalServer

    name_owner = InstanceChannel(tmp_path)
    server = QLocalServer()
    QLocalServer.removeServer(name_owner._name)
    assert server.listen(name_owner._name) is True
    try:
        second = InstanceChannel(tmp_path)
        assert second.notify_existing(attempts=2, wait_ms=80) is False
        # 跨进程客户端同样不能误判(对应真实第二个实例)
        assert _notify_from_subprocess(app, tmp_path, attempts=1, wait_ms=150) is False
    finally:
        server.close()


def test_main_early_wake_bridged_once_without_leaking_listener(app, monkeypatch, tmp_path):
    """启动早期收到唤醒在窗口建成后补显示一次;之后每次唤醒只触发一次 window.wake。"""
    from types import SimpleNamespace

    import main as entry

    monkeypatch.setattr(entry, "DATA_DIR", tmp_path)
    monkeypatch.setattr(entry, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(entry, "TASKS_FILE", tmp_path / "tasks.json")
    monkeypatch.setattr(entry, "STARTUP_LOG", tmp_path / "startup.log")
    monkeypatch.setattr(entry, "ensure_app_chrome", lambda app: None)
    monkeypatch.setattr(entry, "_install_qt_translator", lambda app, lang: None)
    monkeypatch.setattr(entry, "_install_shell", lambda *args: None)
    monkeypatch.setattr(entry.auto_start, "heal_path", lambda: None)
    monkeypatch.setenv("STICKY_SKIP_SINGLE_INSTANCE", "1")

    channel = InstanceChannel(tmp_path)
    monkeypatch.setattr(entry, "InstanceChannel", lambda data_dir: channel)

    fake_app = SimpleNamespace(
        setApplicationName=lambda name: None,
        setQuitOnLastWindowClosed=lambda flag: None,
        setWindowIcon=lambda icon: None,
        exec=lambda: 0,
    )
    monkeypatch.setattr(entry, "QApplication", lambda argv: fake_app)
    monkeypatch.setattr(entry.sys, "exit", lambda code: None)

    windows = []

    class _FakeWindow:
        def __init__(self, store, settings_path):
            self.wake_calls = 0
            self.tray = None
            # 模拟窗口构建期间(事件循环尚未起来/刚起步)又来了一次唤醒
            channel.show_requested.emit()
            windows.append(self)

        def wake(self):
            self.wake_calls += 1

    monkeypatch.setattr(entry, "MainWindow", _FakeWindow)

    entry.main()

    assert len(windows) == 1
    win = windows[0]
    assert win.wake_calls == 1  # 窗口建成前的那次唤醒被合并补显示一次

    for _ in range(5):
        channel.show_requested.emit()
    app.processEvents()
    assert win.wake_calls == 6  # 之后每次唤醒恰好一次,临时监听已断开不再累积