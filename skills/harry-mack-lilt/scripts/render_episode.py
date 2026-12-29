#!/usr/bin/env python3
"""将多段式即兴说唱视频渲染为响度优化 FLAC 单曲、帧级精剪 4K MV 与首尾边界核验图。"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys


DEFAULT_PRE_CHAIN = "highpass=f=30:poles=2,acompressor=threshold=-10dB:ratio=2.5:attack=8:release=120:knee=6"


def fmt_mmss(sec: float) -> str:
    m = int(sec // 60)
    s = int(round(sec % 60))
    return f"{m:02d}:{s:02d}"


def run(cmd: list[str], capture: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=capture, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print("命令执行失败:", " ".join(cmd), file=sys.stderr)
        if capture and proc.stderr:
            print(proc.stderr[-2000:], file=sys.stderr)
        raise SystemExit(proc.returncode)
    return proc


def detect_h264_encoder(preferred: str = "auto") -> tuple[str, list[str]]:
    if preferred != "auto":
        candidates = [preferred]
    else:
        candidates = ["h264_nvenc", "h264_videotoolbox", "h264_qsv", "h264_amf", "libx264"]

    for enc in candidates:
        p = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=640x360:d=0.2",
             "-c:v", enc, "-f", "null", "-"],
            capture_output=True, text=True,
        )
        if p.returncode == 0:
            if enc == "h264_nvenc":
                return enc, ["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "19",
                             "-b:v", "0", "-maxrate", "25M", "-bufsize", "50M", "-pix_fmt", "yuv420p", "-profile:v", "high", "-g", "60"]
            if enc == "h264_videotoolbox":
                return enc, ["-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p", "-g", "60"]
            if enc == "h264_qsv":
                return enc, ["-c:v", "h264_qsv", "-global_quality", "20", "-pix_fmt", "nv12", "-g", "60"]
            if enc == "h264_amf":
                return enc, ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "19", "-qp_p", "19", "-pix_fmt", "yuv420p", "-g", "60"]
            return "libx264", ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-profile:v", "high", "-g", "60"]
    raise RuntimeError("未找到可用的 H.264 编码器")


def measure_loudnorm(src: str, start: float | None, dur: float | None, af_prefix: str, target_i: float, target_tp: float, target_lra: float) -> dict:
    af = f"{af_prefix + ',' if af_prefix else ''}loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    cmd = ["ffmpeg", "-v", "info"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-i", src, "-vn", "-af", af, "-f", "null", "-"]
    p = run(cmd)
    idx = p.stderr.rfind("{")
    end = p.stderr.rfind("}")
    if idx == -1 or end == -1:
        raise RuntimeError("无法解析 ffmpeg loudnorm JSON 输出")
    return json.loads(p.stderr[idx : end + 1])


def probe_media(path: str) -> dict:
    p = run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path])
    return json.loads(p.stdout)


def validate_spec(spec: dict) -> None:
    required = ("source_video", "cover_image", "episode", "artist", "year", "source_url", "segments")
    missing = [k for k in required if not spec.get(k)]
    if missing:
        raise ValueError(f"spec 缺少必填字段: {missing}")
    if not isinstance(spec["segments"], list) or not spec["segments"]:
        raise ValueError("spec.segments 必须为非空列表")
    for idx, seg in enumerate(spec["segments"], 1):
        for k in ("track", "slug", "title", "mv_title", "words", "start", "end"):
            if k not in seg:
                raise ValueError(f"第 {idx} 段缺少字段 {k}")
        if float(seg["end"]) <= float(seg["start"]):
            raise ValueError(f"第 {idx} 段 end 必须大于 start")


def build_mv_bounds_grid(results: list[dict], out_jpg: str, tmp_dir: str) -> None:
    os.makedirs(tmp_dir, exist_ok=True)
    imgs = []
    for r in results:
        mv_path = r["mv_path"]
        dur = r["mv_duration"]
        f1 = os.path.join(tmp_dir, f"mv{r['track']}_start.jpg")
        f2 = os.path.join(tmp_dir, f"mv{r['track']}_end.jpg")
        run(["ffmpeg", "-y", "-v", "error", "-ss", "0.35", "-i", mv_path, "-frames:v", "1", "-vf", "scale=480:-1", f1])
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, dur - 0.75):.2f}", "-i", mv_path, "-frames:v", "1", "-vf", "scale=480:-1", f2])
        imgs.extend([f1, f2])
    if not imgs:
        return
    rows = len(results)
    layout = "|".join(f"{'0' if c == 0 else 'w0'}_{'0' if r == 0 else '+'.join(f'h{k*2}' for k in range(r))}" for r in range(rows) for c in range(2))
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for im in imgs:
        cmd += ["-i", im]
    cmd += ["-filter_complex", f"xstack=inputs={len(imgs)}:layout={layout}", out_jpg]
    run(cmd)


def sanitize_filename(name: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name).strip(" .")
    return cleaned or fallback


def main() -> int:
    parser = argparse.ArgumentParser(description="批量渲染优化 FLAC 单曲与帧级精剪 4K MV，并生成 manifest.json 与首尾帧校验图。")
    parser.add_argument("--spec", required=True, help="本期节目 JSON 配置文件路径")
    parser.add_argument("--out-dir", required=True, help="成品输出目录")
    parser.add_argument("--encoder", default="auto", help="H.264 视频编码器（默认 auto 自动探测硬件编码）")
    parser.add_argument("--skip-mv", action="store_true", help="仅渲染优化 FLAC 音频，跳过 MV 渲染")
    args = parser.parse_args()

    with open(args.spec, encoding="utf-8") as f:
        spec = json.load(f)
    validate_spec(spec)

    src = spec["source_video"]
    thumb = spec["cover_image"]
    out_root = os.path.abspath(args.out_dir)
    audio_dir = os.path.join(out_root, "audio")
    mv_dir = os.path.join(out_root, "mv")
    lyrics_dir = os.path.join(out_root, "lyrics")
    cover_jpg = os.path.join(out_root, "cover.jpg")
    for d in (audio_dir, mv_dir, lyrics_dir):
        os.makedirs(d, exist_ok=True)

    run(["ffmpeg", "-y", "-v", "error", "-i", thumb, "-q:v", "2", cover_jpg])
    print("已生成专辑封面:", cover_jpg)

    pre_chain = spec.get("audio_pre_chain", DEFAULT_PRE_CHAIN)
    target_i = float(spec.get("target_lufs", -14.0))
    target_tp = float(spec.get("target_tp", -1.0))
    target_lra = float(spec.get("target_lra", 11.0))
    fade_in = float(spec.get("fade_in", 0.25))
    fade_out = float(spec.get("fade_out", 0.50))
    genre = spec.get("genre", "Hip-Hop/Rap")
    source_codec_note = spec.get("source_codec_note", "YouTube audio mastered to -14 LUFS FLAC")

    enc_name, enc_args = (None, []) if args.skip_mv else detect_h264_encoder(args.encoder)
    if enc_name:
        print(f"使用视频编码器: {enc_name}")

    results = []
    for seg in spec["segments"]:
        start = float(seg["start"])
        end = float(seg["end"])
        dur = round(end - start, 3)
        fade_out_st = max(0.0, round(dur - fade_out, 3))
        composer = seg.get("composer", "")
        beat_title = seg.get("beat_title", "")
        beat_url = seg.get("beat_url", "")

        print(f"\n=== 轨道 {seg['track']}: {seg['title']} ({start:.2f}s -> {end:.2f}s, {dur:.3f}s) ===")
        stats = measure_loudnorm(src, start, dur, pre_chain, target_i, target_tp, target_lra)
        print(f"  Pass-1 实测: I={stats['input_i']} LUFS, TP={stats['input_tp']} dBTP, LRA={stats['input_lra']} LU")

        ln2 = (
            f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:linear=true:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}"
        )
        af_full = (
            f"{pre_chain + ',' if pre_chain else ''}{ln2},"
            f"afade=t=in:st=0:d={fade_in},afade=t=out:st={fade_out_st:.3f}:d={fade_out}"
        )

        beat_part = f" · Beat: '{beat_title}' Prod. {composer}" if beat_title else (f" · Prod. {composer}" if composer else "")
        if beat_url:
            beat_part += f" ({beat_url})"
        comment = (
            f"{spec['episode']} · Words: {seg['words']}{beat_part} · "
            f"Source: {spec['source_url']} [{fmt_mmss(start)}-{fmt_mmss(end)}] ({source_codec_note})"
        )

        flac_path = os.path.join(audio_dir, f"{seg['slug']}.flac")
        flac_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src,
            "-i", cover_jpg,
            "-map", "0:a:0", "-map", "1:v:0",
            "-af", af_full,
            "-c:a", "flac", "-sample_fmt", "s16", "-ar", "48000", "-ac", "2", "-compression_level", "8",
            "-c:v", "copy", "-disposition:v:0", "attached_pic",
            "-metadata:s:v:0", "title=Album cover", "-metadata:s:v:0", "comment=Cover (front)",
            "-metadata", f"TITLE={seg['title']}",
            "-metadata", f"ARTIST={spec['artist']}",
            "-metadata", f"ALBUM={spec['episode']}",
            "-metadata", f"ALBUMARTIST={spec['artist']}",
            "-metadata", f"GENRE={genre}",
            "-metadata", f"LYRICIST={spec['artist']}",
            "-metadata", f"DATE={spec['year']}",
            "-metadata", f"TRACKNUMBER={seg['track']}",
            "-metadata", f"DISCNUMBER={seg.get('disc', 1)}",
            "-metadata", f"COMMENT={comment}",
        ]
        if composer:
            flac_cmd += ["-metadata", f"COMPOSER={composer}"]
        flac_cmd.append(flac_path)
        run(flac_cmd)

        final_ln = measure_loudnorm(flac_path, None, None, "", target_i, target_tp, target_lra)
        flac_probe = probe_media(flac_path)
        print(f"  FLAC 完成: {os.path.basename(flac_path)} | 时长={float(flac_probe['format']['duration']):.3f}s | "
              f"体积={os.path.getsize(flac_path)/1048576:.2f} MiB | 最终 I={final_ln['input_i']} LUFS, TP={final_ln['input_tp']} dBTP")

        entry = {
            "track": seg["track"],
            "slug": seg["slug"],
            "title": seg["title"],
            "mv_title": seg["mv_title"],
            "start": start,
            "end": end,
            "duration": float(flac_probe["format"]["duration"]),
            "flac_path": flac_path,
            "flac_filename": os.path.basename(flac_path),
            "flac_size": os.path.getsize(flac_path),
            "final_lufs": final_ln["input_i"],
            "final_tp": final_ln["input_tp"],
        }

        if not args.skip_mv:
            mv_filename = f"{sanitize_filename(seg['mv_title'], seg['slug'])}.mp4"
            mv_path = os.path.join(mv_dir, mv_filename)
            vf = f"fade=t=in:st=0:d={fade_in},fade=t=out:st={fade_out_st:.3f}:d={fade_out}"
            run([
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src,
                "-i", flac_path,
                "-map", "0:v:0", "-map", "1:a:0",
                "-vf", vf,
                *enc_args,
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart",
                "-metadata", f"title={seg['mv_title']}",
                "-metadata", f"artist={spec['artist']}",
                "-metadata", f"album={spec['episode']}",
                "-metadata", f"date={spec['year']}",
                "-metadata", f"comment={comment}",
                mv_path,
            ])
            mv_probe = probe_media(mv_path)
            v_s = next(s for s in mv_probe["streams"] if s["codec_type"] == "video")
            a_s = next(s for s in mv_probe["streams"] if s["codec_type"] == "audio")
            print(f"  MV 完成: {os.path.basename(mv_path)} | {v_s['width']}x{v_s['height']} {v_s['codec_name']}+{a_s['codec_name']} | "
                  f"时长={float(mv_probe['format']['duration']):.3f}s | 体积={os.path.getsize(mv_path)/1048576:.2f} MiB")
            entry.update({
                "mv_path": mv_path,
                "mv_filename": os.path.basename(mv_path),
                "mv_size": os.path.getsize(mv_path),
                "mv_duration": float(mv_probe["format"]["duration"]),
            })

        results.append(entry)

    if not args.skip_mv and results:
        grid_path = os.path.join(out_root, "mv_bounds_grid.jpg")
        bounds_tmp = os.path.join(out_root, ".bounds_tmp")
        try:
            build_mv_bounds_grid(results, grid_path, bounds_tmp)
        finally:
            shutil.rmtree(bounds_tmp, ignore_errors=True)
        print("\n已生成 MV 首尾帧校验图:", grid_path)

    manifest = os.path.join(out_root, "manifest.json")
    with open(manifest, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("全部渲染完成，清单已写入:", manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
