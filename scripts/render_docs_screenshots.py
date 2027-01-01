"""渲染官网与 README 的界面截图（docs/img/ 下 8 张场景图，不动 icon.png）。

约定：只在发新版本之后才更新截图，且截图必须跟随最新已发布版本。
在对应版本的代码上运行：

    python scripts/render_docs_screenshots.py              # 直接写入 docs/img/
    python scripts/render_docs_screenshots.py --out 目录   # 先输出到指定目录预览

实现要点：
- offscreen + 1.5 倍缩放 + 本机字体（含符号回退），不弹真实窗口、不占用真实鼠标；
- 数据全部放在系统临时目录（MYTODO_DATA_DIR + 显式 settings_path），不碰用户真实数据；
- 界面状态均由真实 TaskStore / MainWindow / SettingsWindow / HistoryWindow 产生，
  设置页底部版本号自动取自 APP_VERSION，确保截图与当前发布代码一致；
- 背景为柔和光效极光（高斯模糊流光 + 光晕叠加），主窗口 6 张图分别演示 6 套主题预设。
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCALE = "1.5"

# 在 import sticky_tasks 之前隔离数据目录与显示平台
WORK_TMP = tempfile.TemporaryDirectory(prefix="mytodo_doc_shots_")
WORK = Path(WORK_TMP.name)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = SCALE
os.environ["MYTODO_DATA_DIR"] = str(WORK / "appdata")
os.environ["STICKY_SKIP_SINGLE_INSTANCE"] = "1"
sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QGraphicsBlurEffect, QGraphicsScene, QLabel

# 每种氛围一套现代柔光配色：base=(顶色, 底色), ribbons=[(颜色, 透明度)], light_mode
MOODS = {
    "deep-space": {
        "base": ("#0d1526", "#1c2742"),
        "ribbons": [
            ("#38bdf8", 90, (-80, 250, 380, 90, 700, 260, 940, 60)),
            ("#818cf8", 85, (-60, 760, 300, 560, 580, 800, 920, 640)),
            ("#2dd4bf", 60, (120, -40, 480, 180, 680, -20, 900, 150)),
        ],
        "glows": [((0.88, 0.18), 0.42, "#38bdf8", 70), ((0.12, 0.86), 0.45, "#818cf8", 65)],
        "plus": True,
    },
    "daylight": {
        "base": ("#dde8f6", "#cbdaf0"),
        "ribbons": [
            ("#5eb8ff", 120, (-80, 220, 360, 80, 640, 260, 940, 90)),
            ("#a78bfa", 105, (-60, 720, 320, 540, 560, 790, 920, 610)),
            ("#fb9aa2", 90, (160, -60, 520, 200, 720, 0, 920, 190)),
            ("#5eead4", 80, (-40, 480, 300, 380, 620, 540, 900, 420)),
        ],
        "glows": [((0.85, 0.15), 0.45, "#7dd3fc", 95), ((0.12, 0.85), 0.45, "#c4b5fd", 90)],
        "plus": False,
    },
    "ocean": {
        "base": ("#0a1f36", "#153a5c"),
        "ribbons": [
            ("#22d3ee", 95, (-100, 340, 280, 210, 560, 460, 960, 250)),
            ("#3b82f6", 90, (-60, 740, 340, 520, 600, 720, 940, 520)),
            ("#5eead4", 70, (60, -40, 420, 180, 680, 20, 940, 170)),
        ],
        "glows": [((0.85, 0.25), 0.45, "#22d3ee", 85), ((0.15, 0.80), 0.50, "#3b82f6", 80)],
        "plus": True,
    },
    "forest": {
        "base": ("#0b1a16", "#18332b"),
        "ribbons": [
            ("#34d399", 80, (-80, 260, 360, 110, 620, 290, 940, 120)),
            ("#2dd4bf", 65, (-60, 740, 320, 560, 580, 760, 920, 600)),
            ("#bef264", 40, (140, -40, 480, 170, 700, -10, 920, 140)),
        ],
        "glows": [((0.86, 0.20), 0.42, "#34d399", 60), ((0.14, 0.84), 0.45, "#2dd4bf", 55)],
        "plus": True,
    },
    "warm-night": {
        "base": ("#1b1216", "#312024"),
        "ribbons": [
            ("#f59e0b", 80, (-80, 260, 360, 120, 620, 280, 940, 130)),
            ("#fb7185", 75, (-60, 740, 320, 540, 580, 760, 920, 590)),
            ("#c084fc", 55, (140, -40, 480, 170, 700, -10, 920, 140)),
        ],
        "glows": [((0.86, 0.20), 0.42, "#f59e0b", 65), ((0.14, 0.84), 0.45, "#fb7185", 60)],
        "plus": True,
    },
    "lavender": {
        "base": ("#141126", "#292045"),
        "ribbons": [
            ("#a78bfa", 90, (-80, 260, 360, 120, 620, 280, 940, 130)),
            ("#e879f9", 70, (-60, 740, 320, 540, 580, 760, 920, 590)),
            ("#60a5fa", 70, (140, -40, 480, 170, 700, -10, 920, 140)),
        ],
        "glows": [((0.86, 0.20), 0.42, "#a78bfa", 70), ((0.14, 0.84), 0.45, "#e879f9", 55)],
        "plus": True,
    },
    "aurora": {
        "base": ("#101828", "#232540"),
        "ribbons": [
            ("#38bdf8", 80, (-80, 260, 360, 120, 620, 280, 940, 130)),
            ("#a78bfa", 75, (-60, 740, 320, 540, 580, 760, 920, 590)),
            ("#fb7185", 45, (140, -40, 480, 170, 700, -10, 920, 140)),
        ],
        "glows": [((0.86, 0.20), 0.42, "#38bdf8", 60), ((0.14, 0.84), 0.45, "#a78bfa", 60)],
        "plus": True,
    },
}


def _load_fonts() -> None:
    for name in ("msyh.ttc", "msyhbd.ttc", "SegUIVar.ttf", "segoeui.ttf", "seguisym.ttf"):
        path = Path("C:/Windows/Fonts") / name
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))


def _apply_symbol_fallback(widget) -> None:
    """离屏 QPA 不做系统字体链接；提示标签的 QSS 指定了单一字体，用控件级 QSS 加回退。"""
    for lbl in widget.findChildren(QLabel):
        if lbl.text().startswith("↳"):
            base = lbl.font().family()
            lbl.setStyleSheet(f'font-family: "{base}", "Segoe UI Symbol";')


def _rgba(hex_color: str, alpha: int) -> QColor:
    c = QColor(hex_color)
    c.setAlpha(alpha)
    return c


def _render_blurred_strokes(w: int, h: int, specs, blur_radius: float) -> QImage:
    """把一组 (颜色, 宽度, 折线控制点) 描边用高斯模糊渲染成透明光层。"""
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    scene = QGraphicsScene()
    scene.setSceneRect(QRectF(0, 0, w, h))
    for color, pen_w, pts in specs:
        x0, y0, x1, y1, x2, y2, x3, y3 = pts
        path = QPainterPath(QPointF(x0, y0))
        path.cubicTo(QPointF(x1, y1), QPointF(x2, y2), QPointF(x3, y3))
        item = scene.addPath(path, QPen(color, pen_w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        blur = QGraphicsBlurEffect()
        blur.setBlurRadius(blur_radius)
        item.setGraphicsEffect(blur)
    p = QPainter(img)
    scene.render(p, QRectF(0, 0, w, h), QRectF(0, 0, w, h))
    p.end()
    return img


def _make_wallpaper(w: int, h: int, mood: str = "deep-space", bright: float = 1.0) -> QImage:
    """现代简约柔光壁纸：深色/雾白底 + 模糊极光丝带(亮芯+光晕) + 边缘环境光。"""
    cfg = MOODS[mood]
    img = QImage(w, h, QImage.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    sx, sy = w / 836.0, h / 919.0

    base = QLinearGradient(0, 0, w * 0.4, h)
    base.setColorAt(0.0, QColor(cfg["base"][0]))
    base.setColorAt(1.0, QColor(cfg["base"][1]))
    p.fillRect(QRectF(0, 0, w, h), base)

    is_plus = cfg["plus"]
    glow_mode = QPainter.CompositionMode_Plus if is_plus else QPainter.CompositionMode_SourceOver

    # 1) 宽幅柔光丝带(外圈光晕)
    halo_specs = []
    core_specs = []
    for hex_col, alpha, pts in cfg["ribbons"]:
        scaled = (
            pts[0] * sx, pts[1] * sy, pts[2] * sx, pts[3] * sy,
            pts[4] * sx, pts[5] * sy, pts[6] * sx, pts[7] * sy,
        )
        a = min(255, int(alpha * bright))
        halo_specs.append((_rgba(hex_col, a), max(40, int(125 * sx)), scaled))
        core_specs.append((_rgba(hex_col, min(255, int(a * 0.95))), max(12, int(30 * sx)), scaled))

    halo = _render_blurred_strokes(w, h, halo_specs, 62.0 * sx)
    core = _render_blurred_strokes(w, h, core_specs, 16.0 * sx)

    p.setCompositionMode(glow_mode)
    p.setOpacity(0.95 if is_plus else 0.85)
    p.drawImage(QPoint(0, 0), halo)
    p.setOpacity(0.75 if is_plus else 0.42)
    p.drawImage(QPoint(0, 0), core)
    p.setOpacity(1.0)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    # 2) 角落环境光晕(radial gradient 本身无硬边)
    for (fx, fy), radius_ratio, hex_col, alpha in cfg["glows"]:
        r = max(w, h) * radius_ratio
        grad = QRadialGradient(QPointF(w * fx, h * fy), r)
        a = min(255, int(alpha * bright))
        grad.setColorAt(0.0, _rgba(hex_col, a if is_plus else int(a * 1.3)))
        grad.setColorAt(1.0, _rgba(hex_col, 0))
        p.setCompositionMode(glow_mode)
        p.setBrush(grad)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(w * fx, h * fy), r, r)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    p.end()

    # 3) 极轻微抖动,消除深色渐变 PNG 色带
    import numpy as np

    raw = np.frombuffer(
        img.constBits(), dtype=np.uint8, count=h * img.bytesPerLine()
    ).reshape(h, img.bytesPerLine())
    px = raw[:, : w * 4].reshape(h, w, 4).copy().astype(np.int16)
    noise = np.random.default_rng(42).integers(-1, 2, size=(h, w, 1))
    px[:, :, :3] = np.clip(px[:, :, :3] + noise, 0, 255)
    buf = px.astype(np.uint8).tobytes()
    return QImage(buf, w, h, w * 4, QImage.Format_ARGB32).copy()


def _save_scene(widget, canvas_w: int, canvas_h: int, out_dir: Path, name: str, mood="deep-space", bright=1.0) -> None:
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()
    img = widget.grab().toImage().convertToFormat(QImage.Format_ARGB32)
    img.setDevicePixelRatio(1.0)
    x = (canvas_w - img.width()) // 2
    y = (canvas_h - img.height()) // 2
    canvas = _make_wallpaper(canvas_w, canvas_h, mood=mood, bright=bright)
    p = QPainter(canvas)
    p.drawImage(QPoint(x, y), img)
    p.end()
    canvas.save(str(out_dir / name), "PNG")
    print(f"{name}: {widget.width()}x{widget.height()} logical -> {canvas_w}x{canvas_h}")
    widget.close()
    widget.deleteLater()
    app.processEvents()


def _make_store(tag: str):
    from sticky_tasks.task_store import TaskStore

    store = TaskStore(WORK / f"tasks_{tag}.json")
    parent = store.add("本周")
    store.add("写周报", parent_id=parent.id)
    store.add("回邮件", parent_id=parent.id)
    store.add("整理会议纪要", parent_id=parent.id)
    store.add("买牛奶")
    store.add("预约体检")
    store.add("读完《深度工作》")
    store.add("给妈妈打电话")
    report = store.add("整理季度报表", parent_id=parent.id)
    stretch = store.add("早起拉伸 10 分钟")
    store.complete(report.id)
    store.complete(stretch.id)
    store.save()
    return store


def _preset(name: str) -> dict:
    from sticky_tasks.settings_dialog import PRESETS

    return next(p for p in PRESETS if p["name"] == name)


def _make_main(tag: str, preset_name: str, opacity: int | None = None):
    from sticky_tasks.app_settings import AppSettings
    from sticky_tasks.main_window import MainWindow

    pr = _preset(preset_name)
    sp = WORK / f"settings_{tag}.json"
    AppSettings(
        bg_color=pr["bg"],
        text_color=pr["text"],
        font_family=pr["font"],
        font_size=pr["size"],
        bg_opacity=opacity if opacity is not None else pr["opacity"],
        window_width=416,
        window_height=471,
    ).save(sp)
    w = MainWindow(_make_store(tag), settings_path=sp)
    w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show()
    w._sync_tree()
    w.resize(416, 471)
    app = QApplication.instance()
    for _ in range(5):
        app.processEvents()
    _apply_symbol_fallback(w)
    return w


def main() -> None:
    parser = argparse.ArgumentParser(description="渲染官网与 README 界面截图")
    parser.add_argument(
        "--out",
        type=Path,
        default=PROJECT_ROOT / "docs" / "img",
        help="输出目录（默认 docs/img）",
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    from sticky_tasks.app_settings import AppSettings
    from sticky_tasks.history_window import HistoryWindow
    from sticky_tasks.i18n import set_language
    from sticky_tasks.settings_dialog import SettingsWindow
    from sticky_tasks.task_store import TaskStore
    from sticky_tasks.ui_chrome import ensure_app_chrome

    app = QApplication([])
    _load_fonts()
    app.setFont(QFont("Microsoft YaHei UI", 10))
    ensure_app_chrome(app)
    set_language("zh")

    # 主窗口 6 张图一一对应 6 套预设
    _save_scene(_make_main("main", "深空"), 836, 919, args.out, "main.png", mood="deep-space")

    w = _make_main("completed", "素白")
    w.toggle_completed()
    for _ in range(3):
        app.processEvents()
    _apply_symbol_fallback(w)
    _save_scene(w, 836, 1127, args.out, "completed-panel.png", mood="daylight")

    _save_scene(
        _make_main("low", "海洋", opacity=110),
        836, 919, args.out, "low-opacity.png", mood="ocean", bright=1.15,
    )

    w = _make_main("drag", "森林")
    target = next(it for it in w._active_items.values() if it.task.text == "预约体检")
    target._dragging = True
    target.update()
    w._dragged_task_id = target.task.id
    _save_scene(w, 836, 919, args.out, "drag-sort.png", mood="forest")

    w = _make_main("locked", "暖夜")
    w.set_locked(True)
    w.header.lock_btn._hovered = True
    _save_scene(w, 836, 919, args.out, "locked.png", mood="warm-night")

    w = _make_main("privacy", "薰衣草")
    w.set_text_hidden(True)
    app.processEvents()
    _save_scene(w, 836, 919, args.out, "privacy.png", mood="lavender")

    # 设置窗口(展示预设选择态:深空)
    sw = SettingsWindow(AppSettings())
    sw.setAttribute(Qt.WA_DontShowOnScreen, True)
    sw._apply_preset(_preset("深空"))
    sw._sync_preset_selection()
    sw.adjustSize()
    sw.show()
    for _ in range(3):
        app.processEvents()
    sw.adjustSize()
    _save_scene(sw, 712, 1123, args.out, "settings.png", mood="aurora")

    # 历史任务窗口
    hstore = TaskStore(WORK / "tasks_history.json")
    hp = hstore.add("本周")
    c1 = hstore.add("整理季度报表", parent_id=hp.id)
    c2 = hstore.add("早起拉伸 10 分钟")
    hstore.complete(c1.id)
    hstore.complete(c2.id)
    d1 = hstore.add("备份照片")
    hstore.delete(d1.id)
    d2 = hstore.add("旧的旅行计划")
    hstore.delete(d2.id)
    hstore.save()

    hw = HistoryWindow(hstore)
    hw.setAttribute(Qt.WA_DontShowOnScreen, True)
    hw.show()
    hw.resize(800, 495)
    app.processEvents()
    hw.refresh()
    for i in range(min(2, hw.tree.topLevelItemCount())):
        hw.tree.topLevelItem(i).setCheckState(0, Qt.Checked)
    hw._update_actions()
    for _ in range(3):
        app.processEvents()
    _save_scene(hw, 1396, 938, args.out, "history.png", mood="deep-space")

    WORK_TMP.cleanup()


if __name__ == "__main__":
    main()
