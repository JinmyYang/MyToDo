"""外观设置持久化与字体选择测试。"""

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import QApplication, QColorDialog

from sticky_tasks.app_settings import AppSettings, MIN_BG_OPACITY
from sticky_tasks.settings_dialog import SettingsWindow


@pytest.fixture
def app():
    return QApplication.instance() or QApplication(sys.argv)


def test_font_settings_persist_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings(
        font_family="Arial",
        font_size=16,
    )
    settings.save(path)

    loaded = AppSettings.load(path)
    assert loaded.font_family == "Arial"
    assert loaded.font_size == 16
    assert list(tmp_path.glob(".settings.json.*.tmp")) == []


def test_window_geometry_persists_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings(
        window_x=120,
        window_y=80,
        window_width=360,
        window_height=520,
    )
    settings.save(path)

    loaded = AppSettings.load(path)
    assert (loaded.window_x, loaded.window_y) == (120, 80)
    assert (loaded.window_width, loaded.window_height) == (360, 520)


def test_background_opacity_starts_at_one_percent(app, tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        '{"bg_opacity": 0, "custom_preset": {'
        '"bg": "#25262c", "text": "#e9e9ef", "font": "Arial", '
        '"size": 13, "opacity": 0}}',
        encoding="utf-8",
    )

    loaded = AppSettings.load(path)
    window = SettingsWindow(loaded)

    assert loaded.bg_opacity == MIN_BG_OPACITY
    assert loaded.custom_preset["opacity"] == MIN_BG_OPACITY
    assert window._op_slider.minimum() == MIN_BG_OPACITY
    window._op_slider.setValue(window._op_slider.minimum())
    assert window._op_label.text() == "1%"


def test_font_combo_updates_family_without_system_dialog(app):
    settings = AppSettings()
    window = SettingsWindow(settings)
    current = window._font_combo.currentText()
    family = next(
        (name for name in QFontDatabase.families() if name != current),
        current,
    )

    window._font_combo.setCurrentText(family)
    window._on_font_activated(family)

    assert settings.font_family == family


def test_font_search_uses_plain_editable_combo_and_contains_matching(app):
    window = SettingsWindow(AppSettings())
    assert window._font_combo.isEditable()
    assert window._font_combo.completer().filterMode() == Qt.MatchContains
    assert window._font_combo.count() == len(QFontDatabase.families())


