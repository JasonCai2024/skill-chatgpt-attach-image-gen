#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生图环境一键健康探活。

用法:
    python scripts/health_check.py [--target "<落盘目录>"] [--network]

检查项:
    1. Python 版本（>= 3.8）
    2. 技能包关键文件是否齐全（SKILL.md / README.md / INSTALL.md / CHANGELOG.md /
       .env.example / .gitignore / references / scripts）
    3. 浏览器下载目录是否存在且可写
    4. 落盘目标目录是否可用
    5. 可选：chatgpt.com 是否网络可达（--network 或环境变量 HEALTH_CHECK_NETWORK=1）

退出码: 0 = 全部通过（网络项可跳过）；1 = 存在失败项。
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_FILES = [
    "SKILL.md",
    "README.md",
    "INSTALL.md",
    "CHANGELOG.md",
    ".env.example",
    ".gitignore",
]
REQUIRED_DIRS = ["scripts", "references"]
EXPECTED_SCRIPTS = [
    "extract_prompts.py",
    "extract_from_cache.py",
    "contact_sheet.py",
    "land_images.py",
    "pull_clipboard_image.py",
    "health_check.py",
]


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="生图环境健康探活")
    ap.add_argument("--target", default=None, help="落盘目标目录，默认取环境变量 STORYBOARD_IMAGE_TARGET_DIR")
    ap.add_argument("--network", action="store_true", help="额外检查 chatgpt.com 连通性")
    return ap.parse_args()


class Report:
    def __init__(self) -> None:
        self.failed = 0

    def ok(self, name: str, detail: str = "") -> None:
        print(f"[PASS] {name}" + (f" — {detail}" if detail else ""))

    def fail(self, name: str, detail: str = "") -> None:
        self.failed += 1
        print(f"[FAIL] {name}" + (f" — {detail}" if detail else ""))

    def skip(self, name: str, detail: str = "") -> None:
        print(f"[SKIP] {name}" + (f" — {detail}" if detail else ""))


def check_writable_dir(path: Path, label: str, report: Report, create: bool) -> None:
    try:
        if create:
            path.mkdir(parents=True, exist_ok=True)
        if not path.is_dir():
            report.fail(label, f"目录不存在: {path}")
            return
        probe = path / ".health_check_probe.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        report.ok(label, str(path))
    except OSError as exc:
        report.fail(label, f"{path} ({exc})")


def check_target_dir(path: Path, label: str, report: Report) -> None:
    """落盘目录允许尚不存在：只要最近的已存在父目录可写即可，运行时再自动创建。"""
    probe_dir = path
    while not probe_dir.exists() and probe_dir != probe_dir.parent:
        probe_dir = probe_dir.parent
    if not probe_dir.is_dir():
        report.fail(label, f"找不到可用的父目录: {path}")
        return
    try:
        probe = probe_dir / ".health_check_probe.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        report.fail(label, f"{probe_dir} 不可写 ({exc})")
        return
    if path.exists():
        report.ok(label, str(path))
    else:
        report.ok(label, f"{path}（尚不存在，父目录可写，运行时自动创建）")


def check_clipboard_api(report: Report) -> None:
    """剪贴板保存路线依赖 Win32 剪贴板 API；探一下关键入口是否可用。"""
    if sys.platform != "win32":
        report.fail("Windows 剪贴板 API", f"当前平台 {sys.platform}，剪贴板路线不可用")
        return
    try:
        import ctypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        seq = int(user32.GetClipboardSequenceNumber())
        png_id = int(user32.RegisterClipboardFormatW("PNG"))
        if png_id == 0:
            report.fail("Windows 剪贴板 API", "RegisterClipboardFormatW(\"PNG\") 返回 0")
            return
        report.ok("Windows 剪贴板 API", f"序号 {seq}，PNG 格式号 {png_id}")
    except Exception as exc:  # noqa: BLE001
        report.fail("Windows 剪贴板 API", f"{type(exc).__name__}: {exc}")


