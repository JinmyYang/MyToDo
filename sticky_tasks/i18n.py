"""多语言支持:中文 / English。

极简方案:查表翻译,不走 Qt Linguist。界面文案在启动时按
当前语言构建,改语言后提示重启生效。
"""

LANG_ZH = "zh"
LANG_EN = "en"
SUPPORTED = (LANG_ZH, LANG_EN)

_current = LANG_ZH


def set_language(lang: str):
    """设置当前语言;不支持的值回退到中文。"""
    global _current
    _current = lang if lang in SUPPORTED else LANG_ZH


def get_language() -> str:
    return _current


def t(key: str, **fmt) -> str:
    """按 key 取当前语言文案,可用关键字参数填充占位符。

    缺 key 时直接返回 key 本身,保证永不崩。
    """
    table = _TRANSLATIONS.get(_current) or _TRANSLATIONS[LANG_ZH]
    text = table.get(key)
    if text is None:
        text = (_TRANSLATIONS[LANG_ZH].get(key) or key)
    if fmt:
        try:
            text = text.format(**fmt)
        except (KeyError, IndexError):
            pass
    return text


# 注:"已完成  {n}" 的双空格是排版设计,两种语言均保留。
_TRANSLATIONS = {
    LANG_ZH: {
        # ---- 通用 ----
        "common.confirm": "确认",
        "common.cancel": "取消",
        "common.restart_now": "立即重启",
        "common.later": "稍后",
        # ---- 主窗口 ----
        "app.running": (
            "{name} 已在运行，但没能把它的窗口叫出来。\n\n"
            "可以在任务管理器结束 MyToDo/python 进程后重试，"
            "或者直接再启动一个实例（两个实例同时写任务文件可能丢数据）。"
        ),
        "app.start_anyway": "仍要启动",
        "app.crash": "程序遇到了意外错误。\n错误详情已记录到 %APPDATA%\\MyToDo\\crash.log，反馈问题时请附带该文件。",
        "app.data_warning": "本地数据提示",
        "app.save_failed": (
            "任务保存失败，最近的修改可能在重启后丢失。\n\n"
            "原因：{error}\n\n请检查数据目录权限与磁盘剩余空间。"
        ),
        "app.data_readonly": (
            "数据目录 {path} 不可写，任务的任何修改都不会被保存。\n\n"
            "请检查该目录的权限，或换一个能写该目录的账户/环境启动。"
        ),
        "main.new_tooltip": "新建任务 (Ctrl+N)",
        "main.new_task_inline": "新建任务",
        "main.empty_hint": "暂无任务，点上方「新建任务」或按 Ctrl+N 开始",
        "main.completed_count": "已完成  {n}",
        "main.settings_tooltip": "设置",
        "main.lock_tooltip": "{action} (Ctrl+L)",
        "main.lock_action_on": "锁定窗口",
        "main.lock_action_off": "解锁窗口",
        "main.menu_quit": "退出",
        "main.menu_minimize": "最小化",
        "main.menu_hide_tray": "隐藏到托盘",
        "main.pin_tooltip_on": "取消置顶",
        "main.pin_tooltip_off": "置于最上层",
        "main.eye_tooltip_on": "显示任务内容",
        "main.eye_tooltip_off": "隐藏任务内容",
        # ---- 托盘 ----
        "tray.toggle": "显示/隐藏窗口",
        "tray.first_run_hint": "图标在任务栏右侧的 ^ 里，点它可以打开窗口，右键有设置和退出。",
        # ---- 任务项 ----
        "task.mark_done": "标记为完成",
        "task.edit": "编辑",
        "task.copy": "复制",
        "task.drag_handle": "拖动调整顺序或分组",
        "task.delete": "删除",
        "task.add_subtask": "新建子项",
        "task.unparent": "移出分组",
        "task.collapse": "折叠子项",
        "task.expand": "展开子项",
        "task.edit_placeholder": "输入任务…",
        "task.empty": "(空任务)",
        # ---- 已完成面板 ----
        "completed.restore_hint": "恢复到任务列表",
        "completed.restore_with_parent_hint": "连同上级一起恢复",
        # ---- 历史任务窗口 ----
        "history.title": "历史任务",
        "history.col_task": "任务",
        "history.col_parent": "上级任务",
        "history.col_status": "状态",
        "history.col_time": "时间",
        "history.select_all": "全选",
        "history.restore": "恢复到任务列表",
        "history.restore_n": "恢复到任务列表 ({n})",
        "history.delete": "永久删除",
        "history.delete_n": "永久删除 ({n})",
        "history.status_deleted": "已删除",
        "history.status_completed": "已完成",
        "history.count": "共 {n} 项",
        "history.delete_confirm": "确定永久删除选中的 {n} 个任务吗？此操作无法恢复。",
        # ---- 设置窗口 ----
        "settings.title": "设置",
        "settings.presets": "预设",
        "settings.custom_short": "自",
        "settings.font_preview": "Aa 字体预览",
        "settings.preset_deep_space": "深空",
        "settings.preset_warm_night": "暖夜",
        "settings.preset_forest": "森林",
        "settings.preset_ocean": "海洋",
        "settings.preset_lavender": "薰衣草",
        "settings.preset_snow": "素白",
        "settings.bg_color": "背景颜色",
        "settings.text_color": "字体颜色",
        "settings.font": "字体",
        "settings.font_search": "搜索字体",
        "settings.font_size": "字号",
        "settings.bg_opacity": "背景透明度",
        "settings.language": "界面语言",
        "settings.auto_start": "开机自启",
        "settings.auto_start_unavailable": "当前系统不支持开机自启",
        "settings.auto_start_failed": "无法写入系统启动项，请检查系统设置。",
        "settings.history_btn": "查看历史任务",
        "settings.save_preset_btn": "保存为自定义预设",
        "settings.check_update_btn": "检查更新",
        "settings.checking_update": "正在检查更新…",
        "settings.custom_preset_tip": "自定义预设",
        "settings.no_custom_preset": "尚未保存自定义预设",
        "settings.pick_bg": "选择背景颜色",
        "settings.pick_text": "选择字体颜色",
        "settings.lang_confirm": "界面语言将切换为{lang}，确定吗？",
        "settings.lang_restart": "语言已切换，将在重启后生效。",
        "settings.up_to_date": "当前已是最新版本 (v{version})。",
        "settings.new_version": "发现新版本 v{latest}（当前 v{current}）",
        "settings.open_download": "前往下载",
        "settings.update_now": "立即更新",
        "settings.update_downloading": "正在下载新版本 v{version}…",
        "settings.update_failed": "自动更新失败，可前往下载页手动更新。",
        "settings.close": "关闭",
    },
    LANG_EN: {
        # ---- Common ----
        "common.confirm": "Confirm",
        "common.cancel": "Cancel",
        "common.restart_now": "Restart now",
        "common.later": "Later",
        # ---- Main window ----
        "app.running": (
            "{name} is already running but its window could not be brought up.\n\n"
            "End the MyToDo/python process in Task Manager and retry, or start "
            "another instance anyway (two instances writing tasks may lose data)."
        ),
        "app.start_anyway": "Start anyway",
        "app.crash": "An unexpected error occurred.\nDetails were saved to %APPDATA%\\MyToDo\\crash.log — please attach it when reporting.",
        "app.data_warning": "Local Data Notice",
        "app.save_failed": (
            "Could not save tasks. Recent changes may be lost after a restart.\n\n"
            "Reason: {error}\n\nCheck folder permissions and free disk space."
        ),
        "app.data_readonly": (
            "The data folder {path} is not writable — nothing you change will "
            "be saved.\n\nCheck its permissions, or start from an account or "
            "environment that can write there."
        ),
        "main.new_tooltip": "New task (Ctrl+N)",
        "main.new_task_inline": "New task",
        "main.empty_hint": "No tasks yet — click New task above or press Ctrl+N",
        "main.completed_count": "Completed  {n}",
        "main.settings_tooltip": "Settings",
        "main.lock_tooltip": "{action} (Ctrl+L)",
        "main.lock_action_on": "Lock window",
        "main.lock_action_off": "Unlock window",
        "main.menu_quit": "Quit",
        "main.menu_minimize": "Minimize",
        "main.menu_hide_tray": "Hide to tray",
        "main.pin_tooltip_on": "Unpin",
        "main.pin_tooltip_off": "Keep on top",
        "main.eye_tooltip_on": "Show task text",
        "main.eye_tooltip_off": "Hide task text",
        # ---- Tray ----
        "tray.toggle": "Show / hide window",
        "tray.first_run_hint": "The icon is in the ^ overflow on the right of the taskbar — click to open, right-click for settings and quit.",
        # ---- Task item ----
        "task.mark_done": "Mark as done",
        "task.edit": "Edit",
        "task.copy": "Copy",
        "task.drag_handle": "Drag to reorder or move to a group",
        "task.delete": "Delete",
        "task.add_subtask": "Add subtask",
        "task.unparent": "Remove from group",
        "task.collapse": "Collapse subtasks",
        "task.expand": "Expand subtasks",
        "task.edit_placeholder": "Type a task…",
        "task.empty": "(empty task)",
        # ---- Completed panel ----
        "completed.restore_hint": "Restore to the task list",
        "completed.restore_with_parent_hint": "Restore together with its parent",
        # ---- History window ----
        "history.title": "History",
        "history.col_task": "Task",
        "history.col_parent": "Parent",
        "history.col_status": "Status",
        "history.col_time": "Time",
        "history.select_all": "Select all",
        "history.restore": "Restore to list",
        "history.restore_n": "Restore to list ({n})",
        "history.delete": "Delete permanently",
        "history.delete_n": "Delete permanently ({n})",
        "history.status_deleted": "Deleted",
        "history.status_completed": "Completed",
        "history.count": "Items: {n}",
        "history.delete_confirm": "Permanently delete the {n} selected tasks? This cannot be undone.",
        # ---- Settings window ----
        "settings.title": "Settings",
        "settings.presets": "Presets",
        "settings.custom_short": "My",
        "settings.font_preview": "Aa Preview",
        "settings.preset_deep_space": "Deep space",
        "settings.preset_warm_night": "Warm night",
        "settings.preset_forest": "Forest",
        "settings.preset_ocean": "Ocean",
        "settings.preset_lavender": "Lavender",
        "settings.preset_snow": "Snow",
        "settings.bg_color": "Background color",
        "settings.text_color": "Text color",
        "settings.font": "Font",
        "settings.font_search": "Search fonts",
        "settings.font_size": "Font size",
        "settings.bg_opacity": "Background opacity",
        "settings.language": "Interface language",
        "settings.auto_start": "Start with Windows",
        "settings.auto_start_unavailable": "Start with Windows isn't supported on this system",
        "settings.auto_start_failed": "Could not write the startup entry.",
        "settings.history_btn": "View history",
        "settings.save_preset_btn": "Save as preset",
        "settings.check_update_btn": "Check for updates",
        "settings.checking_update": "Checking for updates…",
        "settings.custom_preset_tip": "Custom preset",
        "settings.no_custom_preset": "No custom preset saved",
        "settings.pick_bg": "Pick background color",
        "settings.pick_text": "Pick text color",
        "settings.lang_confirm": "Switch interface language to {lang}?",
        "settings.lang_restart": "Language switched. It will take effect after a restart.",
        "settings.up_to_date": "You're up to date (v{version}).",
        "settings.new_version": "New version v{latest} available (current v{current})",
        "settings.open_download": "Download",
        "settings.update_now": "Update now",
        "settings.update_downloading": "Downloading v{version}…",
        "settings.update_failed": "Auto-update failed. You can download it manually.",
        "settings.close": "Close",
    },
}
