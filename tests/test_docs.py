"""文档与版本号一致性检查:防止发版时漏改某处。"""

from pathlib import Path

from sticky_tasks import APP_VERSION

ROOT = Path(__file__).resolve().parent.parent


def test_site_download_link_matches_app_version():
    """官网下载按钮的兜底直链要跟 APP_VERSION 同步。

    页面靠 JS 查最新版,接口被限流(403)时就退回这个写死的链接;
    发版忘了改这里,限流时用户会下到旧版本。
    """
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert f"MyToDo-Setup-v{APP_VERSION}.exe" in html


def test_installer_version_matches_app_version():
    """Inno Setup 脚本里的版本号要跟 APP_VERSION 同步。"""
    iss = (ROOT / "mytodo.iss").read_text(encoding="utf-8")
    assert f'#define MyAppVersion "{APP_VERSION}"' in iss


def test_exe_version_info_matches_app_version():
    """exe 版本信息(右键属性)要跟 APP_VERSION 同步。"""
    text = (ROOT / "version_info.txt").read_text(encoding="utf-8")
    major, minor, patch = (APP_VERSION.split(".") + ["0", "0", "0"])[:3]
    assert f"filevers=({major}, {minor}, {patch}, 0)" in text
    assert f"prodvers=({major}, {minor}, {patch}, 0)" in text
    full = f"{major}.{minor}.{patch}.0"
    assert f'StringStruct("FileVersion", "{full}")' in text
    assert f'StringStruct("ProductVersion", "{full}")' in text
