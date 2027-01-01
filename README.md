# MyToDo —— 桌面任务便签

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/JinmyYang/MyToDo/blob/master/LICENSE)
[![Release](https://img.shields.io/github/v/release/JinmyYang/MyToDo)](https://github.com/JinmyYang/MyToDo/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/JinmyYang/MyToDo/total)](https://github.com/JinmyYang/MyToDo/releases)
[![Stars](https://img.shields.io/github/stars/JinmyYang/MyToDo)](https://github.com/JinmyYang/MyToDo/stargazers)

一个本地运行的 Windows 桌面任务便签软件,半透明无边框地显示在桌面上,能看到壁纸,类似精简版 Microsoft To Do。

**🌐 官网**：https://jinmyyang.github.io/MyToDo/

**⬇️ [下载 Windows 版](https://github.com/JinmyYang/MyToDo/releases/latest)**（进入发布页后下载 `MyToDo-Setup-v*.exe` 安装包，按向导安装）

## 功能

一个能自定义背景颜色、透明度、字体等外观的简约风格 todo 软件：任务新建、完成、拖拽排序、两层分组（子任务）、图钉置顶、隐私模式、锁定窗口、历史记录都在一块半透明的桌面便签上完成，数据全部保存在本地。

- **半透明悬浮**：无边框窗口透出壁纸，背景色、透明度、字体、字号都能调
- **两层子任务**：鼠标停在任务上，行尾出现加号，一键新建子项；父项加粗、可折叠，点父项圆点整组完成；子项右键「移出分组」可提回顶层（只支持两层，再深会挤成一团）
- **拖拽排序**：每行左侧有专用拖拽手柄（六点图标），按住手柄拖动调整顺序；子项在所属分组内排序，拖到其它主任务行上可换组，不会误拖成顶层；顶层任务拖到其它主任务下半部可加入该组
- **选中复制与编辑**：鼠标在文字上是 I 型光标，按住拖动直接选中文字，`Ctrl+C` 或右键复制；双击文字进入编辑，编辑中右键弹出剪切/复制/粘贴菜单且不会退出编辑，关闭菜单后可继续输入，点别处自动保存
- **图钉置顶**：需要一直看得见时钉在最上层，状态跨重启保持
- **隐私模式**：点眼睛把任务文字换成圆点，录屏、共享屏幕时不泄露内容
- **锁定窗口**：锁上后隐藏圆点、加号和底部栏，防止误编辑、误缩放；Ctrl+L 切换
- **历史记录**：完成和删除的任务进入历史，可批量恢复或彻底清除
- **主题预设**：深空、暖夜、森林、海洋、薰衣草、素白六套，也能保存自己的预设
- **中英双语**：设置里切换中文 / English，重启后生效
- **一键更新**：设置内检查新版本，安装版可直接下载安装
- **托盘常驻**：窗口不占任务栏，关闭后收进系统托盘，左键显示 / 隐藏、右键有设置与退出；再次启动会唤回已有窗口，不会双开
- **开机自启**：设置里一键开关，随 Windows 启动；源码运行与安装版都可用

| 主界面：两层子任务，右上角图钉 / 隐私 / 锁定 | 低透明度下能看到壁纸 |
|:---:|:---:|
| <img src="docs/img/main.png" width="280"> | <img src="docs/img/low-opacity.png" width="280"> |
| **已完成栏可展开、恢复任务** | **设置界面，可自定义外观** |
| <img src="docs/img/completed-panel.png" width="280"> | <img src="docs/img/settings.png" width="280"> |
| **拖动左侧手柄调整顺序、换分组** | **锁定后很简约，移入鼠标点右上角锁头解锁** |
| <img src="docs/img/drag-sort.png" width="280"> | <img src="docs/img/locked.png" width="280"> |
| **隐私模式：一键隐藏任务内容** | **历史任务：批量恢复或彻底删除** |
| <img src="docs/img/privacy.png" width="280"> | <img src="docs/img/history.png" width="280"> |

## 安装

需要 Python 3.10+(在 3.13 上开发)。

```bash
python -m pip install -r requirements.txt
```

## 运行

```bash
python main.py
```

首次运行会在 `%APPDATA%\MyToDo\tasks.json` 创建数据文件。如果用过早期版本（数据存在程序目录的 `.sticky_tasks` 里），首次启动会自动复制到新位置，原文件保留。

## 使用

1. [下载 Windows 版](https://github.com/JinmyYang/MyToDo/releases/latest) 的 `MyToDo-Setup-v*.exe` 安装包
2. 双击安装包按向导安装（仅当前用户，不需要管理员权限）
3. 从开始菜单或桌面快捷方式启动，任务数据保存在 `%APPDATA%\MyToDo`
4. 软件内「设置 → 检查更新」可一键更新；卸载走 Windows「设置 → 应用」或安装目录下的 `unins000.exe`，卸载时可选是否删除数据

## 测试

```bash
# 全部测试(数据层单测 + GUI 冒烟)
python -m pytest tests/ -v

# 仅数据层
python -m pytest tests/test_task_store.py -v

# GUI 冒烟(无界面,不弹窗)
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_gui_smoke.py -v
```

测试覆盖数据持久化、损坏文件恢复、外观设置以及主要 GUI 交互流程。

## 技术栈

- **Python 3.13** + **PySide6 6.11**(Qt for Python)
- 数据持久化:JSON(`tasks.json` / `settings.json`,位于 `%APPDATA%\MyToDo`)
- 打包:PyInstaller(`mytodo.spec`)→ 安装器:Inno Setup 6(`mytodo.iss`)
- 测试:pytest

## 目录结构

```
MyToDo/
├── main.py                  # 入口
├── requirements.txt
├── assets/
│   └── icon.ico             # 应用图标
├── installer/
│   └── ChineseSimplified.isl # 安装向导简体中文语言包
├── mytodo.iss               # Inno Setup 安装脚本
├── mytodo.spec              # PyInstaller 打包配置
├── version_info.txt         # exe 版本信息(右键属性可见)
├── docs/                    # 官网(GitHub Pages)
├── sticky_tasks/
│   ├── app_paths.py         # 数据目录、旧数据迁移
│   ├── app_settings.py      # 外观设置模型与主题派生
│   ├── auto_start.py        # 开机自启(HKCU Run 项)
│   ├── task_store.py        # 数据层(Task / TaskStore,含两层父子关系)
│   ├── json_io.py           # 原子文件写入
│   ├── i18n.py              # 中英文案表
│   ├── updater.py           # 检查更新与一键更新
│   ├── task_item.py         # 任务行(圆点 + 文本 + 加号 + 折叠箭头 + 拖拽)
│   ├── completed_panel.py   # 已完成面板
│   ├── history_window.py    # 历史任务批量管理窗口
│   ├── settings_dialog.py   # 设置窗口
│   ├── main_window.py       # 主窗口(半透明/无边框/拖动/缩放)
│   ├── single_instance.py   # 单实例锁 + 唤醒通道
│   ├── tray.py              # 系统托盘图标与菜单
│   ├── restart.py           # 切换语言后重启自身
│   └── dialogs.py           # 统一样式中立的弹窗
└── tests/
    ├── test_app_settings.py     # 外观设置测试
    ├── test_app_paths.py        # 数据路径与迁移测试
    ├── test_auto_start.py       # 开机自启测试
    ├── test_docs.py             # 发版版本号一致性检查
    ├── test_i18n.py             # 多语言测试
    ├── test_single_instance.py  # 单实例与唤醒通道测试
    ├── test_task_store.py       # 数据层单测
    ├── test_updater.py          # 检查更新测试
    └── test_gui_smoke.py        # GUI 冒烟测试
```

## 设计要点

- **数据与 UI 分离**:`TaskStore` 不依赖 Qt,可单独测试;UI 只在交互时调用 store。
- **半透明 + 圆角**:窗口 `WA_TranslucentBackground` + 容器 `rgba` 背景,文字保持不透明清晰;圆角外区域透明。
- **拖动**:无边框窗口重写鼠标事件,点标题栏空白处拖动。
- **空任务自清理**:新建留空的任务在失焦/完成时删除,避免空行堆积。
- **单实例**:`QLockFile` 保证同时只跑一个进程,避免两个实例互相覆盖数据文件。
- **原子写入**:先写同目录临时文件再 `os.replace`,崩溃或断电不会留下半个 JSON。

## 许可证

[MIT](LICENSE) © 2026 JinmyYang
