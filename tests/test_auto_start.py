"""开机自启模块测试:真实读写注册表,但只碰本用例独占的临时键。"""

import sys
import uuid

import pytest

from sticky_tasks import auto_start

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="注册表仅在 Windows 上可用",
)

DISABLED_BLOB = bytes([0x03, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])


def _try_delete_key(path):
    import winreg

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
    except OSError:
        pass


@pytest.fixture
def sandbox_keys(monkeypatch):
    """把两个注册表路径换成本用例独占的临时键,结束后递归清理。"""
    import winreg

    suffix = uuid.uuid4().hex[:8]
    root = rf"Software\MyToDoTest\{suffix}"
    run_path = rf"{root}\Run"
    approved_path = rf"{root}\Approved"
    # 受管/沙箱环境会禁止子进程写 HKCU:跳过,不要误报成功能缺陷
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, root, 0, winreg.KEY_SET_VALUE,
        ):
            pass
    except OSError as exc:
        # 仅受管沙箱会命中:它按可执行文件路径拦截 HKCU 写入(工作区内
        # 的解释器被拒,工作区外同版本解释器正常)。普通终端里不会跳过。
        pytest.skip(
            "当前环境禁止写 HKCU(受管沙箱按 exe 路径拦截),"
            f"请在普通终端运行:{exc}",
        )
    monkeypatch.setattr(auto_start, "RUN_KEY", run_path)
    monkeypatch.setattr(auto_start, "APPROVED_KEY", approved_path)
    monkeypatch.setattr(auto_start, "supported", lambda: True)
    yield run_path, approved_path
    for path in (run_path, approved_path, root, r"Software\MyToDoTest"):
        _try_delete_key(path)


def test_command_is_quoted_and_points_at_entry():
    """不碰注册表的纯函数检查:命令带引号且指向真实入口。"""
    cmd = auto_start._command()
    assert cmd.startswith('"') and cmd.endswith('"')
    if getattr(sys, "frozen", False):
        assert cmd.strip('"').endswith("MyToDo.exe")
    else:
        # 源码态指向 pythonw + main.py:既能验证,又不弹控制台黑窗
        runner = auto_start._runner()
        assert str(runner) in cmd
        assert "main.py" in cmd
        assert runner.name == "pythonw.exe" or not runner.with_name(
            "pythonw.exe",
        ).exists()


def test_supported_on_windows():
    """源码运行也要能验证自启,不能只在打包态可用。"""
    assert auto_start.supported() is (sys.platform == "win32")


def _write_approved(approved_path, data):
    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, approved_path, 0, winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(
            key, auto_start.APP_KEY_NAME, 0, winreg.REG_BINARY, data,
        )


def test_enable_writes_quoted_exe_path(sandbox_keys):
    import winreg

    run_path, _ = sandbox_keys
    assert auto_start.set_enabled(True) is True
    assert auto_start.is_enabled() is True

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_path) as key:
        value, kind = winreg.QueryValueEx(key, auto_start.APP_KEY_NAME)
    assert kind == winreg.REG_SZ
    assert value == auto_start._command()
    assert value.startswith('"') and value.endswith('"')
    if getattr(sys, "frozen", False):
        assert value.endswith('MyToDo.exe"')
    else:
        # 源码态指向 pythonw + main.py:既无黑窗,也能直接验证
        assert "main.py" in value


def test_disable_removes_value_and_is_idempotent(sandbox_keys):
    assert auto_start.set_enabled(True) is True
    assert auto_start.set_enabled(False) is True
    assert auto_start.is_enabled() is False
    # 重复关闭不能因为"值不存在"而报错
    assert auto_start.set_enabled(False) is True


def test_system_disabled_flag_overrides_run_value(sandbox_keys):
    """任务管理器禁用只写 StartupApproved,不删 Run 值。"""
    auto_start.set_enabled(True)
    _write_approved(sandbox_keys[1], DISABLED_BLOB)

    assert auto_start.blocked_by_system() is True
    assert auto_start.is_enabled() is False


def test_enable_clears_stale_system_block(sandbox_keys):
    auto_start.set_enabled(True)
    _write_approved(sandbox_keys[1], DISABLED_BLOB)
    assert auto_start.is_enabled() is False

    assert auto_start.set_enabled(True) is True
    assert auto_start.blocked_by_system() is False
    assert auto_start.is_enabled() is True


def test_heal_path_rewrites_stale_command(sandbox_keys):
    import winreg

    run_path, _ = sandbox_keys
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, run_path, 0, winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(
            key, auto_start.APP_KEY_NAME, 0, winreg.REG_SZ,
            r'"C:\moved\MyToDo.exe"',
        )

    auto_start.heal_path()

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_path) as key:
        value, _ = winreg.QueryValueEx(key, auto_start.APP_KEY_NAME)
    assert value == auto_start._command()


def test_heal_path_does_nothing_when_disabled(sandbox_keys):
    assert auto_start.is_enabled() is False
    auto_start.heal_path()  # 未开启时不应顺手把自启打开
    assert auto_start.is_enabled() is False


def test_unsupported_is_noop(monkeypatch):
    monkeypatch.setattr(auto_start, "supported", lambda: False)
    assert auto_start.is_enabled() is False
    assert auto_start.set_enabled(True) is False
