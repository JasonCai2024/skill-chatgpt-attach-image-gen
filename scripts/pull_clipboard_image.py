#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Windows 剪贴板取回 ChatGPT 生成的 PNG 图并落盘（不经「另存为」弹窗）。

为什么需要这个脚本
------------------
MiniMax Code 的 Electron session 没有接管下载（`app.asar` 里 `will-download` /
`setSavePath` 零命中），走默认 `DownloadItem` 代理，于是**每次点「下载」都会弹
Windows 原生「另存为」窗口**——那是原生窗口，在浏览器 DOM 之外，agent 点不到。

替代路线：点图片工具条里的「**复制图像**」。Chromium 会把 PNG 字节写进剪贴板的
注册格式 `"PNG"`（同时附带 `CF_DIB` / `CF_BITMAP` / `CF_DIBV5`），
本脚本直接取回这段字节写文件，**全程没有任何原生弹窗**。

实测（2026-10-31，第 59 集）：剪贴板取回的 PNG 与下载所得的 `59-7.png`
**全分辨率像素 SHA256 完全一致**（原始像素哈希 `67ddb0a0d5ff…`，MAD=0），
仅字节数因 Chromium 重新编码而不同。

只依赖标准库（ctypes / struct / hashlib），无需 pywin32、无需 Pillow。

用法
----
    # 1) 采样剪贴板状态，记下 seq（必须在点「复制图像」之前）
    python pull_clipboard_image.py --probe

    # 2) 在浏览器里点「复制图像」

    # 3) 取图落盘；要求剪贴板在第 1 步之后确实变化过
    python pull_clipboard_image.py --out "E:\\Temp\\video_pics\\59-7.png" --min-seq 12345

    # 批量时逐张重复 1→2→3；每张取完立刻进行下一张
    # 期望尺寸可加 --expect-width 1672 --expect-height 941 做尺寸校验

竞态场景（剪贴板被抢占时的推荐做法）
------------------------------------
点「复制图像」到真正读取字节之间存在空档，窗口期内任何一次别的复制
（用户从别的应用复制文本、Excel 复制区域等）都会把 PNG 覆盖掉。
--wait-ms 让脚本在剪贴板里持续轮询，一旦出现 PNG 立刻取走：

    python pull_clipboard_image.py --out <目标> --min-seq <seq> --wait-ms 15000

更强的一招是先把监听器挂在后台待命，再点按钮，捕获窗口可压到毫秒级：

    # 终端 A（后台常驻，轮询等 PNG）
    python pull_clipboard_image.py --out <目标> --min-seq <seq> --wait-ms 60000
    # 终端 B：点「复制图像」


退出码
------
    0   成功，已写出文件
    2   剪贴板里没有 PNG（输出会列出全部可用格式，便于排查）
    3   剪贴板自 --min-seq 之后没有更新（多半是「复制图像」没点中，拿到的是上一张）
    4   剪贴板被其他程序占用，打不开
    5   取到的字节不是合法 PNG，或尺寸与期望不符
    6   输出路径不可写
    64  命令行参数用法错误
"""

import argparse
import ctypes
import hashlib
import json
import os
import struct
import sys
import time

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

# Windows 标准剪贴板格式号 → 名称（用于诊断输出）
STANDARD_FORMAT_NAMES = {
    1: "CF_TEXT", 2: "CF_BITMAP", 3: "CF_METAFILEPICT", 4: "CF_SYLK",
    5: "CF_DIF", 6: "CF_TIFF", 7: "CF_OEMTEXT", 8: "CF_DIB", 9: "CF_PALETTE",
    10: "CF_PENDATA", 11: "CF_RIFF", 12: "CF_WAVE", 13: "CF_UNICODETEXT",
    14: "CF_ENHMETAFILE", 15: "CF_HDROP", 16: "CF_LOCALE", 17: "CF_DIBV5",
}

# Chromium 写 PNG 用的注册格式，按优先级尝试
PNG_FORMAT_CANDIDATES = ("PNG", "image/png", "PNG Format")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.OpenClipboard.argtypes = [ctypes.c_void_p]
user32.OpenClipboard.restype = ctypes.c_int
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = ctypes.c_int
user32.GetClipboardSequenceNumber.argtypes = []
user32.GetClipboardSequenceNumber.restype = ctypes.c_uint
user32.RegisterClipboardFormatW.argtypes = [ctypes.c_wchar_p]
user32.RegisterClipboardFormatW.restype = ctypes.c_uint
user32.IsClipboardFormatAvailable.argtypes = [ctypes.c_uint]
user32.IsClipboardFormatAvailable.restype = ctypes.c_int
user32.GetClipboardData.argtypes = [ctypes.c_uint]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.EnumClipboardFormats.argtypes = [ctypes.c_uint]
user32.EnumClipboardFormats.restype = ctypes.c_uint
user32.GetClipboardFormatNameW.argtypes = [ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_int]
user32.GetClipboardFormatNameW.restype = ctypes.c_int

kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = ctypes.c_int
kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
kernel32.GlobalSize.restype = ctypes.c_size_t


def emit(payload, code):
    """输出 JSON 结果并以给定退出码结束。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()
    raise SystemExit(code)


