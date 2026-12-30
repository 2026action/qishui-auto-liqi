# -*- coding: utf-8 -*-
"""李琦修改版 · Windows 便携包构建脚本（内嵌 Python 免安装方案）。

用法（在项目根目录执行）：
    .venv\\Scripts\\python.exe build_portable.py

流程：
  1. 下载并解压官方 Python 3.12.3 embeddable zip 到 dist/汽水音乐自动化/python/
  2. 从当前 .venv 复制 site-packages（剔除 pip / setuptools / wheel / __pycache__）
  3. 复制源码、assets、platform-tools（ADB）并生成默认配置
  4. 生成纯 ASCII 一键启动脚本（CRLF，避免中文编码坑）、驱动说明、使用说明.txt
  5. 实测导入运行库与启动网页控制台（验证通过后清理测试残留再打包 zip）
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent
DIST_ROOT = SRC / "dist"
DIST = DIST_ROOT / "汽水音乐自动化"
PYTHON_DIR = DIST / "python"
PYTHON = PYTHON_DIR / "python.exe"

APP_VERSION = "1.4.0"
TAG = "liqi"
ZIP_PATH = DIST_ROOT / f"qishui-music-automation-v{APP_VERSION}-portable-{TAG}.zip"

CACHE_DIR = Path(os.environ.get("TEMP", str(SRC))) / "qishui-portable-build"
PY_EMBED_URL = "https://www.python.org/ftp/python/3.12.3/python-3.12.3-embed-amd64.zip"
PY_EMBED_ZIP = CACHE_DIR / "python-3.12.3-embed-amd64.zip"
GOOGLE_USB_URL = "https://dl.google.com/android/repository/usb_driver_r13-windows.zip"
GOOGLE_USB_ZIP = CACHE_DIR / "usb_driver_r13-windows.zip"

VCRT_DLLS = ["msvcp140.dll", "concrt140.dll", "vcruntime140.dll", "vcruntime140_1.dll"]
VENV_SP = SRC / ".venv" / "Lib" / "site-packages"

# 复制 site-packages 时排除的包（运行不需要 pip/setuptools）
SKIP_SP_NAMES = {
    "pip", "setuptools", "wheel", "pkg_resources", "_distutils_hack",
}

DEFAULT_PROFILE = {
    "platform": "android",
    "name": "",
    "width": 0,
    "height": 0,
    "ocr_width": 720,
    "adb": "",
    "serial": "",
    "ios_wda": "http://127.0.0.1:8100",
    "ios_bundle": "com.soda.music",
}
DEFAULT_PROFILE["profiles"] = {
    "android": dict(DEFAULT_PROFILE),
    "ios": dict(DEFAULT_PROFILE),
}

# 注意：bat 内容全部使用纯英文 ASCII，配合 CRLF，彻底杜绝中文编码吞换行问题
BAT_TEMPLATE = """@echo off
chcp 65001 >nul
setlocal
title Qishui Music Automation
cd /d "%~dp0"
set "PATH=%~dp0;%~dp0python;%~dp0python\\Scripts;%~dp0platform-tools;%PATH%"
if not exist "%~dp0python\\python.exe" (
  echo [ERROR] Bundled Python not found. Please extract the whole zip again.
  pause
  exit /b 1
)
"%~dp0python\\python.exe" "%~dp0launcher.py"{ARGS}
if errorlevel 1 pause
"""

IPHONE_DRIVER_BAT = """@echo off
chcp 65001 >nul
cd /d "%~dp0..\\.."
".\\python\\python.exe" "launcher.py" --install-iphone-driver
pause
"""

ANDROID_DRIVER_BAT = """@echo off
chcp 65001 >nul
cd /d "%~dp0..\\.."
".\\python\\python.exe" "launcher.py" --android-driver-help
pause
"""

GUIDE_TXT = f"""汽水音乐自动化（李琦修改版）· 便携版使用说明
====================================================

【便携版特点】
  本包已内置 Python 3.12.3 运行环境、ADB 手机驱动工具和全部依赖库，
  解压后不需要安装 Python、不需要安装 ADB、不需要 pip 安装任何库。