def check_cache_dirs(report: Report) -> None:
    """缓存提取路线依赖 Chromium 磁盘缓存目录可读。

    ChatGPT 把生成图以 image/png 从 /backend-api/estuary/content 返回，
    响应体字节落在浏览器缓存里。缓存目录缺失说明浏览器换了 profile 或没落盘，
    此时应改用剪贴板路线。
    """
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    if not appdata:
        report.fail("Chromium 缓存目录", "APPDATA 环境变量未设置")
        return
    candidates = [
        appdata / "MiniMax" / "Partitions" / "mavis-browser" / "Cache" / "Cache_Data",
        appdata / "Antigravity" / "Partitions",
    ]
    hits = []
    for path in candidates:
        if path.is_dir():
            if path.name == "Cache_Data":
                hits.append(str(path))
            else:
                hits.extend(str(p) for p in sorted(path.glob("*/Cache/Cache_Data")) if p.is_dir())
    if not hits:
        report.fail("Chromium 缓存目录", f"未找到可读缓存目录（查过 {candidates[0]}），缓存提取路线不可用")
        return
    report.ok("Chromium 缓存目录", f"{len(hits)} 个：" + "; ".join(hits[:3]))


def check_network(report: Report) -> None:
    import urllib.error
    import urllib.request

    url = "https://chatgpt.com/"
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=10) as response:
            report.ok("chatgpt.com 可达", f"HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        report.ok("chatgpt.com 可达", f"HTTP {exc.code}（网络通，服务有响应）")
    except Exception as exc:  # noqa: BLE001
        report.fail("chatgpt.com 可达", f"{type(exc).__name__}: {exc}")


def main() -> int:
    args = parse_args()
    report = Report()

    print("=== skill-chatgpt-attach-image-gen 健康探活 ===\n")

    if sys.version_info >= (3, 8):
        report.ok("Python 版本", ".".join(str(p) for p in sys.version_info[:3]))
    else:
        report.fail("Python 版本", f"{sys.version.split()[0]} < 3.8")

    missing = [name for name in REQUIRED_FILES if not (ROOT / name).is_file()]
    if missing:
        report.fail("技能包文件", "缺失: " + ", ".join(missing))
    else:
        report.ok("技能包文件", f"{len(REQUIRED_FILES)} 个关键文件齐全")

    missing_dirs = [name for name in REQUIRED_DIRS if not (ROOT / name).is_dir()]
    if missing_dirs:
        report.fail("技能包目录", "缺失: " + ", ".join(missing_dirs))
    else:
        report.ok("技能包目录", ", ".join(REQUIRED_DIRS))

    missing_scripts = [name for name in EXPECTED_SCRIPTS if not (ROOT / "scripts" / name).is_file()]
    if missing_scripts:
        report.fail("脚本文件", "缺失: " + ", ".join(missing_scripts))
    else:
        report.ok("脚本文件", ", ".join(EXPECTED_SCRIPTS))

    downloads_env = os.environ.get("CHATGPT_DOWNLOAD_DIR")
    downloads = Path(downloads_env).expanduser() if downloads_env else Path.home() / "Downloads"
    check_writable_dir(downloads, "浏览器下载目录", report, create=False)

    check_cache_dirs(report)

    target_env = os.environ.get("STORYBOARD_IMAGE_TARGET_DIR")
    if args.target:
        target = Path(args.target).expanduser()
    elif target_env:
        target = Path(target_env).expanduser()
    else:
        target = ROOT / "attachments"
    check_target_dir(target, "落盘目标目录", report)

    check_clipboard_api(report)

    want_network = args.network or os.environ.get("HEALTH_CHECK_NETWORK", "0") == "1"
    if want_network:
        check_network(report)
    else:
        report.skip("chatgpt.com 可达", "加 --network 或设 HEALTH_CHECK_NETWORK=1 启用")

    print()
    if report.failed:
        print(f"探活结果: {report.failed} 项未通过，请先修复再开始生图。")
        return 1
    print("探活结果: 全部通过，可以开始生图。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
