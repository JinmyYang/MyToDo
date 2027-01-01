"""软件目录与数据路径测试。"""

import os
import sys

from sticky_tasks import app_paths
from sticky_tasks.app_paths import data_dir, software_dir


def test_source_run_uses_project_directory():
    assert (software_dir() / "main.py").is_file()


def test_packaged_run_uses_executable_directory(monkeypatch, tmp_path):
    executable = tmp_path / "StickyTasks.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    assert software_dir() == tmp_path


def test_data_dir_under_appdata(monkeypatch, tmp_path):
    """用户数据目录在 %APPDATA%\\MyToDo,与安装目录解耦。"""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    # 程序目录旁无旧数据,不产生迁移
    monkeypatch.setattr(app_paths, "software_dir", lambda: tmp_path / "prog")
    assert data_dir() == tmp_path / "MyToDo"


def test_migrates_legacy_portable_data_once(monkeypatch, tmp_path):
    """新数据目录为空且程序目录旁有旧版数据时,复制迁入且不覆盖已有数据。"""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    prog = tmp_path / "prog"
    legacy = prog / ".sticky_tasks"
    legacy.mkdir(parents=True)
    (legacy / "tasks.json").write_text("[1]", encoding="utf-8")
    (legacy / "settings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(app_paths, "software_dir", lambda: prog)

    target = data_dir()
    assert (target / "tasks.json").read_text(encoding="utf-8") == "[1]"
    assert (target / "settings.json").exists()
    assert (legacy / "tasks.json").exists()  # 只复制,不删旧文件

    # 目标已有数据时不再覆盖(只迁一次)
    (target / "tasks.json").write_text("[2]", encoding="utf-8")
    data_dir()
    assert (target / "tasks.json").read_text(encoding="utf-8") == "[2]"


def test_resolve_data_dir_honours_override(monkeypatch, tmp_path):
    monkeypatch.setenv("MYTODO_DATA_DIR", str(tmp_path / "custom"))
    assert app_paths.resolve_data_dir() == tmp_path / "custom"


def test_resolve_data_dir_falls_back_when_primary_unwritable(monkeypatch, tmp_path):
    """%APPDATA% 写不进去时退回程序目录,并把原有数据带过去。"""
    primary = tmp_path / "appdata" / "MyToDo"
    primary.mkdir(parents=True)
    (primary / "tasks.json").write_text("[]", encoding="utf-8")
    (primary / "settings.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(app_paths, "data_dir", lambda: primary)
    monkeypatch.setattr(app_paths, "_writable", lambda target: False)
    monkeypatch.setattr(app_paths, "software_dir", lambda: tmp_path / "prog")

    resolved = app_paths.resolve_data_dir()
    assert resolved == tmp_path / "prog" / "data"
    assert (resolved / "tasks.json").read_text(encoding="utf-8") == "[]"
    assert (resolved / "settings.json").exists()


def test_resolve_data_dir_keeps_primary_when_writable(monkeypatch, tmp_path):
    primary = tmp_path / "appdata" / "MyToDo"
    primary.mkdir(parents=True)
    monkeypatch.setattr(app_paths, "data_dir", lambda: primary)
    monkeypatch.setattr(app_paths, "_writable", lambda target: True)
    assert app_paths.resolve_data_dir() == primary


def _write_at(path, text, mtime):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_resolve_data_dir_merges_newer_fallback_back_when_primary_recovers(monkeypatch, tmp_path):
    """%APPDATA% 恢复可写后,把回退目录里更新的数据并回主目录,且不盖掉主目录更新的文件。"""
    primary = tmp_path / "appdata" / "MyToDo"
    fallback = tmp_path / "prog" / "data"
    _write_at(primary / "tasks.json", "old-tasks", 1000)
    _write_at(fallback / "tasks.json", "newer-tasks-in-fallback", 2000)
    _write_at(primary / "settings.json", "newer-settings-in-primary", 3000)
    _write_at(fallback / "settings.json", "old-settings", 2000)

    monkeypatch.setattr(app_paths, "data_dir", lambda: primary)
    monkeypatch.setattr(app_paths, "software_dir", lambda: tmp_path / "prog")
    monkeypatch.setattr(app_paths, "_writable", lambda target: target == primary)

    assert app_paths.resolve_data_dir() == primary
    assert (primary / "tasks.json").read_text(encoding="utf-8") == "newer-tasks-in-fallback"
    assert (primary / "settings.json").read_text(encoding="utf-8") == "newer-settings-in-primary"
    assert (fallback / "tasks.json").exists()  # 只复制,不删回退目录原文件


def test_resolve_data_dir_refreshes_stale_fallback_on_second_fallback(monkeypatch, tmp_path):
    """第二次退回 data/ 时,主目录里更新的任务要刷新掉回退目录的旧副本。"""
    primary = tmp_path / "appdata" / "MyToDo"
    fallback = tmp_path / "prog" / "data"
    _write_at(primary / "tasks.json", "latest-tasks", 3000)
    _write_at(fallback / "tasks.json", "stale-tasks", 1000)

    monkeypatch.setattr(app_paths, "data_dir", lambda: primary)
    monkeypatch.setattr(app_paths, "software_dir", lambda: tmp_path / "prog")
    monkeypatch.setattr(app_paths, "_writable", lambda target: False)

    assert app_paths.resolve_data_dir() == fallback
    assert (fallback / "tasks.json").read_text(encoding="utf-8") == "latest-tasks"
