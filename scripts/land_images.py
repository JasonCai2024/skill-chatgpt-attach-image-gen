#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 Downloads 里下载的图按 manifest 顺序批量落盘到目标目录，并逐张校验 PNG。

用法:
    python scripts/land_images.py --manifest <manifest.json>
                                  [--downloads "C:\\Users\\pc\\Downloads"]
                                  [--target "E:\\Temp\\video_pics"]
                                  [--since "2026-10-31T21:30:00"]
                                  [--move-sources "<归档目录>"]
                                  [--report "<report.json>"]

配对规则:
    候选文件按下载时间升序排列，与 manifest 条目按顺序一一配对。
    用 --since 收窄到本批下载的时间窗，可避免把历史残留文件配进本批。
    候选多于条目时，取最新的 N 个，早出的候选只报告不删除。

落盘规则:
    1. 逐张校验 PNG 魔数头与 IHDR 尺寸；不是 PNG 的候选不写入，只报告。
    2. 目标同名已存在时改写为 _v2 / _v3，保留旧文件。
    3. 一次调用写完整批，不逐张调用，减少桌面端审批打扰。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

PNG_MAGIC = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
PNG_IEND = b"IEND"
# 只排除浏览器明确的「未完成」后缀。
# 注意：ChatGPT 网页版下载落地常常就是 <hash>.tmp，那是真实文件名，不能排除，
# 是否可用一律交给下面的 PNG 魔数 + IEND 完整性校验判断。
INCOMPLETE_SUFFIX = {".crdownload", ".part", ".partial"}


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="批量落盘 ChatGPT 下载的分镜图")
    ap.add_argument("--manifest", required=True, help="extract_prompts.py 生成的 manifest.json")
    ap.add_argument("--downloads", default=None, help="浏览器下载目录，默认取环境变量或 %USERPROFILE%\\Downloads")
    ap.add_argument("--target", default=None, help="落盘目标目录，默认取 manifest 里的 target_dir")
    ap.add_argument("--since", default=None, help="只取该时间之后下载的文件，支持 'YYYY-MM-DD HH:MM:SS' 或 ISO8601")
    ap.add_argument("--move-sources", default=None, help="把下载源文件移动到该归档目录")
    ap.add_argument("--report", default=None, help="把 JSON 报告写到该路径")
    return ap.parse_args()


def parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise SystemExit(f"[ERROR] 无法解析 --since 时间: {value}")


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    if len(data) < 24 or data[12:16] != b"IHDR":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def unique_path(target: Path) -> Path:
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    for index in range(2, 1000):
        candidate = target.with_name(f"{stem}_v{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise SystemExit(f"[ERROR] 无法为 {target} 找到可用文件名")


def main() -> int:
    args = parse_args()

    manifest_path = Path(args.manifest).expanduser()
    if not manifest_path.is_file():
        print(f"[ERROR] manifest 不存在: {manifest_path}", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    items = manifest.get("items") or []
    if not items:
        print("[ERROR] manifest 里没有可落盘条目", file=sys.stderr)
        return 2

    if args.downloads:
        downloads = Path(args.downloads).expanduser()
    else:
        env_dir = os.environ.get("CHATGPT_DOWNLOAD_DIR")
        if env_dir:
            downloads = Path(env_dir).expanduser()
        else:
            downloads = Path.home() / "Downloads"
    if not downloads.is_dir():
        print(f"[ERROR] 下载目录不存在: {downloads}", file=sys.stderr)
        return 2

    target_dir = Path(args.target).expanduser() if args.target else Path(manifest["target_dir"]).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)

    since = parse_since(args.since)
    candidates = []
    for path in downloads.iterdir():
        if not path.is_file():
            continue
        if path.suffix.lower() in INCOMPLETE_SUFFIX:
            continue
        stat = path.stat()
        if stat.st_size <= 0:
            continue
        mtime = datetime.fromtimestamp(stat.st_mtime)
        if since is not None and mtime < since:
            continue
        candidates.append((mtime, path))
    candidates.sort(key=lambda pair: pair[0])

    valid = []
    rejected = []
    for mtime, path in candidates:
        data = path.read_bytes()
        if not data.startswith(PNG_MAGIC):
            rejected.append({"source": str(path), "reason": "不是 PNG 文件（魔数头不匹配）"})
            continue
        if PNG_IEND not in data[-64:]:
            rejected.append({"source": str(path), "reason": "PNG 不完整（缺少 IEND 结束块，可能未下载完）"})
            continue
        valid.append((mtime, path, data))

    if len(valid) < len(items):
        print(
            f"[ERROR] 下载目录里可用文件只有 {len(valid)} 个，"
            f"但 manifest 需要 {len(items)} 张。请补下载缺失分镜，或用 --since 收窄时间窗。",
            file=sys.stderr,
        )
        for item in items[len(valid):]:
            print(f"        缺少: {item['shot_id']} -> {item['filename']}", file=sys.stderr)
        for row in rejected:
            print(f"        无效: {row['source']} — {row['reason']}", file=sys.stderr)
        return 3

    ignored = valid[: len(valid) - len(items)]
    used = valid[len(valid) - len(items):]

    results = []
    failures = []
    archive_dir = Path(args.move_sources).expanduser() if args.move_sources else None
    if archive_dir:
        archive_dir.mkdir(parents=True, exist_ok=True)

    for item, (mtime, source, data) in zip(items, used):
        try:
            item_dir = Path(args.target).expanduser() if args.target else (
                Path(item["target_dir"]).expanduser() if item.get("target_dir") else target_dir
            )
            item_dir.mkdir(parents=True, exist_ok=True)
            destination = unique_path(item_dir / item["filename"])
            destination.write_bytes(data)
        except OSError as exc:
            failures.append(
                {"shot_id": item["shot_id"], "source": str(source), "reason": f"写入失败: {exc}"}
            )
            continue
        dimensions = png_dimensions(data)
        results.append(
            {
                "shot_id": item["shot_id"],
                "source": str(source),
                "target": str(destination),
                "renamed": destination.name != item["filename"],
                "bytes": len(data),
                "width": dimensions[0] if dimensions else None,
                "height": dimensions[1] if dimensions else None,
                "sha256": hashlib.sha256(data).hexdigest(),
                "downloaded_at": mtime.isoformat(timespec="seconds"),
            }
        )

    moved = []
    if archive_dir:
        for _, source, _ in used:
            if not source.exists():
                continue
            destination = archive_dir / source.name
            shutil.move(str(source), str(destination))
            moved.append(str(destination))

    report = {
        "target_dir": str(target_dir),
        "downloads": str(downloads),
        "since": since.isoformat(timespec="seconds") if since else None,
        "landed": results,
        "failed": failures,
        "rejected_sources": rejected,
        "ignored_older_candidates": [str(p) for _, p, _ in ignored],
        "archived_sources": moved,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }

    print(f"[OK] 目标目录 : {target_dir}")
    print(f"[OK] 已落盘   : {len(results)} 张")
    if failures:
        print(f"[!!] 失败     : {len(failures)} 张")
    if rejected:
        print(f"[!!] 无效文件 : {len(rejected)} 个（已跳过，需重下）")
    if ignored:
        print(f"[--] 忽略较早候选 : {len(ignored)} 个（未删除）")
    if moved:
        print(f"[OK] 源文件归档 : {archive_dir}")

    if results:
        print("\n落盘清单：")
        print(f"{'shot_id':<10}{'目标文件':<18}{'尺寸':<14}{'字节':>10}  SHA256")
        print("-" * 88)
        for row in results:
            size = f"{row['width']}x{row['height']}" if row["width"] else "?"
            flag = " (改名)" if row["renamed"] else ""
            print(
                f"{row['shot_id']:<10}{Path(row['target']).name + flag:<18}"
                f"{size:<14}{row['bytes']:>10}  {row['sha256'][:12]}"
            )

    if failures:
        print("\n失败项：")
        for row in failures:
            print(f"  - {row['shot_id']}: {row['reason']} (源: {row['source']})")

    if args.report:
        report_path = Path(args.report).expanduser()
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[OK] 报告已写入: {report_path}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
