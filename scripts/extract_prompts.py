#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从分镜 JSON 或通用生图任务 JSON 导出英文提示词原文，并生成落盘清单 manifest.json。

支持三种输入结构（可共存，100% 向下兼容 v1.2 分镜 JSON）：
1. 传统短视频分镜 JSON：`cover` + `scenes[]`（故事图 `story_illustration`）
2. 分镜内嵌 AI 视频关键帧：`scenes[].keyframes[]`（`task_type=ai_keyframe`）
3. 通用生图任务列表：`image_tasks[]`（支持 `ai_keyframe` / `prop_cutout` / `character_sheet` / `story_illustration` / `cover`）

用法:
    python scripts/extract_prompts.py <input.json> [--out <dir>]
                                     [--only 59-1,62_1v_kf1] [--task-type ai_keyframe,prop_cutout]
                                     [--include-cover] [--target-dir <dir>]

输出:
    <out>/prompts/<shot_id>.txt   每条提示词原文（UTF-8，逐字输出，不做任何改写）
    <out>/manifest.json           落盘清单：顺序、目标文件名、类型、参考图、目标目录、长度、首尾摘要
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

COVER_SHOT_ID = "cover"
COVER_DEFAULT_FILENAME = "cover.png"


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="导出分镜/通用生图 JSON 的提示词与落盘清单")
    ap.add_argument("storyboard", help="分镜 JSON 或通用 image_tasks JSON 路径")
    ap.add_argument("--out", default=None, help="导出目录，默认 <TEMP>/storyboard_prompts")
    ap.add_argument("--only", default=None, help="只导出这些 shot_id/task_id，逗号分隔")
    ap.add_argument(
        "--task-type",
        default=None,
        help="只导出指定类型（逗号分隔，如 ai_keyframe,prop_cutout,story_illustration,cover）",
    )
    ap.add_argument("--include-cover", action="store_true", help="同时导出顶层 cover 提示词")
    ap.add_argument("--target-dir", default=None, help="默认落盘目标目录，写入 manifest")
    return ap.parse_args()


def head_tail(text: str, head: int = 60, tail: int = 80) -> tuple[str, str]:
    stripped = text.strip()
    return stripped[:head], (stripped[-tail:] if len(stripped) > tail else stripped)