def clipboard_sequence():
    """剪贴板序列号：内容一变就递增，用来判断「复制图像」是否真的生效。"""
    return int(user32.GetClipboardSequenceNumber())


def open_clipboard(timeout=5.0):
    """打开剪贴板。被别的程序占用时轮询重试，超过 timeout 返回 False。"""
    deadline = time.time() + timeout
    while True:
        if user32.OpenClipboard(None):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(0.1)


def acquire_png(wait_ms, min_seq, timeout):
    """在 wait_ms 毫秒内轮询剪贴板，一旦出现 PNG 就立刻取回。

    为什么需要轮询：剪贴板是全局共享资源。点「复制图像」到真正读取字节之间存在
    空档，窗口期内任何一次别的复制（用户从别的应用复制文本、Excel 复制区域等）
    都会把 PNG 覆盖掉。轮询把捕获窗口压到毫秒级。

    min_seq 非空时，只接受序号已经推进过的内容——避免拿到上一张的旧图。
    返回 (bytes, format_name) 或 (None, None)。
    """
    deadline = time.time() + wait_ms / 1000.0
    while True:
        if open_clipboard(timeout):
            try:
                seq = clipboard_sequence()
                if min_seq is None or seq > min_seq:
                    for name in PNG_FORMAT_CANDIDATES:
                        fid = int(user32.RegisterClipboardFormatW(name))
                        if fid and user32.IsClipboardFormatAvailable(fid):
                            candidate = read_format(fid)
                            if candidate:
                                return candidate, name
            finally:
                user32.CloseClipboard()
        if time.time() >= deadline:
            return None, None
        time.sleep(0.05)


def list_formats():
    """列出剪贴板当前所有格式（注册格式带名字）。"""
    out = []
    fmt = 0
    while True:
        fmt = int(user32.EnumClipboardFormats(fmt))
        if fmt == 0:
            break
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClipboardFormatNameW(fmt, buf, 256)
        out.append({"id": fmt, "name": buf.value or STANDARD_FORMAT_NAMES.get(fmt, "<standard>")})
    return out


def read_format(fmt_id):
    """按格式号取出剪贴板数据字节；取不到返回 None。"""
    handle = user32.GetClipboardData(fmt_id)
    if not handle:
        return None
    size = int(kernel32.GlobalSize(handle))
    if size <= 0:
        return None
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        return None
    try:
        return ctypes.string_at(ptr, size)
    finally:
        kernel32.GlobalUnlock(handle)


def png_total_length(data):
    """按 PNG chunk 结构算出完整长度（到 IEND 结束），用于裁掉分配粒度带来的尾巴。"""
    if not data.startswith(PNG_MAGIC):
        return None
    off = 8
    total = len(data)
    while off + 8 <= total:
        length = struct.unpack(">I", data[off:off + 4])[0]
        ctype = data[off + 4:off + 8]
        off += 8 + length + 4
        if ctype == b"IEND":
            return off
    return None


def png_dimensions(data):
    """从 IHDR 读宽高。"""
    if len(data) < 24 or not data.startswith(PNG_MAGIC):
        return None
    return struct.unpack(">II", data[16:24])


def resolve_out_path(path, overwrite=False):
    """同名不覆盖：改写成 _v2 / _v3（与 land_images.py 的规则一致）。"""
    if overwrite or not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(path)
    idx = 2
    while True:
        candidate = "{0}_v{1}{2}".format(stem, idx, ext)
        if not os.path.exists(candidate):
            return candidate
        idx += 1


