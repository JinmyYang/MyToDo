"""单实例锁与唤醒通道测试:第二个进程既要被挡住,又要能叫出第一个。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

import pytest
from PySide6.QtCore import QSysInfo
from PySide6.QtWidgets import QApplication

from sticky_tasks.single_instance import InstanceChannel, SingleInstance


@pytest.fixture
def app():
    return QApplication.instance() or QApplication(sys.argv)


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

    second = InstanceChannel(tmp_path)
    assert second.notify_existing() is True
    for _ in range(50):
        app.processEvents()
    assert hits == [1]