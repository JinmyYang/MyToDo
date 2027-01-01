"""应用设置:用户自定义外观 + 自动对比色派生。

持久化到 %APPDATA%\\MyToDo/settings.json,与 tasks.json 同目录。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path

from PySide6.QtGui import QColor

from .json_io import atomic_write_text


MIN_BG_OPACITY = 3  # 约 1%（内部透明度范围为 0~255）


def _luminance(c: QColor) -> float:
    """相对亮度(0~255),用于判断背景明暗。"""
    return 0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()


def _mix(base: QColor, overlay: QColor, alpha: int) -> QColor:
    """将 overlay 以 alpha(0~255)叠加到 base 上,返回混合色。"""
    a = alpha / 255.0
    return QColor(
        int(base.red() * (1 - a) + overlay.red() * a),
        int(base.green() * (1 - a) + overlay.green() * a),
        int(base.blue() * (1 - a) + overlay.blue() * a),
    )


@dataclass
class Theme:
    """从用户设置派生的完整配色方案。

    标题、底部标签、图标、分隔线等辅助色全部按背景与文字亮度自动派生,
    保证浅色、深色或任意自定义背景上对比度都足够(不会出现浅色主题下
    悬停变白看不清的情况)。
    """

    # ---- 用户可自定义 ----
    bg_color: QColor = field(default_factory=lambda: QColor("#25262c"))
    text_color: QColor = field(default_factory=lambda: QColor("#e9e9ef"))
    font_family: str = "Segoe UI Variable"
    font_size: int = 13
    bg_opacity: int = 240  # 0~255

    # ---- 随主题派生的标识色(标题/底部栏) ----
    fixed_title_color: QColor = field(init=False)
    fixed_footer_color: QColor = field(init=False)

    # ---- 自动派生 ----
    sep_color: QColor = field(init=False)
    icon_color: QColor = field(init=False)
    icon_hover_color: QColor = field(init=False)
    highlight_color: QColor = field(init=False)
    scrollbar_color: QColor = field(init=False)
    scrollbar_hover_color: QColor = field(init=False)
    accent_color: QColor = field(init=False)
    edge_fade_color: QColor = field(init=False)
    is_dark: bool = field(init=False)

    def __post_init__(self):
        self._derive()

    def _derive(self):
        bg = self.bg_color
        txt = self.text_color
        lum = _luminance(bg)
        self.is_dark = lum < 128

        # 标识色向文字色靠拢:保留"比正文弱一档"的层次感,同时随背景自动适配明暗
        self.fixed_title_color = _mix(txt, bg, 100)
        self.fixed_footer_color = _mix(txt, bg, 72)

        if self.is_dark:
            # 深色背景 → 用白色低透明度做线条/图标/高亮
            white = QColor(255, 255, 255)
            self.sep_color = QColor(255, 255, 255, 15)
            self.icon_color = _mix(bg, white, 124)
            self.icon_hover_color = _mix(bg, white, 218)
            self.highlight_color = QColor(255, 255, 255, 14)
            self.scrollbar_color = QColor(255, 255, 255, 40)
            self.scrollbar_hover_color = QColor(255, 255, 255, 72)
            self.accent_color = QColor("#5ea0ff")
            self.edge_fade_color = QColor(bg.red(), bg.green(), bg.blue())
        else:
            # 浅色背景 → 用黑色低透明度
            black = QColor(0, 0, 0)
            self.sep_color = QColor(0, 0, 0, 16)
            self.icon_color = _mix(bg, black, 118)
            self.icon_hover_color = _mix(bg, black, 200)
            self.highlight_color = QColor(0, 0, 0, 14)
            self.scrollbar_color = QColor(0, 0, 0, 44)
            self.scrollbar_hover_color = QColor(0, 0, 0, 84)
            self.accent_color = QColor("#2b7de9")
            self.edge_fade_color = QColor(bg.red(), bg.green(), bg.blue())


@dataclass
class AppSettings:
    """用户设置,持久化到 JSON。默认外观为预设「森林」。"""

    bg_color: str = "#1e2a22"
    text_color: str = "#e4f0e8"
    font_family: str = "Microsoft YaHei UI"
    font_size: int = 13
    bg_opacity: int = 238
    language: str = "zh"  # zh / en,界面语言,重启后生效
    always_on_top: bool = False  # 图钉置顶状态,重启后保持
    window_x: int | None = None
    window_y: int | None = None
    window_width: int | None = None
    window_height: int | None = None
    custom_colors: list[str] = field(default_factory=list)
    custom_preset: dict | None = None

    def to_theme(self) -> Theme:
        return Theme(
            bg_color=QColor(self.bg_color),
            text_color=QColor(self.text_color),
            font_family=self.font_family,
            font_size=self.font_size,
            bg_opacity=self.bg_opacity,
        )

    def save(self, path: Path):
        atomic_write_text(
            path,
            json.dumps(asdict(self), ensure_ascii=False, indent=2),
        )

    @classmethod
    def load(cls, path: Path) -> "AppSettings":
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        s = cls()
        for key in ("bg_color", "text_color", "font_family"):
            if key in data and isinstance(data[key], str):
                setattr(s, key, data[key])
        lang = data.get("language")
        if isinstance(lang, str) and lang in ("zh", "en"):
            s.language = lang
        if type(data.get("always_on_top")) is bool:
            s.always_on_top = data["always_on_top"]
        for key in ("font_size", "bg_opacity"):
            if key in data and type(data[key]) is int:
                setattr(s, key, data[key])
        for key in ("window_x", "window_y", "window_width", "window_height"):
            if key in data and type(data[key]) is int:
                setattr(s, key, data[key])
        if isinstance(data.get("custom_colors"), list):
            s.custom_colors = [
                color for color in data["custom_colors"]
                if isinstance(color, str) and QColor(color).isValid()
            ][:16]
        preset = data.get("custom_preset")
        required = {"bg", "text", "font", "size", "opacity"}
        if isinstance(preset, dict) and required.issubset(preset):
            if (
                isinstance(preset["bg"], str)
                and isinstance(preset["text"], str)
                and QColor(preset["bg"]).isValid()
                and QColor(preset["text"]).isValid()
                and isinstance(preset["font"], str)
                and type(preset["size"]) is int
                and type(preset["opacity"]) is int
            ):
                s.custom_preset = {
                    "name": "自定义",
                    "bg": QColor(preset["bg"]).name(),
                    "text": QColor(preset["text"]).name(),
                    "font": preset["font"],
                    "size": max(9, min(24, preset["size"])),
                    "opacity": max(MIN_BG_OPACITY, min(255, preset["opacity"])),
                }
        # 校验颜色合法性
        if not QColor(s.bg_color).isValid():
            s.bg_color = "#1e2a22"
        if not QColor(s.text_color).isValid():
            s.text_color = "#e4f0e8"
        s.font_size = max(9, min(24, s.font_size))
        s.bg_opacity = max(MIN_BG_OPACITY, min(255, s.bg_opacity))
        if s.window_width is not None:
            s.window_width = max(220, s.window_width)
        if s.window_height is not None:
            s.window_height = max(200, s.window_height)
        return s