def main():
    parser = argparse.ArgumentParser(
        description="从 Windows 剪贴板取回 PNG 图并落盘（绕开原生「另存为」窗口）")
    parser.add_argument("--out", help="输出 PNG 路径")
    parser.add_argument("--probe", action="store_true",
                        help="只采样剪贴板状态（序号 + 格式列表），不取图")
    parser.add_argument("--min-seq", type=int, default=None,
                        help="要求剪贴板序号大于该值；用于防止取到上一张的旧图")
    parser.add_argument("--expect-width", type=int, default=None, help="期望像素宽")
    parser.add_argument("--expect-height", type=int, default=None, help="期望像素高")
    parser.add_argument("--wait-ms", type=int, default=0,
                        help="在剪贴板里轮询 PNG 的毫秒数；用于抢在别处复制覆盖之前捕获")
    parser.add_argument("--timeout", type=float, default=5.0, help="剪贴板占用重试秒数")
    parser.add_argument("--overwrite", action="store_true", help="允许覆盖同名文件")
    args = parser.parse_args()

    if not args.probe and not args.out:
        emit({"ok": False, "error": "usage", "hint": "需要 --out，或用 --probe 只采样"}, 64)

    seq_before = clipboard_sequence()

    if args.probe:
        if not open_clipboard(args.timeout):
            emit({"ok": False, "error": "clipboard_locked", "seq": seq_before}, 4)
        try:
            formats = list_formats()
            png_ids = {}
            png_available = {}
            for name in PNG_FORMAT_CANDIDATES:
                fid = int(user32.RegisterClipboardFormatW(name))
                png_ids[name] = fid
                png_available[name] = bool(fid) and bool(user32.IsClipboardFormatAvailable(fid))
        finally:
            user32.CloseClipboard()
        emit({"ok": True, "mode": "probe", "seq": seq_before,
              "formats": formats, "png_format_ids": png_ids,
              "png_available": png_available}, 0)

    if not open_clipboard(args.timeout):
        emit({"ok": False, "error": "clipboard_locked", "seq": seq_before}, 4)

    try:
        seq_now = clipboard_sequence()
        formats = list_formats()

        # 防陈旧：剪贴板自上次采样以来没变过 → 多半是「复制图像」没点中
        if args.min_seq is not None and args.wait_ms <= 0 and seq_now <= args.min_seq:
            emit({"ok": False, "error": "clipboard_not_updated", "seq": seq_now,
                  "min_seq": args.min_seq, "formats": formats,
                  "hint": "点「复制图像」后剪贴板序号会变化；没变化说明点击没生效"}, 3)

        data = None
        used_format = None
        if args.wait_ms > 0:
            # 轮询模式：序号校验放到轮询内部，捕获窗口压到毫秒级
            data, used_format = acquire_png(args.wait_ms, args.min_seq, args.timeout)
            seq_now = clipboard_sequence()
            if data is None:
                emit({"ok": False, "error": "no_png_in_clipboard", "seq": seq_now,
                      "formats": list_formats(), "waited_ms": args.wait_ms,
                      "hint": "轮询期内没等到 PNG：点「复制图像」可能没生效，或被别的复制操作抢占"}, 2)
        else:
            for name in PNG_FORMAT_CANDIDATES:
                fid = int(user32.RegisterClipboardFormatW(name))
                if fid and user32.IsClipboardFormatAvailable(fid):
                    candidate = read_format(fid)
                    if candidate:
                        data = candidate
                        used_format = name
                        break

            if not data:
                emit({"ok": False, "error": "no_png_in_clipboard", "seq": seq_now,
                      "formats": formats,
                      "hint": "先在浏览器点图片工具条的「复制图像」再取"}, 2)

        total = png_total_length(data)
        if total is None:
            emit({"ok": False, "error": "invalid_png", "seq": seq_now,
                  "bytes": len(data), "hint": "剪贴板里的字节不是合法 PNG"}, 5)
        data = data[:total]

        dims = png_dimensions(data)
        if dims is None:
            emit({"ok": False, "error": "invalid_png_header", "seq": seq_now}, 5)
        width, height = dims

        if args.expect_width is not None and width != args.expect_width:
            emit({"ok": False, "error": "dimension_mismatch", "seq": seq_now,
                  "width": width, "height": height,
                  "expect_width": args.expect_width, "expect_height": args.expect_height}, 5)
        if args.expect_height is not None and height != args.expect_height:
            emit({"ok": False, "error": "dimension_mismatch", "seq": seq_now,
                  "width": width, "height": height,
                  "expect_width": args.expect_width, "expect_height": args.expect_height}, 5)

        dest = resolve_out_path(args.out, args.overwrite)
        try:
            parent = os.path.dirname(os.path.abspath(dest))
            if parent:
                os.makedirs(parent, exist_ok=True)
            tmp = dest + ".part"
            with open(tmp, "wb") as handle:
                handle.write(data)
            os.replace(tmp, dest)
        except OSError as exc:
            emit({"ok": False, "error": "write_failed", "path": dest,
                  "detail": str(exc)}, 6)
    finally:
        user32.CloseClipboard()

    emit({"ok": True, "mode": "extract", "seq": seq_now,
          "clipboard_format": used_format,
          "path": dest, "bytes": len(data),
          "width": width, "height": height,
          "sha256": hashlib.sha256(data).hexdigest(),
          "renamed_from": None if dest == args.out else args.out}, 0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # pragma: no cover - 兜底，避免裸 traceback
        emit({"ok": False, "error": "unexpected", "detail": repr(exc)}, 6)
