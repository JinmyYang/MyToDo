"""开机自启:HKCU\\...\\Run。

自启状态以注册表为唯一事实来源,不写进 settings.json —— 两处真值
必然和"任务管理器 > 启动"里的手动禁用打架。安装时不写自启项,
程序内开关是唯一的写入入口;卸载时安装器会清理残留。
"""

import sys
from pathlib import Path

from .app_paths import software_dir

APP_KEY_NAME = "MyToDo"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
)
# 任务管理器禁用启动项时写入 12 字节状态位,首字节最低位 = 1 表示已禁用
_DISABLED_BIT = 0x01
_ENABLED_BLOB = bytes([0x02, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])


def supported() -> bool:
    """Windows 上始终可用,源码态也能验证。

    源码态写的是 pythonw.exe + main.py,同样不会弹控制台黑窗;
    代价是 Run 项指向当前开发环境,换解释器或删掉虚拟环境后会失效
    (下次启动 heal_path() 会把路径改回当前环境)。
    """
    return sys.platform == "win32"


def _runner() -> Path:
    """自启时真正被执行的可执行文件:打包态是自身,源码态是 pythonw。"""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return exe
    pythonw = exe.with_name("pythonw.exe")
    return pythonw if pythonw.exists() else exe


def _command() -> str:
    """命令行要带引号:安装目录常含空格。"""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable)}"'
    return f'"{_runner()}" "{software_dir() / "main.py"}"'


def _open_read(key_path: str):
    import winreg

    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ)


def _open_write(key_path: str):
    import winreg

    # CreateKeyEx:Run 键在极精简的系统上可能不存在,OpenKey 会直接抛错
    return winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE,
    )


def _run_value_exists() -> bool:
    import winreg

    try:
        with _open_read(RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_KEY_NAME)
    except OSError:
        return False
    return True


def blocked_by_system() -> bool:
    """是否被"任务管理器 > 启动"或系统设置禁用。

    禁用不会删 Run 值,只往 StartupApproved 写状态位;不读这里,
    设置界面的勾选状态会长期与真实行为不符。
    """
    import winreg

    try:
        with _open_read(APPROVED_KEY) as key:
            data, _ = winreg.QueryValueEx(key, APP_KEY_NAME)
    except OSError:
        return False
    return isinstance(data, bytes) and bool(data) and bool(data[0] & _DISABLED_BIT)


def _clear_system_block() -> None:
    """写回"已启用"状态位,让任务管理器里的禁用不残留。"""
    import winreg

    try:
        with _open_write(APPROVED_KEY) as key:
            winreg.SetValueEx(
                key, APP_KEY_NAME, 0, winreg.REG_BINARY, _ENABLED_BLOB,
            )
    except OSError:
        pass


def _remove_approved_value() -> None:
    """关闭自启时清掉状态位,避免下次开启时被旧禁用位误判。"""
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, APPROVED_KEY, 0, winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, APP_KEY_NAME)
    except OSError:
        pass


def is_enabled() -> bool:
    """真实状态:Run 值存在 且 未被系统禁用。"""
    return supported() and _run_value_exists() and not blocked_by_system()


def set_enabled(enabled: bool) -> bool:
    if not supported():
        return False
    import winreg

    try:
        with _open_write(RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(
                    key, APP_KEY_NAME, 0, winreg.REG_SZ, _command(),
                )
            else:
                try:
                    winreg.DeleteValue(key, APP_KEY_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        return False
    if enabled:
        _clear_system_block()
    else:
        _remove_approved_value()
    return True


def heal_path() -> None:
    """自启已开启时,每次启动重写一次正确路径。

    用户移动或重装程序后 Run 值会指向不存在的路径,自启随之静默失效 ——
    这是"开机自启没生效"最常见的原因。
    """
    if is_enabled():
        set_enabled(True)
