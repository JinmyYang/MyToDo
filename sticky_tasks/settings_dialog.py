"""设置窗口:外观、语言、数据管理与关于。

独立非模态窗口,不遮挡主界面;任何修改即时生效(实时预览)。
颜色使用系统选择器，字体直接在设置窗口的下拉框中选择。
"""

import shutil
import sys

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QCheckBox, QColorDialog, QComboBox, QSlider, QSpinBox, QCompleter,
    QAbstractSpinBox, QLineEdit, QMessageBox, QProgressDialog,
    QApplication,
)
# 注:QCompleter 仅用其枚举常量配置 combo 内置补全器,不另建实例
from PySide6.QtCore import Qt, Signal, QEvent, QUrl, QThread
from PySide6.QtGui import QColor, QCursor, QFontDatabase, QDesktopServices

from . import APP_NAME, APP_VERSION
from . import app_paths
from . import auto_start
from . import dialogs
from . import updater
from .app_settings import AppSettings, MIN_BG_OPACITY
from .i18n import LANG_EN, LANG_ZH, set_language, t
from .restart import restart_app

WINDOW_QSS = """
SettingsWindow {
    background: #1e1f24;
}
QLabel { color: #c8c8d2; font-size: 12px; }
QLabel#sectionTitle {
    color: #9a9aa5;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.5px;
}
QPushButton#colorBtn {
    border: 1px solid rgba(255,255,255,30);
    border-radius: 6px;
    min-width: 60px;
    min-height: 26px;
}
QPushButton#actionBtn {
    background: rgba(255,255,255,8);
    border: 1px solid rgba(255,255,255,16);
    border-radius: 7px;
    color: #d0d0d8;
    padding: 6px 16px;
    font-size: 12px;
}
QPushButton#actionBtn:hover {
    background: rgba(255,255,255,14);
}
QSlider::groove:horizontal {
    height: 4px;
    background: rgba(255,255,255,20);
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 14px;
    height: 14px;
    margin: -5px 0;
    background: #5ea0ff;
    border-radius: 7px;
}
QSpinBox {
    background: rgba(255,255,255,8);
    border: 1px solid rgba(255,255,255,20);
    border-radius: 6px;
    color: #e0e0e8;
    padding: 3px 6px;
    font-size: 12px;
}
QSpinBox::up-button, QSpinBox::down-button { width: 16px; }
QComboBox {
    background: rgba(255,255,255,8);
    border: 1px solid rgba(255,255,255,20);
    border-radius: 6px;
    color: #e0e0e8;
    min-height: 28px;
    padding: 2px 8px;
}
QComboBox QAbstractItemView {
    background: #282930;
    border: 1px solid rgba(255,255,255,20);
    color: #e0e0e8;
    selection-background-color: #3d6599;
}
QCheckBox {
    color: #c8c8d2;
    font-size: 12px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid rgba(255,255,255,40);
    border-radius: 3px;
    background: rgba(255,255,255,8);
}
QCheckBox::indicator:checked {
    background: #5ea0ff;
    border-color: #5ea0ff;
}
"""

# 预设主题:每套包含 bg_color, text_color, font_family, font_size, bg_opacity
PRESETS = [
    {"name": "深空",   "bg": "#25262c", "text": "#e9e9ef", "font": "Segoe UI Variable", "size": 13, "opacity": 240},
    {"name": "暖夜",   "bg": "#2c2420", "text": "#f0e6dc", "font": "Microsoft YaHei UI", "size": 13, "opacity": 235},
    {"name": "森林",   "bg": "#1e2a22", "text": "#e4f0e8", "font": "Microsoft YaHei UI", "size": 13, "opacity": 238},
    {"name": "海洋",   "bg": "#1a2432", "text": "#dce8f4", "font": "Segoe UI Variable", "size": 13, "opacity": 240},
    {"name": "薰衣草", "bg": "#282430", "text": "#ece6f4", "font": "Microsoft YaHei UI", "size": 13, "opacity": 236},
    {"name": "素白",   "bg": "#f2f2f4", "text": "#2c2c32", "font": "Microsoft YaHei UI", "size": 13, "opacity": 248},
]