【电脑与手机要求】
  · 电脑：Windows 10 / 11（64 位）
  · 安卓手机：Android 7.0 以上，开启 USB 调试
  · iPhone：iOS 27.0+ 可免签直连（电脑需安装 Apple 驱动 / iTunes）；
            iOS 17.0–26.x 需在控制台内按向导安装并续签 WDA；
            iOS 16 及以下暂不支持。

【第一次使用】
  1. 把整个 zip 完整解压到桌面或 D 盘（例如 D:\\Qishui）。
     不要直接在压缩包里双击运行，也尽量不要放进 C:\\Program Files（系统目录无写权限）。
  2. 双击「一键启动.bat」（或「双击启动.bat」）。
  3. 首次会先做环境与驱动自检，并弹出连接小提示：输入 1（安卓）或 2（iPhone）查看说明，
     或直接按回车跳过。之后黑窗口会保持打开，浏览器自动弹出控制台页面。
     （黑窗口就是程序本体，挂机期间不要关闭它！）
  4. 在网页左上角选择 Android（或 iPhone），点击「读取当前设备」。
  5. 手机打开汽水音乐进入免费听任务广告页，点网页上的「开始」即可。
     默认自动停止上限为 30 天，跑满后自动停止并恢复手机音量。

【停止与完全退出】
  · 网页点「停止」：暂停任务并恢复手机音量，后台窗口仍保留，之后可再次点「开始」。
  · 完全退出程序：建议先在网页点「停止」，再去关闭黑色的命令行窗口。
    （只关闭浏览器标签页并不会停止后台挂机！）

【本修改版改进】
  · 自动识别并关闭误触广告「反馈」弹出的「我不想看」面板，不再卡死。
  · 修复极速模式下反馈面板落在扫描盲区的问题。
  · 连续约 90 秒找不到可点按钮时自动按返回键脱困。
  · 跑满 30 天自动停止时界面提示「30天任务完成」。
  · 修改版制作：李琦。

【常见问题】
  · 安卓读不到设备：
      ① 手机先解锁亮屏，拔掉 USB 线重新插；
      ② 看手机屏幕有没有「是否允许 USB 调试」，勾选始终允许并点确定（没弹窗多插拔两次或换 USB 口）；
      ③ 小米/红米需同时开启「USB 调试（安全设置）」；
      ④ 设备管理器里 ADB 接口有黄色感叹号时，安装手机厂商官方助手或 drivers\\Android 内驱动。
  · 双击黑窗口一闪而过 / 提示运行库损坏：
      多半是杀毒软件拦截了 python 目录里的 dll，请把解压文件夹加入杀毒白名单后重新解压。
  · 端口被占用：程序会自动顺延更换端口，以黑色窗口里打印的 http://127.0.0.1:端口 为准。
  · 想重新运行环境自检：双击「环境自检.bat」。
  · 想重新查看手机连接向导：双击「连接向导.bat」。

【数据与隐私】
  所有截图和识别均在本机完成，不上传任何图片或账号信息。
  你的 30 天进度保存在本目录 vip_state.json（首次运行自动生成）。
  包内已重置为全新默认状态，不含打包者的进度或设备信息。

【使用许可】
  仅限个人学习、研究与非商业使用，禁止销售或商业部署。
  完整条款见包内 LICENSE 文件。
