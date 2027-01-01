"""pytest 全局夹具:隔离真实用户数据目录与全局语言/字体状态。"""

import pytest
from PySide6.QtWidgets import QApplication

from sticky_tasks import app_paths, i18n
from sticky_tasks import main_window as main_window_mod


@pytest.fixture(autouse=True)
def _isolate_real_user_data(tmp_path, monkeypatch):
    """测试不读写 %APPDATA%\\MyToDo,也不把语言/字体改动泄漏给后续测试。"""
    settings_file = tmp_path / "_default_settings.json"
    monkeypatch.setattr(app_paths, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(app_paths, "TASKS_FILE", tmp_path / "_default_tasks.json")
    monkeypatch.setattr(main_window_mod, "SETTINGS_FILE", settings_file)

    prev_lang = i18n.get_language()
    app = QApplication.instance()
    prev_font = app.font() if app is not None else None
    try:
        yield
    finally:
        i18n.set_language(prev_lang)
        if prev_font is not None:
            QApplication.setFont(prev_font)