class _NoWheelComboBox(QComboBox):
    """禁用滚轮换字体:悬停/聚焦时滚轮一动就换字体,太容易误触。"""

    def wheelEvent(self, event):
        event.ignore()  # 交给父级(页面滚动等)


class _NoWheelSpinBox(QSpinBox):
    """禁用滚轮改字号,理由同上。"""

    def wheelEvent(self, event):
        event.ignore()


class _NoWheelSlider(QSlider):
    """禁用滚轮调透明度:悬停时滚轮一动就改值,太容易误触。"""

    def wheelEvent(self, event):
        event.ignore()


class _CheckWorker(QThread):
    """后台查最新版本:网络慢时不能把设置窗口卡住(超时最长十几秒)。"""

    found = Signal(object)   # 有新版本,携带 info 字典
    up_to_date = Signal()
    failed = Signal(str)

    def run(self):
        try:
            info = updater.check_for_update(APP_VERSION)
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # 兜底:不让线程静默死亡
            self.failed.emit(str(exc))
        else:
            if info is None:
                self.up_to_date.emit()
            else:
                self.found.emit(info)


class _DownloadWorker(QThread):
    """后台线程下载新版本安装程序,进度/结果通过信号回传主线程。"""

    progress = Signal(int, int)   # (done, total),total 可能为 0
    finished_ok = Signal(str)     # 下载成功,携带安装程序路径
    failed = Signal(str)          # 失败原因;取消时发 __cancelled__

    def __init__(self, url, dest_path, parent=None):
        super().__init__(parent)
        self._url = url
        self._dest_path = dest_path
        self._cancelled = False
        self.ok = False

    def request_cancel(self):
        self._cancelled = True

    def run(self):
        try:
            updater.download_asset(
                self._url,
                self._dest_path,
                progress_cb=lambda d, t: self.progress.emit(d, t),
                cancel_check=lambda: self._cancelled,
            )
        except updater.UpdateCancelled:
            self.failed.emit("__cancelled__")
        except updater.UpdateError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # 兜底:不让线程静默死亡
            self.failed.emit(str(exc))
        else:
            self.ok = True
            self.finished_ok.emit(str(self._dest_path))