def test_custom_colors_and_preset_persist_roundtrip(app, tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings()
    window = SettingsWindow(settings)
    QColorDialog.setCustomColor(0, QColor("#123456"))
    window._remember_custom_colors()
    settings.bg_color = "#334455"
    settings.text_color = "#f1f2f3"
    settings.font_size = 17
    window._save_custom_preset()
    settings.save(path)

    loaded = AppSettings.load(path)
    assert loaded.custom_colors[0] == "#123456"
    assert loaded.custom_preset["bg"] == "#334455"
    assert loaded.custom_preset["text"] == "#f1f2f3"
    assert loaded.custom_preset["size"] == 17

    loaded.bg_color = "#000000"
    loaded.text_color = "#ffffff"
    loaded.font_size = 10
    reloaded_window = SettingsWindow(loaded)
    reloaded_window._apply_custom_preset()
    assert loaded.bg_color == "#334455"
    assert loaded.text_color == "#f1f2f3"
    assert loaded.font_size == 17


def test_language_persists_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    settings = AppSettings(language="en")
    settings.save(path)
    assert AppSettings.load(path).language == "en"


def test_language_default_is_zh():
    assert AppSettings().language == "zh"


def test_always_on_top_persists_roundtrip(tmp_path):
    path = tmp_path / "settings.json"
    AppSettings(always_on_top=True).save(path)
    assert AppSettings.load(path).always_on_top is True


def test_always_on_top_default_false_and_invalid_rejected(tmp_path):
    assert AppSettings().always_on_top is False
    path = tmp_path / "settings.json"
    path.write_text('{"always_on_top": "yes"}', encoding="utf-8")
    assert AppSettings.load(path).always_on_top is False


def test_language_invalid_value_rejected(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"language": "fr"}', encoding="utf-8")
    assert AppSettings.load(path).language == "zh"


def test_settings_window_language_combo_reflects_setting(app):
    settings = AppSettings(language="en")
    window = SettingsWindow(settings)
    assert window._lang_combo.currentData() == "en"
    assert window.windowTitle() == "Settings"

    zh_settings = AppSettings(language="zh")
    zh_window = SettingsWindow(zh_settings)
    assert zh_window._lang_combo.currentData() == "zh"
    assert zh_window.windowTitle() == "设置"


# ---- 语言切换两段式交互(模拟弹窗,无头) ----
def _patch_message_boxes(monkeypatch, answers):
    """模拟 QMessageBox:answers 按弹窗出现顺序作答,True=第一个按钮(AcceptRole)。"""
    from PySide6.QtWidgets import QMessageBox as MB

    state = {"calls": 0}

    def fake_exec(self):
        ans = answers[min(state["calls"], len(answers) - 1)]
        state["calls"] += 1
        role = MB.AcceptRole if ans else MB.RejectRole
        picked = None
        for btn in self.buttons():
            if self.buttonRole(btn) == role:
                picked = btn
                break
        self._fake_picked = picked
        return 0

    monkeypatch.setattr(MB, "exec", fake_exec)
    monkeypatch.setattr(
        MB, "clickedButton", lambda self: getattr(self, "_fake_picked", None),
    )
    return state


def test_language_cancel_reverts_combo(app, monkeypatch):
    from sticky_tasks.i18n import set_language

    _patch_message_boxes(monkeypatch, [False])  # 点"取消"
    settings = AppSettings(language="zh")
    window = SettingsWindow(settings)
    window._lang_combo.setCurrentIndex(1)
    assert settings.language == "zh"          # 未保存
    assert window._lang_combo.currentIndex() == 0  # 下拉框回退
    set_language("zh")


def test_language_confirm_later_saves_without_restart(app, monkeypatch):
    from sticky_tasks import settings_dialog
    from sticky_tasks.i18n import set_language

    _patch_message_boxes(monkeypatch, [True, False])  # 确认 + 稍后
    restarted = []
    monkeypatch.setattr(settings_dialog, "restart_app", lambda: restarted.append(True))
    settings = AppSettings(language="zh")
    window = SettingsWindow(settings)
    window._lang_combo.setCurrentIndex(1)
    assert settings.language == "en"
    assert restarted == []                    # 未触发重启
    set_language("zh")


def test_language_confirm_restart_now_calls_restart(app, monkeypatch):
    from sticky_tasks import settings_dialog
    from sticky_tasks.i18n import set_language

    _patch_message_boxes(monkeypatch, [True, True])  # 确认 + 立即重启
    restarted = []
    monkeypatch.setattr(settings_dialog, "restart_app", lambda: restarted.append(True))
    settings = AppSettings(language="zh")
    window = SettingsWindow(settings)
    window._lang_combo.setCurrentIndex(1)
    assert settings.language == "en"
    assert restarted == [True]                # 触发了重启
    set_language("zh")


# ---- 回归:语言切换时机 / 检查更新不阻塞 ----

def test_language_confirm_keeps_current_ui_until_restart(app, monkeypatch):
    """确认切换后只存设置,不立刻改全局语言(否则界面中英混排)。"""
    from sticky_tasks.i18n import get_language, set_language

    _patch_message_boxes(monkeypatch, [True, False])
    settings = AppSettings(language="zh")
    window = SettingsWindow(settings)
    window._lang_combo.setCurrentIndex(1)

    assert settings.language == "en"
    assert get_language() == "zh"      # 界面语言没变,等重启
    set_language("zh")


def test_update_check_runs_in_background(app, monkeypatch):
    """检查更新走后台线程:点击立即返回,按钮先禁用,结果回来再提示。"""
    import time

    from sticky_tasks import dialogs, updater

    window = SettingsWindow(AppSettings())
    window.show()
    app.processEvents()

    def slow_check(_version):
        time.sleep(0.4)
        return None

    monkeypatch.setattr(updater, "check_for_update", slow_check)
    shown = []
    monkeypatch.setattr(dialogs, "information", lambda *a, **k: shown.append(a))

    started = time.time()
    window._check_update()
    assert time.time() - started < 0.2          # 没有同步等网络
    assert window._update_btn.isEnabled() is False
    assert window._update_btn.text() == "正在检查更新…"

    deadline = time.time() + 5
    while time.time() < deadline and not (shown and window._update_btn.isEnabled()):
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()

    assert shown                                  # 结果回来了
    assert window._update_btn.isEnabled() is True
    window.close()


def test_preset_font_applies_even_if_not_installed(app):
    """预设里指定的字体不在系统字体列表时也要生效;打字半途的字体仍不乱应用。"""
    settings = AppSettings()
    window = SettingsWindow(settings)
    fake_font = "MyToDo-NoSuchFont-XYZ"

    preset = {
        "name": "测试", "bg": "#101820", "text": "#f0f0f0",
        "font": fake_font, "size": 15, "opacity": 230,
    }
    window._apply_preset(preset)
    assert settings.font_family == fake_font
    assert settings.font_size == 15
    assert settings.bg_color == "#101820"

    # 字号微调时,字体框里未确认的半截文字不应覆盖当前字体
    window._font_combo.setCurrentText("abc-not-a-font")
    window._size_spin.setValue(17)
    assert settings.font_size == 17
    assert settings.font_family == fake_font


def test_wait_for_background_tasks_stops_stuck_check(app, monkeypatch):
    """检查更新卡在网络里时,退出收尾不能无限等:短时间强制终止且线程真正结束。"""
    import time

    from sticky_tasks import updater

    def hang_forever(_version):
        time.sleep(60)
        return None

    monkeypatch.setattr(updater, "check_for_update", hang_forever)
    window = SettingsWindow(AppSettings())
    window._check_update()
    assert window._check_worker.isRunning() is True

    started = time.monotonic()
    window.wait_for_background_tasks()
    elapsed = time.monotonic() - started

    assert elapsed < 4.0
    assert window._check_worker.isRunning() is False
    window.close()


def test_quit_during_download_aborts_without_running_installer(app, monkeypatch, tmp_path):
    """下载更新途中退出:线程被收尾、临时目录清理,且绝不拉起安装脚本。"""
    import time

    from sticky_tasks import settings_dialog as sd

    upd_dir = tmp_path / "MyToDo_update_test"
    monkeypatch.setattr(
        sd.updater, "make_update_dir",
        lambda: (upd_dir.mkdir(exist_ok=True), upd_dir)[1],
    )
    from sticky_tasks.updater import UpdateCancelled

    def blocked_download(url, dest_path, progress_cb=None, cancel_check=None):
        while True:
            if cancel_check is not None and cancel_check():
                raise UpdateCancelled("cancelled")
            time.sleep(0.02)

    installs = []
    monkeypatch.setattr(sd.updater, "download_asset", blocked_download)
    monkeypatch.setattr(
        sd.updater, "prepare_and_launch_update", lambda *a: installs.append(a),
    )

    window = SettingsWindow(AppSettings())
    window._run_update({"version": "9.9.9", "asset_url": "https://example.invalid/a.exe"})
    assert window._download_state is not None  # 非阻塞,立即返回

    window.wait_for_background_tasks()  # 模拟 aboutToQuit
    assert window._download_state is None
    assert upd_dir.exists() is False

    for _ in range(20):
        app.processEvents()
        time.sleep(0.01)
    assert installs == []  # 迟到的信号也不能触发安装
    window.close()


def test_download_success_runs_prepare_and_launch_update(app, monkeypatch, tmp_path):
    """下载正常完成仍走安装脚本并退出程序(确认非阻塞改造没破坏正常链路)。"""
    import time
    from pathlib import Path

    from sticky_tasks import app_paths
    from sticky_tasks import settings_dialog as sd

    upd_dir = tmp_path / "MyToDo_update_ok"
    monkeypatch.setattr(sd.updater, "make_update_dir",
                        lambda: (upd_dir.mkdir(exist_ok=True), upd_dir)[1])
    monkeypatch.setattr(app_paths, "software_dir", lambda: tmp_path)

    def ok_download(url, dest_path, progress_cb=None, cancel_check=None):
        Path(dest_path).write_bytes(b"MZ")
        if progress_cb is not None:
            progress_cb(2, 2)

    launched = []
    quits = []
    monkeypatch.setattr(sd.updater, "download_asset", ok_download)
    monkeypatch.setattr(sd.updater, "prepare_and_launch_update",
                        lambda setup, install: launched.append((setup, install)))
    monkeypatch.setattr(QApplication, "quit", lambda self: quits.append(1))

    window = SettingsWindow(AppSettings())
    window._run_update({"version": "1.4.0", "asset_url": "https://example.invalid/a.exe"})
    deadline = time.monotonic() + 5
    while launched == [] and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    for _ in range(10):
        app.processEvents()

    assert len(launched) == 1
    assert str(launched[0][0]).endswith("MyToDo-Setup-v1.4.0.exe")
    assert quits == [1]
    assert window._download_state is None
    window.close()


# ---- 界面视觉改进回归 ----

def test_preset_selection_ring_and_color_button_hex(app):
    """预设色卡有明确的选中态;颜色按钮显示色卡图标与大写十六进制值。"""
    from sticky_tasks.settings_dialog import PRESETS

    settings = AppSettings()  # 默认预设是森林
    window = SettingsWindow(settings)
    selected = [chip._selected for chip in window._preset_chips]
    forest_idx = next(i for i, p in enumerate(PRESETS) if p["name"] == "森林")
    assert selected[forest_idx] is True
    assert sum(selected) == 1
    assert window._custom_preset_btn.isEnabled() is False

    snow = next(p for p in PRESETS if p["name"] == "素白")
    window._apply_preset(snow)
    assert window._preset_chips[forest_idx]._selected is False
    assert window._preset_chips[
        next(i for i, p in enumerate(PRESETS) if p["name"] == "素白")
    ]._selected is True
    assert window._bg_btn.text() == "#F2F2F4"
    assert not window._bg_btn.icon().isNull()
    assert window._font_preview.font().pixelSize() == window._size_spin.value()

    window._save_custom_preset()
    assert window._custom_preset_btn.isEnabled() is True
    assert window._custom_preset_btn._selected is True
    window.close()


def test_color_dialog_uses_self_contained_dark_style(app, monkeypatch):
    """内置颜色选择器必须挂独立深色 QSS 并引用真实的箭头图片文件(非模态假 exec 检查)。"""
    from pathlib import Path
    from sticky_tasks.settings_dialog import COLOR_DIALOG_QSS

    captured = []

    def fake_exec(self):
        captured.append(self)
        return 0  # Rejected,不进入模态循环

    monkeypatch.setattr(QColorDialog, "exec", fake_exec)
    window = SettingsWindow(AppSettings())
    window._pick_bg_color()
    assert len(captured) == 1
    dlg = captured[0]
    qss = dlg.styleSheet()
    assert qss.startswith(COLOR_DIALOG_QSS)
    assert "image: url(" in qss
    # QSS 引用的箭头 PNG 确实已生成到磁盘
    urls = [part.split('")', 1)[0] for part in qss.split('image: url("')[1:]]
    assert len(urls) == 2
    for u in urls:
        assert Path(u).is_file()
    window.close()

