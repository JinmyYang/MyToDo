# CLAUDE.md

本文件是 Claude Code 在本仓库工作时的项目指南。Claude 每次会话都会自动读取它。

## 项目概述

project0711 — **MyToDo**，一个**桌面任务便签软件**(本地运行,Windows 自用)。

- 半透明、无边框、普通窗口层级(非置顶),能看到壁纸
- 点加号创建任务,双击任务文字编辑
- 点任务左侧小圆点 → 任务从桌面消失并标记完成 → 进入"已完成"隐藏栏
- 支持两层分组:鼠标停在任务行上,行尾出现加号,点它新建子项(已有任务靠拖拽换组),父项可折叠子项
- 已完成栏可展开,一键把任务恢复回主列表
- 删除任务进入历史任务,可批量恢复或永久删除
- 外观可自定义(主题/字体/字号/透明度),支持保存预设
- 锁定模式隐藏编辑控件,避免误操作
- 数据持久化到 JSON,关掉重开任务还在(不过夜刷新)
- 设置窗口内可检查更新(对接 GitHub Releases,仓库地址待发布时填写)
- 不需要用户管理、不需要每日重置

- **状态**: 开发中
- **维护**: 一人项目

## 技术栈

- 语言: Python 3.13
- GUI 框架: PySide6 (Qt for Python) 6.11
- 数据持久化: JSON 文件(存于 `%APPDATA%\MyToDo\tasks.json`,原子写入;旧便携版 `.sticky_tasks` 会自动迁入)
- 版本与名称: `sticky_tasks/__init__.py` 中的 `APP_NAME` / `APP_VERSION`(发 Release 时 tag 用 v{版本号})
- 测试: pytest
- 包管理: pip + requirements.txt

## 目录结构

```
project0711/
├── CLAUDE.md            # 本文件
├── README.md            # 功能与使用说明(用户视角)
├── requirements.txt
├── assets/
│   └── icon.ico             # 应用图标
├── main.py              # 入口:启动 QApplication + MainWindow(含崩溃日志钩子)
├── sticky_tasks/        # 应用包
│   ├── __init__.py          # APP_NAME / APP_VERSION
│   ├── app_paths.py         # 数据/日志等路径解析
│   ├── app_settings.py      # 外观设置模型与主题派生
│   ├── updater.py           # 检查更新(GitHub Releases API,仓库地址待填)
│   ├── task_store.py        # 数据层:Task / TaskStore(增删、完成、恢复、层级、JSON 持久化)
│   ├── json_io.py           # 原子文件写入
│   ├── task_item.py         # UI:单个任务项(圆点 + 可编辑文本 + 缩进/折叠箭头)
│   ├── completed_panel.py   # UI:已完成面板(恢复任务)
│   ├── history_window.py    # UI:历史任务批量管理窗口
│   ├── settings_dialog.py   # UI:外观设置窗口
│   └── main_window.py       # UI:主窗口(半透明/无边框/拖动/缩放/列表/加号)
└── tests/
    ├── test_app_paths.py    # 路径解析测试
    ├── test_app_settings.py # 外观设置测试
    ├── test_updater.py      # 检查更新测试
    ├── test_task_store.py   # 数据层单元测试
    └── test_gui_smoke.py    # GUI 冒烟测试(offscreen 平台)
```

## 常用命令

```bash
# 安装依赖
python -m pip install -r requirements.txt

# 运行(开发模式)
python main.py

# 运行测试(用 -m 确保 sticky_tasks 包可被 import)
python -m pytest tests/ -v

# 只跑数据层单测
python -m pytest tests/test_task_store.py -v

# 无界面冒烟测试(GUI 逻辑,不弹窗)
QT_QPA_PLATFORM=offscreen python -m pytest tests/test_gui_smoke.py -v
```

## 架构要点

- **数据与 UI 分离**:`TaskStore` 只管数据和持久化,不依赖 Qt UI;`MainWindow` 持有 store 并在 UI 交互时调用它。这使数据层可单独单测。
- **任务对象同一引用**:`TaskItem.task` 与 `store.tasks` 中的对象是同一个,UI 改文本时本地与 store 同步。
- **两层树的存法**:任务仍是一维数组,父子关系靠 `Task.parent_id`;数组顺序即树序(父项后紧跟子项),
  父项由"前面最近的顶层任务"推导。层级上限 2(`MAX_DEPTH`),`_normalize_tree()` 在加载时把
  父项已完成/已删除、层级超限、父项不存在或互相成环的子项统一拆开,避免出现看不见的孤儿。
- **级联规则**:完成/删除活跃父项会连带活跃子项;恢复父项只带回"同一批完成/删除"的子项(按 `completed_at`/`deleted_at` 判断),
  更早就单独完成或单独删除的子项保持原状(删除活跃父项时,已完成子项留在已完成栏不动)。恢复子项时会先把上级恢复成容器(只带这一个子项),
  兄弟项留在已完成里各自恢复;`restore_many()` 同样会给选中的子项补上上级;历史窗口永久删除只删勾选项(`permanent_delete(..., cascade=False)`)。
- **列表渲染**:布局里始终保留全部活跃行(折叠的子项只是 `setVisible(False)`),因此布局索引与树序
  一一对应,`_sync_tree()` 负责顺序/缩进/折叠箭头/显隐,拖拽和缩进都不用做索引换算。
