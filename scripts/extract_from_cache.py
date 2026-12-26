#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Chromium/Electron 磁盘缓存中提取 ChatGPT 生成的分镜图，落盘到目标目录。

为什么需要这条路线
------------------
ChatGPT 网页版把生成图通过 ``https://chatgpt.com/backend-api/estuary/content``
以 ``image/png`` 返回，页面再把响应体转成 ``blob:`` URL 渲染。
**响应体字节会落进 Chromium 的 HTTP 磁盘缓存**，于是原始 PNG 就在本地缓存目录里。

这条路线的好处：
  * 不碰剪贴板 —— 不受剪贴板抢占影响，也不要求窗口持有 OS 焦点
  * 不走下载 —— 不会弹 Windows 原生「另存为」框，agent 全程无弹窗
  * 拿到的就是原始 PNG 字节，尺寸与页面上显示的完全一致

用法
----
先列出缓存里所有候选 PNG（按 sha256 去重），再挑目标图落盘：

    # 1) 扫描：打印候选清单（含 sha256 / 尺寸 / 字节数），并把每张导出到 --workdir
    python scripts/extract_from_cache.py --workdir "$env:TEMP\\ep_cache"

    # 2) 目视确认哪张对应哪个分镜后，落盘
    python scripts/extract_from_cache.py --workdir "$env:TEMP\\ep_cache" \\
        --map "57-2=8e7302dca309d38b" --map "57-3=8bfa4ec2d7eb4727" \\
        --target "E:\\\\...\\\\attachments"

也可以一步到位（扫描 + 按 sha 落盘）：

    python scripts/extract_from_cache.py --workdir "$env:TEMP\\ep_cache" \\
        --map "57-2=8e7302dca309d38b" --target "<attachments 目录>"

缓存目录默认按以下顺序扫描（存在才扫）：
  1. %APPDATA%\\MiniMax\\Partitions\\mavis-browser\\Cache\\Cache_Data
  2. %APPDATA%\\<其他 Electron 应用>\\Partitions\\*\\Cache\\Cache_Data
  3. %LOCALAPPDATA%\\Google\\Chrome\\User Data\\Default\\Cache\\Cache_Data
  4. %LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\Default\\Cache\\Cache_Data

落盘规则：
  1. 逐张校验 PNG 魔数头与 IEND 结束块；不合格的候选不写入，只报告。
  2. 目标同名已存在时改写为 _v2 / _v3，保留旧文件。
  3. 落盘后打印 sha256，便于与 manifest 对账。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
from pathlib import Path

PNG_MAGIC = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
PNG_IEND = b"IEND"


def default_cache_dirs() -> list[Path]:
    """按优先级列出候选缓存目录。"""
    appdata = Path(os.environ.get("APPDATA", "")) if os.environ.get("APPDATA") else None
    local = Path(os.environ.get("LOCALAPPDATA", "")) if os.environ.get("LOCALAPPDATA") else None
    dirs: list[Path] = []

    if appdata:
        # Mavis 内置浏览器
        dirs.append(appdata / "MiniMax" / "Partitions" / "mavis-browser" / "Cache" / "Cache_Data")
        # 其它 Electron 应用（Antigravity 等）的分区
        for pattern in ("Antigravity", "Code", "Cursor"):
            root = appdata / pattern / "Partitions"
            if root.is_dir():
                for part in root.iterdir():
                    dirs.append(part / "Cache" / "Cache_Data")
    if local:
        dirs.append(local / "Google" / "Chrome" / "User Data" / "Default" / "Cache" / "Cache_Data")
        dirs.append(local / "Microsoft" / "Edge" / "User Data" / "Default" / "Cache" / "Cache_Data")
    return dirs


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def extract_pngs(data: bytes) -> list[bytes]:
    """从一段缓存文件字节里切出所有完整的 PNG 片段。

    Chromium 的 simple cache 把响应体直接塞在文件中间，前后有元数据，
    所以不能假设 PNG 从偏移 0 开始。逐个魔数定位，再按 IHDR 长度字段与 IEND 校验。
    """
    found: list[bytes] = []
    start = 0
    while True:
        idx = data.find(PNG_MAGIC, start)
        if idx < 0:
            break
        end = data.find(PNG_IEND, idx)
        if end < 0:
            break
        end += 8  # IEND chunk = 4 len + 4 type + 0 data + 4 crc
        chunk = data[idx:end]
        # PNG 结构：0-7 签名 / 8-11 长度 / 12-15 类型 / 16-19 宽 / 20-23 高
        if len(chunk) >= 24 and chunk[12:16] == b"IHDR":
            length = struct.unpack(">I", chunk[8:12])[0]
            if length == 13:  # IHDR 长度必须是 13
                found.append(chunk)
        start = idx + 8
    return found


def scan_cache(workdir: Path) -> dict[str, dict]:
    """扫描缓存目录，返回 {sha256: {dims, bytes, source}}。"""
    workdir.mkdir(parents=True, exist_ok=True)
    found: dict[str, dict] = {}
    for cache_dir in default_cache_dirs():
        if not cache_dir.is_dir():
            print(f"[skip] {cache_dir}")
            continue
        files = [f for f in cache_dir.iterdir() if f.is_file()]
        print(f"[scan] {cache_dir} -> {len(files)} files")
        for f in files:
            try:
                data = f.read_bytes()
            except OSError:
                continue  # 被浏览器锁住的文件跳过
            for png in extract_pngs(data):
                digest = hashlib.sha256(png).hexdigest()
                if digest in found:
                    continue
                dims = png_dimensions(png)
                found[digest] = {"dims": dims, "bytes": len(png), "source": str(f)}
                suffix = f"{dims[0]}x{dims[1]}" if dims else "unknown"
                (workdir / f"{digest[:16]}_{suffix}.png").write_bytes(png)
    return found


