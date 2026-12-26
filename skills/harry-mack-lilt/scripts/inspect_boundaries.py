#!/usr/bin/env python3
"""检测视频切换点并生成带时间戳的边界缩略图网格，辅助确定帧级精确切点。"""

from __future__ import annotations

import argparse
import os
import platform
import re
import subprocess
import sys


def default_font_expr() -> str:
    if platform.system() == "Windows":
        if os.path.exists(r"C:\Windows\Fonts\arial.ttf"):
            return "fontfile='C\\:/Windows/Fonts/arial.ttf':"
        return ""
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ):
        if os.path.exists(candidate):
            return f"fontfile='{candidate}':"
    return ""


def parse_window(spec: str) -> tuple[str, float, float]:
    parts = spec.split(":")
    if len(parts) != 3:
        raise ValueError(f"窗口格式应为 name:start:end，收到: {spec!r}")
    name, start_s, end_s = parts
    start, end = float(start_s), float(end_s)
    if end <= start:
        raise ValueError(f"窗口结束时间必须大于开始时间: {spec!r}")
    return name, start, end


def detect_scenes(video: str, start: float, end: float, threshold: float) -> list[float]:
    cmd = [
        "ffmpeg", "-v", "info", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
        "-i", video, "-vf", f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    times = []
    for line in proc.stderr.splitlines():
        m = re.search(r"pts_time:([0-9.]+)", line)
        if m:
            times.append(round(start + float(m.group(1)), 3))
    return times


def make_contact_sheet(video: str, start: float, end: float, fps: float, out_jpg: str) -> None:
    count = max(1, int((end - start) * fps) + 1)
    cols = 4
    rows = max(1, (count + cols - 1) // cols)
    font = default_font_expr()
    vf = (
        f"fps={fps},scale=320:-1,"
        f"drawtext={font}text='%{{pts\\:flt}}':x=6:y=6:fontsize=20:fontcolor=yellow:box=1:boxcolor=black@0.7,"
        f"tile={cols}x{rows}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
         "-i", video, "-vf", vf, "-frames:v", "1", out_jpg],
        check=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="检测待剪辑边界的画面突变并输出带偏移秒数的缩略图网格（图上数值 + 窗口起点 = 原视频绝对时间）。"
    )
    parser.add_argument("video", help="源视频文件路径")
    parser.add_argument("--out-dir", required=True, help="缩略图网格输出目录")
    parser.add_argument("--windows", required=True, nargs="+", help="一个或多个 name:start:end 窗口（秒）")
    parser.add_argument("--fps", type=float, default=2.0, help="抽帧频率，粗查建议 2，精查建议 10（默认 2）")
    parser.add_argument("--scene-threshold", type=float, default=0.25, help="画面突变阈值（默认 0.25）")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    for raw in args.windows:
        name, start, end = parse_window(raw)
        scenes = detect_scenes(args.video, start, end, args.scene_threshold)
        out_jpg = os.path.join(args.out_dir, f"{name}_{start:.1f}_{end:.1f}.jpg")
        make_contact_sheet(args.video, start, end, args.fps, out_jpg)
        print(f"{name} ({start:.2f}s..{end:.2f}s): scenes={scenes} -> {out_jpg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