- **换层级的入口**:行尾加号(新建子项,`store.add(parent_id=...)`)和拖拽(`apply_tree_layout`),
  另有子项右键「移出分组」(`store.unparent()`,提为顶层排在原组后面)。
  子项拖拽 level 恒为 1(只在本组子项内排序,或拖到其它主任务标题行/子项行上显式换组),不会一拖就越界变成顶层;
  顶层任务拖到无可见子项的主任务(空/折叠主任务)下半部也可归入该组。刻意不做"缩进/取消缩进"快捷键命令。
- **完成动作的边界**:空任务被点完成时直接删除,不进已完成栏(避免空任务堆积)。
- **圆点不抢焦点**:`TaskItem.dot` 设 `Qt.NoFocus`,点完成时不会触发文本框的 `editingFinished`,避免完成与保存逻辑冲突。
- **半透明 + 圆角**:窗口 `WA_TranslucentBackground` + 容器 `rgba` 背景,文字保持不透明清晰;圆角外区域透明。
- **简约外观细节**:标题 `JUST DO IT.` 左侧不加装饰圆点;已完成栏不画左侧蓝勾圆标,文字左缘与主列表文字对齐(行左内边距 `56`),恢复按钮自绘几何衔接的逆时针 `rotate-ccw` 矢量箭头,悬停只给柔和浅色底;设置/历史窗口继承 `ui_chrome.FramelessToolWindow`(无边框卡片 + 自定义标题栏 `ChromeTitleBar` + 柔和小叉 `ChromeCloseButton`,关闭即隐藏供主窗口复用),不要用原生深色标题栏(系统关闭悬停是整块大红);主窗口外圈投影用 `QGraphicsBlurEffect` 高斯模糊,不要再用多层外扩环带叠加(会在内沿叠出黑框)。
- **拖动/缩放**:标题栏空白处与列表底部「新建任务」下方空白可按住拖动窗口(Arrow 光标);边缘 10px 内拖动缩放;锁定后禁止拖拽缩放。任务行的文字区(IBeam 光标)左键拖动只做文字框选(Ctrl+C 复制),双击进编辑;只有行左侧专用拖拽手柄(`GripButton`,OpenHand 光标)按住移动才拖拽任务排序/换组,拖拽期间全局保持握拳光标(ClosedHand);行内其它空白为 Arrow 光标,按下不排序也不移动窗口。

## 开发约定

- **语言**: 与用户交流用中文,代码、命令、标识符用英文。
- **代码风格**: 匹配现有文件风格(4 空格缩进、双引号字符串、模块级 docstring)。
- **改动前先看**: 修改既有代码前先读取相关文件,匹配周围风格。
- **不过度工程**: 优先简单可读的实现;这是自用小工具,不引入非必要依赖。
- **验证再报告**: 说"完成"前实际运行过测试;失败就如实说明,不粉饰。

## 发版清单

改版本号时这几处必须同步(`tests/test_docs.py` 会检查前两处,漏了跑测试就报错):

1. `sticky_tasks/__init__.py` — `APP_VERSION`(唯一源头)
2. `docs/index.html` — 下载按钮的 `href`,格式固定为
   `https://github.com/JinmyYang/MyToDo/releases/download/v{版本号}/MyToDo-Setup-v{版本号}.exe`
   页面靠 JS 查最新版,接口被限流(403)时就退回这个写死的链接;忘了改会让用户下到旧版本。
3. `mytodo.iss` — `#define MyAppVersion`
4. `version_info.txt` — `filevers` / `prodvers` / `FileVersion` / `ProductVersion`

打包发布:`python -m PyInstaller mytodo.spec` → `ISCC.exe mytodo.iss`(产物在 `release/`)
→ GitHub Release,tag 用 `v{版本号}`,附件名必须是 `MyToDo-Setup-v{版本号}.exe`
(官网直链和应用内自动更新都按这个名字拼地址,改名会让两者同时失效)。

### 官网与 README 截图(docs/img/)

只在**发新版本之后**才更新截图(开发中途、发版前准备阶段都不要动),且截图必须跟随最新已发布版本
(界面样式、交互细节、设置页底部版本号都要与当期 Release 一致)。
在已发布的对应版本代码上运行 `python scripts/render_docs_screenshots.py`
(offscreen 渲染真实控件,不弹窗、不动真实鼠标、数据写临时目录;8 张场景图,不动 `icon.png`),
检查效果后提交并推送 `master`(GitHub Pages 官网与 README 自动引用)。

## 环境备注

- 操作系统: Windows 11,Shell 为 Git Bash(POSIX 语法)。
  - 路径用正斜杠 `/`,空设备用 `/dev/null` 而非 `NUL`。
  - 环境变量用 `$VAR`,不用 `%VAR%` 或 `$env:VAR`。
- GUI 测试在无头环境用 `QT_QPA_PLATFORM=offscreen`,不弹真实窗口。
- 需要用户亲自执行的命令(如交互式登录),建议用 `! <command>` 在会话中运行。

## Claude 工作约定

- 优先使用专用工具(Read/Edit/Glob/Grep)而非等价的 shell 命令。
- 路径引用用 `file_path:line_number` 格式,便于点击跳转。
- 涉及不可逆或对外的操作前先确认,除非已获明确授权。
- 不确定时先给建议再行动,不要罗列不会采用的方案。
