#!/usr/bin/env python3
"""打包 Malody .mcz 曲包（支持自动转码 .ogg、制作 16:9 封面背景并自动运行格式校验）。

仅依赖 Python 标准库（启用转码时调用本机 ffmpeg / ffprobe）。用法：
    uv run --no-project python pack_mcz.py --mc chart.mc --audio song.ogg --bg bg.jpg --out out.mcz
    uv run --no-project python pack_mcz.py --mc chart.mc --audio raw.flac --bg cover.jpg --out out.mcz --convert
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import validate_mcz  # noqa: E402


def convert_to_ogg(src_audio, dst_ogg):
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", src_audio,
        "-vn", "-c:a", "libvorbis", "-q:a", "6", "-ar", "44100", dst_ogg,
    ]
    subprocess.run(cmd, check=True)
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "stream=start_time,sample_rate,channels",
         "-of", "default=noprint_wrappers=1", dst_ogg],
        text=True,
    )
    print(f"已转码 OGG: {dst_ogg}\n  " + " | ".join(probe.strip().splitlines()))


def make_16x9_bg(src_img, dst_jpg):
    vf = (
        "[0:v]scale=1280:720:force_original_aspect_ratio=increase,"
        "crop=1280:720,gblur=sigma=28,eq=brightness=-0.15:saturation=0.9[bg];"
        "[0:v]scale=-1:720[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", src_img, "-filter_complex", vf, "-q:v", "3", dst_jpg]
    subprocess.run(cmd, check=True)
    print(f"已生成 16:9 背景图: {dst_jpg} ({os.path.getsize(dst_jpg)} bytes)")


def main():
    parser = argparse.ArgumentParser(description="平铺打包 Malody .mcz 并自动运行格式校验")
    parser.add_argument("--mc", required=True, help="源 .mc 谱面文件路径")
    parser.add_argument("--audio", required=True, help="音频文件（.ogg，或配合 --convert 传入 .flac/.wav/.mp3）")
    parser.add_argument("--bg", required=True, help="背景图文件（.jpg/.png）")
    parser.add_argument("--out", required=True, help="输出 .mcz 路径")
    parser.add_argument("--convert", action="store_true", help="用 ffmpeg 将音频转为 .ogg、封面转为 1280x720 模糊翼背景")
    parser.add_argument("--export-dir", help="可选：同时导出平铺文件夹副本（适合 SMB 局域网快传）")
    args = parser.parse_args()

    with open(args.mc, "r", encoding="utf-8") as f:
        mc = json.load(f)

    bgms = [n for n in mc.get("note", []) if n.get("type") == 1 and "column" not in n]
    if len(bgms) != 1:
        raise SystemExit(f"错误：.mc 中 BGM 音频事件（type=1）数量不为 1（实际 {len(bgms)}）")

    mc_arc = os.path.basename(args.mc)
    audio_arc = bgms[0].get("sound", "")
    bg_arc = mc.get("meta", {}).get("background", "")

    for label, name in [("mc", mc_arc), ("sound", audio_arc), ("background", bg_arc)]:
        if not name or not name.isascii() or "/" in name or "\\" in name:
            raise SystemExit(f"错误：{label} 文件名必须为非空纯 ASCII 单文件名，实际为: {name!r}")

    with tempfile.TemporaryDirectory() as tmp:
        audio_src = args.audio
        bg_src = args.bg
        if args.convert:
            if not audio_arc.lower().endswith(".ogg"):
                raise SystemExit(f"--convert 要求 .mc 中 sound 以 .ogg 结尾，实际为: {audio_arc}")
            audio_src = os.path.join(tmp, audio_arc)
            convert_to_ogg(args.audio, audio_src)
            bg_src = os.path.join(tmp, bg_arc)
            make_16x9_bg(args.bg, bg_src)

        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with zipfile.ZipFile(args.out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(args.mc, arcname=mc_arc, compress_type=zipfile.ZIP_DEFLATED)
            zf.write(audio_src, arcname=audio_arc, compress_type=zipfile.ZIP_STORED)
            zf.write(bg_src, arcname=bg_arc, compress_type=zipfile.ZIP_STORED)

        if args.export_dir:
            os.makedirs(args.export_dir, exist_ok=True)
            shutil.copy2(args.mc, os.path.join(args.export_dir, mc_arc))
            shutil.copy2(audio_src, os.path.join(args.export_dir, audio_arc))
            shutil.copy2(bg_src, os.path.join(args.export_dir, bg_arc))
            print(f"已导出平铺谱面目录: {args.export_dir}")

    print(f"已打包 .mcz: {args.out} ({os.path.getsize(args.out)/1024/1024:.2f} MB)")
    res = validate_mcz.analyze_chart(args.out)
    if res["errors"]:
        print("打包后校验失败:")
        for e in res["errors"]:
            print("  -", e)
        sys.exit(1)
    print(f"校验通过: {res['total_notes']} 键 | Avg={res['avg_nps']} | P95={res['p95']} | Peak={res['peak2']} | {res['tier_est']}")


if __name__ == "__main__":
    main()