def normalize_refs(obj: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    raw_list = obj.get("reference_images")
    if isinstance(raw_list, list):
        for r in raw_list:
            if r and str(r).strip():
                refs.append(str(r).strip())
    elif isinstance(raw_list, str) and raw_list.strip():
        refs.append(raw_list.strip())
    single = obj.get("reference_image")
    if single and str(single).strip() and str(single).strip() not in refs:
        refs.append(str(single).strip())
    return refs


def build_entry(
    shot_id: str,
    filename: str,
    visual_type: str,
    prompt: str,
    reference_images: list[str] | None = None,
    aspect_ratio: str = "",
    item_target_dir: str = "",
) -> dict[str, Any]:
    h, t = head_tail(prompt)
    entry: dict[str, Any] = {
        "shot_id": shot_id,
        "filename": filename,
        "visual_type": visual_type,
        "task_type": visual_type,
        "aspect_ratio": aspect_ratio or ("1:1" if visual_type == "prop_cutout" else "16:9"),
        "reference_images": reference_images or [],
        "prompt_chars": len(prompt),
        "prompt_head": h,
        "prompt_tail": t,
        "prompt": prompt,
    }
    if item_target_dir:
        entry["target_dir"] = item_target_dir
    return entry


def main() -> int:
    args = parse_args()

    src = Path(args.storyboard).expanduser()
    if not src.is_file():
        print(f"[ERROR] 输入 JSON 不存在: {src}", file=sys.stderr)
        return 2
    try:
        data = json.loads(src.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        print(f"[ERROR] JSON 解析失败: {exc}", file=sys.stderr)
        return 2

    if args.out:
        out_dir = Path(args.out).expanduser()
    else:
        out_dir = Path(os.environ.get("TEMP", ".")) / "storyboard_prompts"
    prompts_dir = out_dir / "prompts"
    prompts_dir.mkdir(parents=True, exist_ok=True)

    only = {x.strip() for x in args.only.split(",") if x.strip()} if args.only else None
    task_types = (
        {x.strip().lower() for x in args.task_type.split(",") if x.strip()}
        if args.task_type
        else None
    )

    entries: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    def _allow(shot_id: str, vtype: str) -> tuple[bool, str]:
        if only is not None and shot_id not in only:
            return False, "不在 --only 白名单"
        if task_types is not None and vtype.lower() not in task_types:
            return False, f"不在 --task-type 白名单（type={vtype}）"
        return True, ""

    # 1. 顶层 cover
    if args.include_cover or (task_types is not None and "cover" in task_types):
        cover = data.get("cover") or {}
        cover_prompt = cover.get("prompt")
        cover_filename = str(cover.get("filename") or "").strip() or COVER_DEFAULT_FILENAME
        ok, why = _allow(COVER_SHOT_ID, "cover")
        if not ok:
            skipped.append({"shot_id": COVER_SHOT_ID, "reason": why})
        elif cover_prompt and str(cover_prompt).strip():
            entries.append(
                build_entry(
                    COVER_SHOT_ID,
                    cover_filename,
                    "cover",
                    str(cover_prompt),
                    reference_images=normalize_refs(cover),
                    aspect_ratio=str(cover.get("aspect_ratio") or "16:9"),
                    item_target_dir=str(cover.get("target_dir") or ""),
                )
            )
        else:
            skipped.append({"shot_id": COVER_SHOT_ID, "reason": "cover 无 prompt"})

    # 2. 传统分镜 scenes[]（及内嵌 keyframes[]）
    scenes = data.get("scenes") or []
    for scene in scenes:
        shot_id = str(scene.get("shot_id") or "").strip()
        visual_type = str(scene.get("visual_type") or "").strip()
        filename = str(scene.get("filename") or "").strip()
        prompt = scene.get("prompt")

        # 2a. 若该镜头挂载了 AI 视频关键帧数组 keyframes[]，逐帧导出为 ai_keyframe
        keyframes = scene.get("keyframes") or []
        if isinstance(keyframes, list) and keyframes:
            for idx, kf in enumerate(keyframes, start=1):
                kf_id = str(kf.get("task_id") or kf.get("shot_id") or f"{shot_id}_kf{idx}").strip()
                kf_type = str(kf.get("task_type") or "ai_keyframe").strip()
                kf_prompt = kf.get("prompt")
                kf_filename = str(kf.get("filename") or f"{kf_id}.png").strip()
                ok, why = _allow(kf_id, kf_type)
                if not ok:
                    skipped.append({"shot_id": kf_id, "reason": why})
                    continue
                if not kf_prompt or not str(kf_prompt).strip():
                    skipped.append({"shot_id": kf_id, "reason": "关键帧无 prompt"})
                    continue
                refs = normalize_refs(kf) or normalize_refs(scene)
                entries.append(
                    build_entry(
                        kf_id,
                        kf_filename,
                        kf_type,
                        str(kf_prompt),
                        reference_images=refs,
                        aspect_ratio=str(kf.get("aspect_ratio") or "16:9"),
                        item_target_dir=str(kf.get("target_dir") or str(src.parent / "references")),
                    )
                )
            continue

        if visual_type.lower() == "ai_video":
            skipped.append(
                {
                    "shot_id": shot_id,
                    "reason": "ai_video 主提示词用于视频生成，非单帧生图（请提供 keyframes[] 或 image_tasks[]）",
                }
            )
            continue

        if not shot_id:
            skipped.append({"shot_id": "", "reason": "缺少 shot_id"})
            continue
        ok, why = _allow(shot_id, visual_type or "story_illustration")
        if not ok:
            skipped.append({"shot_id": shot_id, "reason": why})
            continue
        if not prompt or not str(prompt).strip():
            reason = f"无 prompt（visual_type={visual_type or 'unknown'}）"
            skipped.append({"shot_id": shot_id, "reason": reason})
            continue

        if not filename:
            filename = f"{shot_id}.png"

        entries.append(
            build_entry(
                shot_id,
                filename,
                visual_type or "story_illustration",
                str(prompt),
                reference_images=normalize_refs(scene),
                aspect_ratio=str(scene.get("aspect_ratio") or "16:9"),
                item_target_dir=str(scene.get("target_dir") or ""),
            )
        )

    # 3. 通用生图任务数组 image_tasks[]（供 AI 关键帧、白底道具、角色设定复用）
    image_tasks = data.get("image_tasks") or []
    default_task_dir = str(data.get("default_target_dir") or "").strip()
    for idx, task in enumerate(image_tasks, start=1):
        task_id = str(task.get("task_id") or task.get("shot_id") or f"task_{idx}").strip()
        task_type = str(task.get("task_type") or task.get("visual_type") or "prop_cutout").strip()
        filename = str(task.get("filename") or f"{task_id}.png").strip()
        prompt = task.get("prompt")

        ok, why = _allow(task_id, task_type)
        if not ok:
            skipped.append({"shot_id": task_id, "reason": why})
            continue
        if not prompt or not str(prompt).strip():
            skipped.append({"shot_id": task_id, "reason": f"image_task 无 prompt（task_type={task_type}）"})
            continue

        item_dir = str(task.get("target_dir") or default_task_dir).strip()
        entries.append(
            build_entry(
                task_id,
                filename,
                task_type,
                str(prompt),
                reference_images=normalize_refs(task),
                aspect_ratio=str(task.get("aspect_ratio") or ("1:1" if task_type == "prop_cutout" else "16:9")),
                item_target_dir=item_dir,
            )
        )

    if not scenes and not image_tasks and not (args.include_cover and data.get("cover")):
        print("[ERROR] 输入 JSON 既无 scenes 也无 image_tasks（且未包含 cover）", file=sys.stderr)
        return 2

    for entry in entries:
        safe_name = entry["shot_id"].replace("/", "_").replace("\\", "_")
        prompt_path = prompts_dir / f"{safe_name}.txt"
        prompt_path.write_text(entry["prompt"], encoding="utf-8")
        entry["prompt_file"] = str(prompt_path)

    target_dir = args.target_dir or default_task_dir or str(src.parent / "attachments")
    manifest = {
        "storyboard": str(src),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "target_dir": target_dir,
        "items": entries,
        "skipped": skipped,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[OK] 输入源文件 : {src}")
    print(f"[OK] 提示词目录 : {prompts_dir}")
    print(f"[OK] 落盘清单   : {manifest_path}")
    print(f"[OK] 默认目标目录: {target_dir}")
    print(f"[OK] 可生图任务 : {len(entries)} 张")
    if skipped:
        print(f"[--] 跳过 {len(skipped)} 条：")
        for item in skipped:
            print(f"       - {item['shot_id'] or '(无 id)'}: {item['reason']}")

    print("\n生图任务清单：")
    print(f"{'shot_id':<16}{'文件名':<24}{'类型':<20}{'比例':<6}{'参考图':<6}{'字符数':>6}")
    print("-" * 80)
    for entry in entries:
        ref_n = len(entry.get("reference_images") or [])
        print(
            f"{entry['shot_id']:<16}{entry['filename']:<24}"
            f"{entry['visual_type']:<20}{entry['aspect_ratio']:<6}{ref_n:<6}{entry['prompt_chars']:>6}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