"""


def log(msg: str) -> None:
    print(msg, flush=True)


def write_bat(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="ascii", newline="\r\n") as f:
        f.write(text)


def write_utf8_bom(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8-sig")


def ignore_sp(dir_path, names):
    skipped = set()
    for name in names:
        low = name.lower()
        full = Path(dir_path) / name
        if name == "__pycache__" or name.endswith(".pyc"):
            skipped.add(name)
            continue
        # 顶层过滤 pip / setuptools / wheel / pkg_resources 及其 dist-info
        if full.parent == VENV_SP and (
            name in SKIP_SP_NAMES or any(low.startswith(p + "-") for p in SKIP_SP_NAMES)
        ):
            skipped.add(name)
    return skipped


def prepare_python() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if not PY_EMBED_ZIP.exists():
        log("download  Python 3.12.3 embeddable ...")
        subprocess.run(
            ["curl.exe", "-L", "--silent", "--show-error", "--fail", "--connect-timeout", "20", "--max-time", "180",
             "-o", str(PY_EMBED_ZIP), PY_EMBED_URL],
            check=True,
        )
    log("extract   Python runtime -> python/")
    with zipfile.ZipFile(PY_EMBED_ZIP) as z:
        z.extractall(PYTHON_DIR)

    log("copy      site-packages from .venv (no pip/cache) ...")
    target_sp = PYTHON_DIR / "Lib" / "site-packages"
    target_sp.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(VENV_SP, target_sp, ignore=ignore_sp)

    # 配置 ._pth：让 site-packages、上级目录（放 .py 源码）都进入 sys.path，并启用 import site
    pth_files = list(PYTHON_DIR.glob("python*._pth"))
    if not pth_files:
        raise RuntimeError("嵌入式 Python 中找不到 ._pth 文件")
    pth = pth_files[0]
    pth.write_text(
        "python312.zip\n.\nLib\\site-packages\n..\n\nimport site\n",
        encoding="ascii",
    )

    sys32 = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32"
    for dll in VCRT_DLLS:
        src = sys32 / dll
        dst = PYTHON_DIR / dll
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)


def copy_sources_and_assets() -> None:
    for name in (
        "qishui_gui.py", "qishui_auto.py", "ios_core.py",
        "ios_wda.py", "wda_runner.py", "launcher.py",
        "requirements.txt", "LICENSE", "CHANGELOG.md",
        "THIRD_PARTY_NOTICES.md", "README.md",
    ):
        src = SRC / name
        if src.exists():
            shutil.copy2(src, DIST / name)

    shutil.copytree(SRC / "assets", DIST / "assets")

    # 复制 ADB platform-tools
    if not (SRC / "platform-tools" / "adb.exe").exists():
        raise RuntimeError("项目根目录缺少 platform-tools/adb.exe，无法内嵌 ADB")
    shutil.copytree(SRC / "platform-tools", DIST / "platform-tools")

    # 全新默认设备配置（不携带打包者手机信息）
    (DIST / "device_profile.json").write_text(
        json.dumps(DEFAULT_PROFILE, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def prepare_launchers_and_docs() -> None:
    write_bat(DIST / "一键启动.bat", BAT_TEMPLATE.format(ARGS=""))
    write_bat(DIST / "双击启动.bat", BAT_TEMPLATE.format(ARGS=""))
    write_bat(DIST / "环境自检.bat", BAT_TEMPLATE.format(ARGS=" --check"))
    write_bat(DIST / "连接向导.bat", BAT_TEMPLATE.format(ARGS=" --setup"))
    write_utf8_bom(DIST / "使用说明.txt", GUIDE_TXT)

    write_bat(DIST / "drivers" / "iPhone" / "安装iPhone驱动.bat", IPHONE_DRIVER_BAT)
    write_bat(DIST / "drivers" / "Android" / "安卓USB驱动说明.bat", ANDROID_DRIVER_BAT)
    write_utf8_bom(
        DIST / "drivers" / "驱动说明.txt",
        "驱动说明\r\n========\r\n"
        "安卓：adb 已内置，无需安装 ADB。若设备管理器有黄色感叹号，安装手机厂商官方助手（小米/华为/OPPO/vivo 等）。\r\n"
        "      drivers\\Android\\google_usb 内附 Google 通用 USB 驱动（仅 Pixel / Nexus 或部分通用机型用）。\r\n"
        "iPhone：Windows 需安装 Apple Mobile Device Service（安装 Apple 官方 iTunes 或 Apple Devices 即可获得）。\r\n"
        "      可双击 iPhone\\安装iPhone驱动.bat 让程序调用 winget 自动安装。\r\n",
    )

    # Google USB 驱动：联网能下就放进去，超时跳过不阻塞打包
    try:
        if not GOOGLE_USB_ZIP.exists():
            log("download  Google USB driver (optional) ...")
            subprocess.run(
                ["curl.exe", "-L", "--silent", "--show-error", "--fail", "--connect-timeout", "8", "--max-time", "25",
                 "-o", str(GOOGLE_USB_ZIP), GOOGLE_USB_URL],
                check=True, capture_output=True,
            )
        gdir = DIST / "drivers" / "Android" / "google_usb"
        gdir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(GOOGLE_USB_ZIP) as z:
            for info in z.infolist():
                if not info.filename.startswith("usb_driver/") or info.is_dir():
                    continue
                rel = info.filename[len("usb_driver/"):]
                if rel:
                    (gdir / rel).parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as r, (gdir / rel).open("wb") as w:
                        shutil.copyfileobj(r, w)
        log("ok        Google USB driver bundled")
    except Exception as exc:
        log(f"warn      Google USB driver skipped: {exc}")

    manifest = {
        "name": "汽水音乐自动脚本（李琦修改版）",
        "version": APP_VERSION,
        "edition": "portable",
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    (DIST / "version.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def clean_runtime_junk() -> None:
    for name in (
        "vip_state.json", "audio_state.json", "device_profile.local.json",
        "device_profile.broken.json", "debug_frame.jpg", "debug_clicks",
        "support", "__pycache__",
    ):
        p = DIST / name
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        elif p.exists():
            p.unlink()
    for p in list(DIST.rglob("__pycache__")):
        shutil.rmtree(p, ignore_errors=True)
    for p in list(DIST.rglob("*.pyc")):
        try:
            p.unlink()
        except OSError:
            pass
    for p in DIST.glob("*.log"):
        try:
            p.unlink()
        except OSError:
            pass
    # 恢复干净默认 device_profile.json
    (DIST / "device_profile.json").write_text(
        json.dumps(DEFAULT_PROFILE, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def test_portable() -> None:
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(PYTHON_DIR), str(DIST / "platform-tools"), env.get("PATH", "")])
    env["PYTHONUTF8"] = "1"

    log("test 1/2  导入 cv2 / onnxruntime / rapidocr / pymobiledevice3 ...")
    code = (
        "import sys; print('sys.path[0]=', sys.path[0]); "
        "import cv2, numpy, onnxruntime, rapidocr_onnxruntime, pymobiledevice3, cryptography; "
        "print('IMPORTS_OK')"
    )
    r = subprocess.run([str(PYTHON), "-c", code], cwd=str(DIST), env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    log((r.stdout or "").strip()[-600:])
    if r.returncode != 0 or "IMPORTS_OK" not in (r.stdout or ""):
        raise RuntimeError("便携环境依赖导入失败：\n" + (r.stderr or "")[-2000:])

    log("test 2/2  实测启动网页控制台 (端口 18888) ...")
    tenv = dict(env)
    tenv["QISHUI_PORT"] = "18888"
    run_cmd = (
        "import webbrowser, runpy, sys; "
        "webbrowser.open = lambda *a, **k: True; "
        "sys.argv = ['qishui_gui.py']; "
        f"runpy.run_path(r'{DIST / 'qishui_gui.py'}', run_name='__main__')"
    )
    proc = subprocess.Popen(
        [str(PYTHON), "-c", run_cmd],
        cwd=str(DIST), env=tenv,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )
    ok = False
    try:
        deadline = time.time() + 90
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                import urllib.request as ur
                with ur.urlopen("http://127.0.0.1:18888/", timeout=3) as resp:
                    html = resp.read().decode("utf-8", errors="replace")
                    if resp.status == 200 and "李琦" in html and "汽水音乐" in html:
                        ok = True
                        log(f"ok        网页返回 200，页面标题/署名验证通过 (html len={len(html)})")
                        break
            except Exception:
                time.sleep(2)
        if not ok:
            raise RuntimeError("便携版网页控制台未能在 90 秒内正常响应")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        time.sleep(2)

    clean_runtime_junk()
    log("ok        测试残留已清理（vip_state / 截图 / pycache / 设备配置已还原）")


def build_zip() -> None:
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    count = 0
    log("zip       正在压缩（文件较多，请稍等）...")
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        for path in sorted(DIST.rglob("*")):
            if not path.is_file():
                continue
            arc = Path(DIST.name) / path.relative_to(DIST)
            z.write(path, arc.as_posix())
            count += 1
    size_mb = ZIP_PATH.stat().st_size / 1024 / 1024
    log(f"SUCCESS   {count} files, {size_mb:.1f} MB -> {ZIP_PATH}")


def main() -> None:
    if not VENV_SP.is_dir():
        raise SystemExit("找不到 .venv/Lib/site-packages，请先在项目目录建好 .venv 并安装依赖。")
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir(parents=True)
    prepare_python()
    copy_sources_and_assets()
    prepare_launchers_and_docs()
    clean_runtime_junk()
    test_portable()
    build_zip()


if __name__ == "__main__":
    main()