def unique_path(target: Path) -> Path:
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    for index in range(2, 1000):
        candidate = target.with_name(f"{stem}_v{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise SystemExit(f"[ERROR] 无法为 {target} 找到可用文件名")


def _dims_match(dims: tuple[int, int] | None, args) -> bool:
    """按 --only 精确尺寸或 --ratio 宽高比筛选候选。

    ChatGPT 偶发输出 1671x941 / 1670x941 这类 1~2 像素宽差异的图，
    用精确尺寸过滤会把它们漏掉。分镜图统一 16:9，按比例筛更稳。
    """
    if dims is None:
        return False
    width, height = dims
    if args.only is not None:
        return f"{width}x{height}" == args.only
    if args.ratio is not None:
        target = float(args.ratio)
        return abs((width / height) - target) <= 0.02
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description="从 Chromium 缓存提取 ChatGPT 分镜图并落盘")
    ap.add_argument("--workdir", required=True, help="缓存图的导出工作目录（临时目录）")
    ap.add_argument("--map", action="append", default=[], help="shot_id=sha16，可重复")
    ap.add_argument("--target", default=None, help="落盘目标目录；未传 --manifest 时给了 --map 就必须给")
    ap.add_argument("--manifest", default=None, help="可选：extract_prompts.py 生成的 manifest.json，自动映射真实 filename 与逐条 target_dir")
    ap.add_argument("--min-bytes", type=int, default=50_000, help="候选 PNG 的最小字节数，滤掉图标")
    ap.add_argument("--only", default=None, help="只显示尺寸为 WxH 的候选，例如 1672x941")
    ap.add_argument(
        "--ratio",
        default=None,
        help="只显示宽高比接近该值的候选，例如 1.778（16:9）。ChatGPT 偶发输出 1671x941 "
        "这类 1~2 像素差异，用比例筛比精确尺寸更稳",
    )
    args = ap.parse_args()

    workdir = Path(args.workdir).expanduser()
    print("[OK] 扫描 Chromium 缓存 ...")
    found = scan_cache(workdir)

    # 只展示像分镜图的候选（统一 16:9 大图）
    candidates = {
        sha: info
        for sha, info in found.items()
        if info["bytes"] >= args.min_bytes and _dims_match(info["dims"], args)
    }
    print(f"\n[OK] 缓存里共 {len(found)} 张唯一 PNG，其中 {len(candidates)} 张符合筛选条件")
    print(f"{'sha256':<18}{'dims':<14}{'bytes':>10}  源文件")
    print("-" * 78)
    for sha, info in sorted(candidates.items(), key=lambda kv: kv[1]["source"]):
        dims = f"{info['dims'][0]}x{info['dims'][1]}" if info["dims"] else "?"
        print(f"{sha[:16]:<18}{dims:<14}{info['bytes']:>10}  {Path(info['source']).name}")

    if not args.map:
        print(f"\n[提示] 候选图已导出到 {workdir}，目视确认后用 --map <shot_id>=<sha16> 落盘。")
        return 0

    manifest_items: dict[str, dict] = {}
    manifest_target_dir: Path | None = None
    if args.manifest:
        mp = Path(args.manifest).expanduser()
        if not mp.is_file():
            print(f"[ERROR] manifest 不存在: {mp}", file=sys.stderr)
            return 2
        mdata = json.loads(mp.read_text(encoding="utf-8-sig"))
        if mdata.get("target_dir"):
            manifest_target_dir = Path(mdata["target_dir"]).expanduser()
        for it in mdata.get("items") or []:
            sid = str(it.get("shot_id") or "").strip()
            if sid:
                manifest_items[sid] = it

    if not args.target and not manifest_target_dir:
        print("[ERROR] 用了 --map 就必须给 --target 或 --manifest", file=sys.stderr)
        return 2

    default_target_dir = Path(args.target).expanduser() if args.target else manifest_target_dir
    assert default_target_dir is not None

    failed = 0
    print(f"\n落盘清单：")
    print(f"{'shot_id':<16}{'目标文件':<24}{'尺寸':<14}{'字节':>10}  SHA256")
    print("-" * 92)
    for item in args.map:
        shot_id, _, sha = item.partition("=")
        shot_id = shot_id.strip()
        matches = list(workdir.glob(f"{sha.strip()}*.png"))
        if not matches:
            print(f"[ERROR] 找不到 sha 前缀 {sha} 的候选图", file=sys.stderr)
            failed += 1
            continue
        data = matches[0].read_bytes()
        if not data.startswith(PNG_MAGIC) or PNG_IEND not in data[-64:]:
            print(f"[ERROR] {matches[0].name} 不是完整 PNG", file=sys.stderr)
            failed += 1
            continue
        m_entry = manifest_items.get(shot_id) or {}
        out_name = str(m_entry.get("filename") or f"{shot_id}.png").strip()
        item_dir = Path(args.target).expanduser() if args.target else (
            Path(m_entry["target_dir"]).expanduser() if m_entry.get("target_dir") else default_target_dir
        )
        item_dir.mkdir(parents=True, exist_ok=True)
        destination = unique_path(item_dir / out_name)
        shutil.copyfile(matches[0], destination)
        dims = png_dimensions(data)
        size = f"{dims[0]}x{dims[1]}" if dims else "?"
        flag = " (改名)" if destination.name != out_name else ""
        print(
            f"{shot_id:<16}{destination.name + flag:<24}{size:<14}{len(data):>10}  "
            f"{hashlib.sha256(data).hexdigest()[:12]}"
        )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