class SettingsWindow(QWidget):
    """外观设置独立窗口(非模态,实时预览)。"""

    changed = Signal()  # 任何设置变动时发出,主窗口据此实时刷新
    history_requested = Signal()

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        # 窗口文案跟随 settings 里的语言(启动时 main.py 已全局同步,
        # 这里再确保窗口自身始终与自己的 settings 一致)
        set_language(settings.language)
        self.setWindowTitle(t("settings.title"))
        # 独立窗口(不挂主窗口):挂父窗口会被系统当成"附属窗口",
        # 永远压在便签上面,点主窗口也顶不到最前。
        self.setWindowFlags(Qt.Tool | Qt.WindowCloseButtonHint)
        self.setStyleSheet(WINDOW_QSS)
        self.setFixedWidth(300)

        self._settings = settings
        self._check_worker = None
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)

        # ---- 预设主题 ----
        root.addWidget(self._row_label(t("settings.presets")))
        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        for p in PRESETS:
            btn = QPushButton()
            btn.setFixedSize(28, 28)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.setToolTip(p["name"])
            btn.setStyleSheet(
                f"QPushButton {{"
                f"  background: {p['bg']};"
                f"  border: 2px solid rgba(255,255,255,40);"
                f"  border-radius: 14px;"
                f"}}"
                f"QPushButton:hover {{"
                f"  border-color: #5ea0ff;"
                f"}}"
            )
            btn.clicked.connect(lambda checked=False, preset=p: self._apply_preset(preset))
            preset_row.addWidget(btn)
        self._custom_preset_btn = QPushButton("自")
        self._custom_preset_btn.setFixedSize(28, 28)
        self._custom_preset_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._custom_preset_btn.clicked.connect(self._apply_custom_preset)
        preset_row.addWidget(self._custom_preset_btn)
        self._refresh_custom_preset_button()
        preset_row.addStretch()
        root.addLayout(preset_row)

        # ---- 背景颜色 / 字体颜色(并列两列) ----
        color_row = QHBoxLayout()
        color_row.setSpacing(14)
        bg_col = QVBoxLayout()
        bg_col.setSpacing(6)
        bg_col.addWidget(self._row_label(t("settings.bg_color")))
        self._bg_btn = self._make_color_btn(QColor(self._settings.bg_color))
        self._bg_btn.clicked.connect(self._pick_bg_color)
        bg_col.addWidget(self._bg_btn)
        color_row.addLayout(bg_col, 1)
        txt_col = QVBoxLayout()
        txt_col.setSpacing(6)
        txt_col.addWidget(self._row_label(t("settings.text_color")))
        self._txt_btn = self._make_color_btn(QColor(self._settings.text_color))
        self._txt_btn.clicked.connect(self._pick_text_color)
        txt_col.addWidget(self._txt_btn)
        color_row.addLayout(txt_col, 1)
        root.addLayout(color_row)

        # ---- 字体 ----
        root.addWidget(self._row_label(t("settings.font")))
        self._font_families = sorted(QFontDatabase.families(), key=str.casefold)
        self._font_combo = _NoWheelComboBox()
        self._font_combo.setEditable(True)
        self._font_combo.setInsertPolicy(QComboBox.NoInsert)
        self._font_combo.addItems(self._font_families)
        self._font_combo.setCurrentText(self._settings.font_family)
        self._font_combo.lineEdit().setPlaceholderText(t("settings.font_search"))
        # 直接配置内置补全器(可编辑 combo 自带),不再另建 QCompleter:
        # 少一份 500+ 字体项的补全模型,打开设置窗口更快。
        completer = self._font_combo.completer()
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        self._font_combo.textActivated.connect(self._on_font_activated)
        self._font_combo.lineEdit().editingFinished.connect(self._commit_font_text)
        root.addWidget(self._font_combo)

        # ---- 字号 ----
        root.addWidget(self._row_label(t("settings.font_size")))
        size_row = QHBoxLayout()
        self._size_spin = _NoWheelSpinBox()
        self._size_spin.setRange(9, 24)
        self._size_spin.setValue(self._settings.font_size)
        self._size_spin.setSuffix(" px")
        self._size_spin.valueChanged.connect(self._on_size_changed)
        size_row.addWidget(self._size_spin)
        size_row.addStretch()
        root.addLayout(size_row)

        # ---- 背景透明度 ----
        root.addWidget(self._row_label(t("settings.bg_opacity")))
        op_row = QHBoxLayout()
        self._op_slider = _NoWheelSlider(Qt.Horizontal)
        self._op_slider.setRange(MIN_BG_OPACITY, 255)
        self._op_slider.setValue(self._settings.bg_opacity)
        op_row.addWidget(self._op_slider, 1)
        self._op_label = QLabel(f"{int(self._settings.bg_opacity / 255 * 100)}%")
        self._op_label.setFixedWidth(36)
        self._op_slider.valueChanged.connect(self._on_opacity_changed)
        op_row.addWidget(self._op_label)
        root.addLayout(op_row)

        # ---- 保存自定义预设(外观部分收尾,右对齐) ----
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_preset_btn = QPushButton(t("settings.save_preset_btn"))
        save_preset_btn.setObjectName("actionBtn")
        save_preset_btn.setCursor(QCursor(Qt.PointingHandCursor))
        save_preset_btn.clicked.connect(self._save_custom_preset)
        save_row.addWidget(save_preset_btn)
        root.addLayout(save_row)

        root.addWidget(self._separator())

        # ---- 语言 ----
        lang_row = QHBoxLayout()
        lang_row.addWidget(self._row_label(t("settings.language")))
        self._lang_combo = _NoWheelComboBox()
        self._lang_combo.addItem("中文", LANG_ZH)
        self._lang_combo.addItem("English", LANG_EN)
        self._lang_combo.setCurrentIndex(
            1 if self._settings.language == LANG_EN else 0,
        )
        self._lang_combo.currentIndexChanged.connect(self._on_language_changed)
        lang_row.addWidget(self._lang_combo)
        lang_row.addStretch()
        root.addLayout(lang_row)

        # ---- 开机自启(Windows 可用) ----
        auto_row = QHBoxLayout()
        auto_row.addWidget(self._row_label(t("settings.auto_start")))
        auto_row.addStretch()
        self._auto_check = QCheckBox()
        self._auto_check.setChecked(auto_start.is_enabled())
        self._auto_check.setEnabled(auto_start.supported())
        if not auto_start.supported():
            self._auto_check.setToolTip(
                t("settings.auto_start_unavailable"),
            )
        self._auto_check.toggled.connect(self._on_auto_start_toggled)
        auto_row.addWidget(self._auto_check)
        root.addLayout(auto_row)

        root.addWidget(self._separator())

        # ---- 查看历史任务(右对齐) ----
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        history_btn = QPushButton(t("settings.history_btn"))
        history_btn.setObjectName("actionBtn")
        history_btn.setCursor(QCursor(Qt.PointingHandCursor))
        history_btn.clicked.connect(self.history_requested)
        btn_row.addWidget(history_btn)
        root.addLayout(btn_row)

        root.addWidget(self._separator())

        # ---- 版本与检查更新(版本号在上,按钮在下方左对齐) ----
        version_label = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        version_label.setStyleSheet("color: #6f6f7a; font-size: 11px;")
        root.addWidget(version_label)
        update_row = QHBoxLayout()
        self._update_btn = QPushButton(t("settings.check_update_btn"))
        self._update_btn.setObjectName("actionBtn")
        self._update_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._update_btn.clicked.connect(self._check_update)
        update_row.addWidget(self._update_btn)
        update_row.addStretch()
        root.addLayout(update_row)

        self._install_click_blank_clear_focus()

    # ---- 点击空白处清除焦点(消掉字号框的蓝色选中高亮)----
    _FOCUS_KEEPERS = (QComboBox, QAbstractSpinBox, QLineEdit, QSlider)

    def _install_click_blank_clear_focus(self):
        self.installEventFilter(self)
        for child in self.findChildren(QWidget):
            child.installEventFilter(self)

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.MouseButtonPress
            and not isinstance(obj, self._FOCUS_KEEPERS)
        ):
            focused = self.focusWidget()
            if focused is not None:
                focused.clearFocus()
        return super().eventFilter(obj, event)

    # ---- 语言(两段式确认:确认切换 → 提示重启) ----
    def _on_language_changed(self, index):
        lang = self._lang_combo.itemData(index)
        if lang == self._settings.language:
            return
        old_index = 1 if self._settings.language == LANG_EN else 0
        lang_name = "English" if lang == LANG_EN else "中文"

        # 第一段:用旧语言确认,用户看得懂才能做决定
        box = dialogs.message_box(self)
        box.setWindowTitle(APP_NAME)
        box.setText(t("settings.lang_confirm", lang=lang_name))
        confirm_btn = box.addButton(t("common.confirm"), QMessageBox.AcceptRole)
        box.addButton(t("common.cancel"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not confirm_btn:
            # 取消:下拉框回退,不保存任何改动
            self._lang_combo.blockSignals(True)
            self._lang_combo.setCurrentIndex(old_index)
            self._lang_combo.blockSignals(False)
            return

        self._settings.language = lang
        # 不在这里切全局语言:静态文案是启动时按语言构建的,先切会让
        # footer、空列表提示这些动态文案立刻变英文,标题和提示却还是中文,
        # 界面中英混排。统一等重启后生效。
        self.changed.emit()

        # 第二段:提示重启(仍用当前语言,重启后才真正切换)
        box2 = dialogs.message_box(self)
        box2.setWindowTitle(APP_NAME)
        box2.setText(t("settings.lang_restart"))
        restart_btn = box2.addButton(t("common.restart_now"), QMessageBox.AcceptRole)
        box2.addButton(t("common.later"), QMessageBox.RejectRole)
        box2.exec()
        if box2.clickedButton() is restart_btn:
            restart_app()

# ---- 开机自启 ----
    def _on_auto_start_toggled(self, checked):
        if auto_start.set_enabled(checked):
            self.changed.emit()
            return
        # 写注册表失败:还原勾选,不给用户"已开启"的假象
        self._auto_check.blockSignals(True)
        self._auto_check.setChecked(not checked)
        self._auto_check.blockSignals(False)
        dialogs.warning(self, APP_NAME, t("settings.auto_start_failed"))

    # ---- 检查更新(后台线程:网络慢时不能把窗口卡住) ----
    def _check_update(self):
        if self._check_worker is not None and self._check_worker.isRunning():
            return
        self._update_btn.setEnabled(False)
        self._update_btn.setText(t("settings.checking_update"))
        worker = _CheckWorker(self)
        worker.found.connect(self._show_update_info)
        worker.up_to_date.connect(self._on_update_up_to_date)
        worker.failed.connect(self._on_update_check_failed)
        worker.finished.connect(self._on_update_check_finished)
        self._check_worker = worker
        worker.start()

    def _on_update_check_finished(self):
        self._update_btn.setEnabled(True)
        self._update_btn.setText(t("settings.check_update_btn"))

    def wait_for_background_tasks(self):
        """退出前等后台检查线程收尾。

        QThread 在运行中被析构会直接 abort 整个进程,所以退出路径必须等它。
        最多等一次网络超时(检查本身有几秒的超时上限)。
        """
        worker = self._check_worker
        if worker is not None and worker.isRunning():
            worker.wait()

    def _on_update_up_to_date(self):
        dialogs.information(
            self, APP_NAME, t("settings.up_to_date", version=APP_VERSION),
        )

    def _on_update_check_failed(self, message):
        dialogs.warning(self, APP_NAME, message)

    def _show_update_info(self, info):
        box = dialogs.message_box(self)
        box.setWindowTitle(APP_NAME)
        box.setText(
            t(
                "settings.new_version",
                latest=info["version"], current=APP_VERSION,
            ),
        )
        if info["notes"]:
            box.setInformativeText(info["notes"][:500])
        # 一键更新仅打包态且拿到附件直链时可用,否则只留前往下载
        can_auto = getattr(sys, "frozen", False) and bool(info.get("asset_url"))
        update_btn = None
        if can_auto:
            update_btn = box.addButton(
                t("settings.update_now"), QMessageBox.AcceptRole,
            )
        open_btn = box.addButton(t("settings.open_download"), QMessageBox.ActionRole)
        box.addButton(t("settings.close"), QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is update_btn:
            self._run_update(info)
        elif clicked is open_btn and info["url"]:
            QDesktopServices.openUrl(QUrl(info["url"]))

    # ---- 一键更新 ----
    def _run_update(self, info):
        """下载新版本安装程序并交给外部脚本静默安装。"""
        temp_dir = updater.make_update_dir()
        setup_path = temp_dir / f"MyToDo-Setup-v{info['version']}.exe"
        worker = _DownloadWorker(info["asset_url"], setup_path, self)
        base_label = t("settings.update_downloading", version=info["version"])
        dlg = QProgressDialog(base_label, t("common.cancel"), 0, 100, self)
        dlg.setWindowTitle(APP_NAME)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)

        def _on_progress(done, total):
            if total > 0:
                dlg.setMaximum(100)
                pct = int(done * 100 / total)
                dlg.setValue(pct)
                dlg.setLabelText(f"{base_label} {pct}%")
            else:
                dlg.setMaximum(0)  # 长度未知:不定量滚动
                dlg.setLabelText(f"{base_label} {done // 1024} KB")

        state = {"error": "", "cancelled": False}

        def _on_ok(_path):
            dlg.close()

        def _on_fail(msg):
            if isinstance(msg, str) and msg == "__cancelled__":
                state["cancelled"] = True
            else:
                state["error"] = msg
            dlg.close()

        worker.progress.connect(_on_progress)
        worker.finished_ok.connect(_on_ok)
        worker.failed.connect(_on_fail)
        dlg.canceled.connect(worker.request_cancel)
        worker.start()
        dlg.exec()
        worker.wait()

        if state["cancelled"]:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return
        if state["error"] or not worker.ok:
            shutil.rmtree(temp_dir, ignore_errors=True)
            self._update_failed_fallback(info, state["error"])
            return
        try:
            updater.prepare_and_launch_update(
                setup_path, app_paths.software_dir(),
            )
        except updater.UpdateError as exc:
            shutil.rmtree(temp_dir, ignore_errors=True)
            self._update_failed_fallback(info, str(exc))
            return
        # 脚本已接管:退出后由它静默安装并重启程序
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _update_failed_fallback(self, info, reason):
        """自动更新失败时提示原因,并引导前往下载页手动更新。"""
        box = dialogs.message_box(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(APP_NAME)
        box.setText(t("settings.update_failed"))
        if reason:
            box.setInformativeText(str(reason))
        open_btn = box.addButton(t("settings.open_download"), QMessageBox.AcceptRole)
        box.addButton(t("settings.close"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn and info.get("url"):
            QDesktopServices.openUrl(QUrl(info["url"]))

    # ---- 工具 ----
    def _separator(self):
        """分区之间的细横线(不用文字标题,版面更干净)。"""
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet("background: rgba(255, 255, 255, 18);")
        return sep

    def _row_label(self, text):
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #8a8a94; font-size: 12px;")
        lbl.setFixedHeight(18)
        return lbl

    def _make_color_btn(self, color: QColor) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("colorBtn")
        btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._paint_color_btn(btn, color)
        return btn

    def _paint_color_btn(self, btn: QPushButton, color: QColor):
        btn.setStyleSheet(
            f"QPushButton#colorBtn {{"
            f"  background: {color.name()};"
            f"  border: 1px solid rgba(255,255,255,30);"
            f"  border-radius: 6px;"
            f"  min-width: 60px; min-height: 26px;"
            f"}}"
        )

    def _emit_changed(self):
        """将当前 UI 状态写回 settings 并通知主窗口刷新。"""
        self._settings.bg_color = self._bg_color.name()
        self._settings.text_color = self._txt_color.name()
        if self._font_combo.currentText() in self._font_families:
            self._settings.font_family = self._font_combo.currentText()
        self._settings.font_size = self._size_spin.value()
        self._settings.bg_opacity = self._op_slider.value()
        self.changed.emit()

    # ---- 槽 ----
    def _pick_bg_color(self):
        color = self._show_color_dialog(
            QColor(self._settings.bg_color), t("settings.pick_bg"),
        )
        if color.isValid():
            self._bg_color = color
            self._paint_color_btn(self._bg_btn, color)
            self._emit_changed()
        else:
            self.changed.emit()

    def _pick_text_color(self):
        color = self._show_color_dialog(
            QColor(self._settings.text_color), t("settings.pick_text"),
        )
        if color.isValid():
            self._txt_color = color
            self._paint_color_btn(self._txt_btn, color)
            self._emit_changed()
        else:
            self.changed.emit()

    def _on_font_activated(self, family):
        if family in self._font_families:
            self._settings.font_family = family
            self.changed.emit()

    def _commit_font_text(self):
        family = self._font_combo.currentText().strip()
        match = next(
            (name for name in self._font_families if name.casefold() == family.casefold()),
            None,
        )
        self._font_combo.setCurrentText(match or self._settings.font_family)
        if match:
            self._settings.font_family = match
            self.changed.emit()

    def _on_size_changed(self, val):
        self._emit_changed()

    def _on_opacity_changed(self, val):
        self._op_label.setText(f"{int(val / 255 * 100)}%")
        self._emit_changed()

    def _apply_preset(self, preset):
        """一键应用预设主题。"""
        self._bg_color = QColor(preset["bg"])
        self._txt_color = QColor(preset["text"])
        self._paint_color_btn(self._bg_btn, self._bg_color)
        self._paint_color_btn(self._txt_btn, self._txt_color)
        self._font_combo.blockSignals(True)
        self._size_spin.blockSignals(True)
        self._op_slider.blockSignals(True)
        self._font_combo.setCurrentText(preset["font"])
        self._size_spin.setValue(preset["size"])
        self._op_slider.setValue(preset["opacity"])
        self._font_combo.blockSignals(False)
        self._size_spin.blockSignals(False)
        self._op_slider.blockSignals(False)
        self._op_label.setText(f"{int(preset['opacity'] / 255 * 100)}%")
        self._emit_changed()

    def _save_custom_preset(self):
        self._settings.custom_preset = {
            "name": "自定义",
            "bg": self._settings.bg_color,
            "text": self._settings.text_color,
            "font": self._settings.font_family,
            "size": self._settings.font_size,
            "opacity": self._settings.bg_opacity,
        }
        self._refresh_custom_preset_button()
        self.changed.emit()

    def _apply_custom_preset(self):
        if self._settings.custom_preset is not None:
            self._apply_preset(self._settings.custom_preset)

    def _refresh_custom_preset_button(self):
        preset = self._settings.custom_preset
        color = preset["bg"] if preset is not None else "#34353d"
        self._custom_preset_btn.setToolTip(
            t("settings.custom_preset_tip") if preset is not None
            else t("settings.no_custom_preset"),
        )
        self._custom_preset_btn.setEnabled(preset is not None)
        self._custom_preset_btn.setStyleSheet(
            "QPushButton {"
            f"background: {color}; color: #ffffff;"
            "border: 2px solid rgba(255,255,255,40); border-radius: 14px;"
            "font-size: 11px; font-weight: 600; }"
            "QPushButton:hover { border-color: #5ea0ff; }"
        )

    def _restore_custom_colors(self):
        for index, color in enumerate(self._settings.custom_colors):
            if index < QColorDialog.customCount():
                QColorDialog.setCustomColor(index, QColor(color))

    def _show_color_dialog(self, initial, title):
        self._restore_custom_colors()
        dialog = QColorDialog(initial, self)
        dialog.setWindowTitle(title)
        dialog.setOption(QColorDialog.DontUseNativeDialog, True)
        accepted = dialog.exec()
        self._remember_custom_colors()
        return dialog.selectedColor() if accepted else QColor()

    def _remember_custom_colors(self):
        self._settings.custom_colors = [
            QColorDialog.customColor(index).name()
            for index in range(QColorDialog.customCount())
            if QColorDialog.customColor(index).isValid()
        ]

    # ---- 初始化内部状态(从 settings 读取) ----
    @property
    def _bg_color(self):
        return QColor(self._settings.bg_color)

    @_bg_color.setter
    def _bg_color(self, c: QColor):
        self._settings.bg_color = c.name()

    @property
    def _txt_color(self):
        return QColor(self._settings.text_color)

    @_txt_color.setter
    def _txt_color(self, c: QColor):
        self._settings.text_color = c.name()
