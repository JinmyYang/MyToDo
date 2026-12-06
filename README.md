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
- **两层子任务**：鼠标停在任务上，行尾出现加号，一键新建子项；父项可折叠，点父项圆点整组完成
- **长按拖拽**：长按任务进入拖拽，拖到别的位置即调整顺序或换分组
- **图钉置顶**：需要一直看得见时钉在最上层，状态跨重启保持
- **隐私模式**：点眼睛把任务文字换成圆点，录屏、共享屏幕时不泄露内容
- **锁定窗口**：锁上后隐藏圆点、加号和底部栏，防止误编辑、误缩放；Ctrl+L 切换
- **历史记录**：完成和删除的任务进入历史，可批量恢复或彻底清除
- **主题预设**：深空、暖夜、森林、海洋、薰衣草、素白六套，也能保存自己的预设
- **中英双语**：设置里切换中文 / English，重启后生效
- **一键更新**：设置内检查新版本，安装版可直接下载安装

| 主界面：两层子任务，右上角图钉 / 隐私 / 锁定 | 低透明度下能看到壁纸 |
|:---:|:---:|
| <img src="docs/img/main.png" width="280"> | <img src="docs/img/low-opacity.png" width="280"> |
| **已完成栏可展开、恢复任务** | **设置界面，可自定义外观** |
| <img src="docs/img/completed-panel.png" width="280"> | <img src="docs/img/settings.png" width="280"> |
| **长按任务可拖动调整顺序** | **锁定后很简约，移入鼠标点右上角锁头解锁** |
| <img src="docs/img/drag-sort.png" width="280"> | <img src="docs/img/locked.png" width="280"> |
| **隐私模式：一键隐藏任务内容** | **历史任务：批量恢复或彻底删除** |
| <img src="docs/img/privacy.png" width="280"> | <img src="docs/img/history.png" width="280"> |

### 子任务（两层分组）

一条任务下面可以挂一层子项，用来做「一级标题 + 二级事项」：

- 鼠标移到任务上，行尾出现小加号 `+`，点一下就在这条任务下面新建子项
- 想把已有任务挪进 / 挪出分组，长按拖到目标位置即可
- 有子项的任务会加粗，右侧多出折叠箭头，点一下折叠或展开（状态会记住）
- 点父项的圆点 = 整组完成；已完成栏里每条任务各占一行，子项标出「↳ 上级任务」
- 恢复父项 = 整组回来；恢复子项会把它的父项一起带回来（否则子项会变成顶层新任务），
  同组其他子项仍留在已完成栏里
- 历史任务窗口按时间平铺，专门有一列「上级任务」标出子项属于哪一组

只支持两层：再深的层级在这么窄的便签里会挤成一团。

## 安装

需要 Python 3.10+(在 3.13 上开发)。

```bash
python -m pip install -r requirements.txt
```

## 运行

```bash
python main.py
```

首次运行会在 `%APPDATA%\MyToDo\tasks.json` 创建数据文件（旧便携版 `.sticky_tasks` 里的数据会自动迁入）。

## 使用

1. [下载 Windows 版](https://github.com/JinmyYang/MyToDo/releases/latest) 的 `MyToDo-Setup-v*.exe` 安装包
2. 双击安装包按向导安装（仅当前用户，不需要管理员权限）
3. 从开始菜单或桌面快捷方式启动，任务数据保存在 `%APPDATA%\MyToDo`
4. 软件内「设置 → 检查更新」可一键更新；卸载走「设置 → 应用」，卸载时可选是否删除数据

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
- 数据持久化:JSON(`%APPDATA%\MyToDo\tasks.json`)
- 安装器:Inno Setup 6(`mytodo.iss`)
- 测试:pytest

## 目录结构

```
project0711/
├── main.py                  # 入口
├── requirements.txt
├── assets/
│   └── icon.ico             # 应用图标
├── installer/
│   └── ChineseSimplified.isl # 安装向导简体中文语言包
├── mytodo.iss               # Inno Setup 安装脚本
├── docs/                    # 官网(GitHub Pages)
├── sticky_tasks/
│   ├── app_paths.py         # 数据目录、旧数据迁移
│   ├── app_settings.py      # 外观设置模型与主题派生
│   ├── task_store.py        # 数据层(Task / TaskStore,含两层父子关系)
│   ├── json_io.py           # 原子文件写入
│   ├── i18n.py              # 中英文案表
│   ├── updater.py           # 检查更新与一键更新
│   ├── task_item.py         # 任务行(圆点 + 文本 + 加号 + 折叠箭头 + 拖拽)
│   ├── completed_panel.py   # 已完成面板
│   ├── history_window.py    # 历史任务批量管理窗口
│   ├── settings_dialog.py   # 设置窗口
│   ├── main_window.py       # 主窗口(半透明/无边框/拖动/缩放)
│   ├── single_instance.py   # 单实例锁
│   ├── restart.py           # 切换语言后重启自身
│   └── dialogs.py           # 统一样式中立的弹窗
└── tests/
    ├── test_app_settings.py # 外观设置测试
    ├── test_app_paths.py    # 数据路径与迁移测试
    ├── test_i18n.py         # 多语言测试
    ├── test_task_store.py   # 数据层单测
    ├── test_updater.py      # 检查更新测试
    └── test_gui_smoke.py    # GUI 冒烟测试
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
