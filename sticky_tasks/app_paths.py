"""软件目录与本地数据文件路径。

用户数据存放在 %APPDATA%\\MyToDo,与安装目录解耦:
安装/更新/卸载覆盖程序文件时不会碰到数据。
旧便携版(程序目录内 .sticky_tasks)的数据在首次启动时一次性迁入。
"""

import os
import shutil
import sys
from pathlib import Path

APP_DIR_NAME = "MyToDo"
LEGACY_DIR_NAME = ".sticky_tasks"
_DATA_FILES = ("tasks.json", "settings.json")


def software_dir() -> Path:
    """返回源码入口或打包后可执行文件所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _migrate_legacy_data(target: Path) -> None:
    """新数据目录为空且程序目录旁有旧版数据时,复制 tasks/settings 过来。

    只迁一次:目标目录已有任何文件即跳过;只复制不删除旧文件,
    失败静默(不影响启动,用户仍得到全新空数据)。
    """
    try:
        if any(target.iterdir()):
            return
    except FileNotFoundError:
        pass
    except OSError:
        return
    legacy = software_dir() / LEGACY_DIR_NAME
    if not legacy.is_dir():
        return
    for name in _DATA_FILES:
        src = legacy / name
        if src.is_file():
            try:
                target.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, target / name)
            except OSError:
                pass


def data_dir() -> Path:
    """用户数据目录(%APPDATA%\\MyToDo),取用时顺带做旧数据迁移。"""
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    target = Path(base) / APP_DIR_NAME
    _migrate_legacy_data(target)
    return target


def _writable(target: Path) -> bool:
    """能不能在这个目录里创建文件:真写一个探针文件,不靠猜权限。"""
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".write-probe"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _copy_data_files(source: Path, target: Path) -> None:
    """换目录时把较新的数据带过去,免得用户以为任务丢了(不覆盖更新的目标文件)。"""
    for name in _DATA_FILES:
        src, dst = source / name, target / name
        if not src.is_file():
            continue
        try:
            if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
                continue
            shutil.copy2(src, dst)
        except OSError:
            pass


def resolve_data_dir() -> Path:
    """选出真正可写的数据目录。

    %APPDATA% 在某些受限环境(受限令牌、安全软件、只读配置目录)里
    写不进去;那时退回程序目录旁的 data/,并复制过去已有数据。
    之后 %APPDATA% 恢复可写时,会把 data/ 里更新的数据并回主目录再用主目录。
    也可用 MYTODO_DATA_DIR 显式指定。
    """
    override = os.environ.get("MYTODO_DATA_DIR")
    if override:
        target = Path(override)
        target.mkdir(parents=True, exist_ok=True)
        return target
    primary = data_dir()
    fallback = software_dir() / "data"
    if _writable(primary):
        _copy_data_files(fallback, primary)
        return primary
    try:
        fallback.mkdir(parents=True, exist_ok=True)
    except OSError:
        return primary  # 连程序目录也写不了,只能硬着头皮用原位
    _copy_data_files(primary, fallback)
    return fallback


DATA_DIR = resolve_data_dir()
TASKS_FILE = DATA_DIR / "tasks.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
