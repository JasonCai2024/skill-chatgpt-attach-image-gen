#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把一批候选 PNG 拼成 contact sheet，便于一次目视核对分镜归属。

批量生图后，候选可能有十几张，逐张 Read 会消耗大量上下文。
本脚本把候选缩略后拼成网格图，每张下方标注 sha 前 12 位，
一次 Read 就能看完一批并按序号对应到分镜号。

用法:
    # 1) 先扫缓存导出候选（用 --ratio 筛，别用精确尺寸，ChatGPT 偶发差 1~2 像素）
    python scripts/extract_from_cache.py --workdir "%TEMP%\\ep_cache" --ratio 1.778 --min-bytes 500000

    # 2) 按生成顺序列出 sha，生成拼图
    python scripts/contact_sheet.py --workdir "%TEMP%\\ep_cache" --out "%TEMP%\\ep_cache\\sheet.png" \\
        --shas a98a7e42f634dd25,1bcb7127f21934e0,2cfddfa2d37bcd53

网格默认 2 列；图片保持原始宽高比，完整显示不裁切。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    print("[ERROR] 需要 Pillow：pip install Pillow", file=sys.stderr)
    raise SystemExit(2)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="把候选分镜图拼成 contact sheet")
    ap.add_argument("--workdir", required=True, help="extract_from_cache.py 的导出工作目录")
    ap.add_argument("--out", required=True, help="输出的拼图 PNG 路径")
    ap.add_argument("--shas", required=True, help="逗号分隔的 sha16 列表，按生成顺序排列")
    ap.add_argument("--cols", type=int, default=2, help="网格列数，默认 2")
    ap.add_argument("--cell-width", type=int, default=500, help="单格宽度，默认 500")
    ap.add_argument("--cell-height", type=int, default=300, help="单格高度，默认 300")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    workdir = Path(args.workdir).expanduser()
    out = Path(args.out).expanduser()
    shas = [s.strip() for s in args.shas.split(",") if s.strip()]

    if not workdir.is_dir():
        print(f"[ERROR] 工作目录不存在: {workdir}", file=sys.stderr)
        return 2

    cell_w, cell_h = args.cell_width, args.cell_height
    cols = max(1, args.cols)
    rows = (len(shas) + cols - 1) // cols
    pad = 8
    label_h = 26

    sheet = Image.new(
        "RGB",
        (cols * (cell_w + pad) + pad, rows * (cell_h + label_h + pad) + pad),
        "white",
    )
    draw = ImageDraw.Draw(sheet)

    missing = 0
    for i, sha in enumerate(shas):
        matches = sorted(workdir.glob(f"{sha}*.png"))
        if not matches:
            print(f"[skip] {sha} 在 {workdir} 里找不到", file=sys.stderr)
            missing += 1
            continue
        img = Image.open(matches[0]).convert("RGB")
        img.thumbnail((cell_w, cell_h), Image.LANCZOS)
        col, row = i % cols, i // cols
        x = pad + col * (cell_w + pad)
        y = pad + row * (cell_h + label_h + pad)
        sheet.paste(img, (x + (cell_w - img.width) // 2, y + (cell_h - img.height) // 2))
        draw.rectangle([x, y, x + cell_w, y + cell_h], outline="#cccccc")
        draw.text((x + 6, y + cell_h + 6), f"#{i + 1}  {sha[:12]}", fill="#222222")

    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"[OK] {out}  ({sheet.width}x{sheet.height}, {len(shas)} 张, 缺失 {missing} 张)")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
