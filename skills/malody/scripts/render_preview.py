#!/usr/bin/env python3
"""渲染 Malody 4K 谱面密度与落键预览图（chart_preview.png），并合成带打击音（Hitsound）的听测片段。

需在包含 numpy、soundfile、matplotlib 与 ffmpeg 的环境中运行（如 nas 的 /opt/lilt/bin/lyrics-model/venv/bin/python）。
用法：
    python render_preview.py --mc chart.mc --audio mix.wav --out-dir ./preview
    python render_preview.py --mc chart.mc --audio song.ogg --out-dir ./preview --clips 0:42:intro 75:110:chorus
"""

import argparse
import bisect
import json
import os
import subprocess
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches


def parse_beat(b):
    return b[0] + b[1] / b[2]


def make_tick(sr, dur_ms=14.0, freq=2600.0, amp=0.55):
    n = int(sr * dur_ms / 1000.0)
    t = np.arange(n) / sr
    env = np.exp(-t * 320.0)
    ramp = min(n, int(sr * 0.0004))
    env[:ramp] *= np.linspace(0, 1, ramp)
    rng = np.random.RandomState(42)
    sig = amp * env * (
        0.7 * np.sin(2 * np.pi * freq * t)
        + 0.3 * np.sin(2 * np.pi * freq * 1.85 * t)
        + 0.25 * rng.randn(n)
    )
    return sig.astype(np.float32)


def color_for_beat(b):
    frac = abs(b - round(b))
    if frac < 0.03:
        return "#ff4d6d"  # 1/4 红
    if abs(frac - 0.5) < 0.03:
        return "#4cc9f0"  # 1/8 蓝
    if abs(frac - 0.25) < 0.03 or abs(frac - 0.75) < 0.03:
        return "#ffd166"  # 1/16 黄
    return "#c77dff"      # 1/24 & 1/32 紫


def main():
    parser = argparse.ArgumentParser(description="渲染 4K 谱面预览图并合成带打击音对音听测音频")
    parser.add_argument("--mc", required=True, help=".mc 谱面文件路径")
    parser.add_argument("--audio", required=True, help="对应音频路径（.wav/.ogg/.flac）")
    parser.add_argument("--out-dir", required=True, help="输出目录")
    parser.add_argument("--clips", nargs="*", help="自定义听测片段 start:end:label（单位秒），默认自动切前/中/尾 3 段")
    parser.add_argument("--no-audio", action="store_true", help="仅生成预览图，不合成听测音频")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    with open(args.mc, "r", encoding="utf-8") as f:
        mc = json.load(f)

    meta = mc["meta"]
    pts = sorted([(parse_beat(t["beat"]), float(t["bpm"])) for t in mc["time"] if float(t.get("bpm", 0)) > 0])
    cum_ms = [0.0]
    for i in range(1, len(pts)):
        cum_ms.append(cum_ms[-1] + (pts[i][0] - pts[i - 1][0]) * 60000.0 / pts[i - 1][1])
    bgms = [n for n in mc["note"] if n.get("type") == 1 and "column" not in n]
    offset_ms = float(bgms[0].get("offset", 0)) if bgms else 0.0

    def b2ms(b):
        if b <= pts[0][0]:
            return (b - pts[0][0]) * 60000.0 / pts[0][1] - offset_ms
        idx = bisect.bisect_right([p[0] for p in pts], b) - 1
        return cum_ms[idx] + (b - pts[idx][0]) * 60000.0 / pts[idx][1] - offset_ms

    events = []
    for n in mc["note"]:
        if "column" not in n:
            continue
        b0 = parse_beat(n["beat"])
        b1 = parse_beat(n["endbeat"]) if "endbeat" in n else None
        events.append((b2ms(b0), b2ms(b1) if b1 is not None else None, int(n["column"]), b0, b1))
    events.sort(key=lambda x: (x[0], x[2]))

    # 1. 合成带打击音（Hitsound）听测片段
    if not args.no_audio:
        mix, sr = sf.read(args.audio, dtype="float32")
        if mix.ndim == 1:
            mix = np.stack([mix, mix], axis=1)
        dur_s = len(mix) / sr

        tick_s = make_tick(sr, 14.0, 2600.0, 0.50)
        tick_j = make_tick(sr, 18.0, 3200.0, 0.68)
        tick_t = make_tick(sr, 10.0, 1500.0, 0.22)

        by_t = {}
        for t0, t1, col, b0, b1 in events:
            by_t.setdefault(round(t0, 1), []).append((t0, t1, col))

        if args.clips:
            clips = []
            for spec in args.clips:
                p = spec.split(":")
                clips.append((p[2] if len(p) > 2 else f"clip_{p[0]}_{p[1]}", float(p[0]), float(p[1])))
        else:
            last_note_s = events[-1][0] / 1000.0
            mid_s = max(0.0, last_note_s * 0.42)
            tail_s = max(0.0, last_note_s - 45.0)
            clips = [
                ("sync_1_start", 0.0, min(dur_s, 42.0)),
                ("sync_2_mid", mid_s, min(dur_s, mid_s + 35.0)),
                ("sync_3_end", tail_s, min(dur_s, last_note_s + 4.0)),
            ]

        for cname, s0, s1 in clips:
            i0 = max(0, int(s0 * sr))
            i1 = min(len(mix), int(s1 * sr))
            if i1 <= i0:
                continue
            buf = mix[i0:i1].copy() * 0.55
            for grp in by_t.values():
                t_s = grp[0][0] / 1000.0
                if s0 <= t_s < s1 - 0.03:
                    pos = int((t_s - s0) * sr)
                    snd = tick_j if len(grp) >= 2 else tick_s
                    end = min(len(buf), pos + len(snd))
                    buf[pos:end, 0] += snd[: end - pos]
                    buf[pos:end, 1] += snd[: end - pos]
                for t0, t1, col in grp:
                    if t1 is not None:
                        te_s = t1 / 1000.0
                        if s0 <= te_s < s1 - 0.03:
                            pos = int((te_s - s0) * sr)
                            end = min(len(buf), pos + len(tick_t))
                            buf[pos:end, 0] += tick_t[: end - pos]
                            buf[pos:end, 1] += tick_t[: end - pos]
            buf = np.clip(buf, -0.98, 0.98)
            wav_p = os.path.join(args.out_dir, f"{cname}.wav")
            ogg_p = os.path.join(args.out_dir, f"{cname}.ogg")
            sf.write(wav_p, buf, sr)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav_p, "-c:a", "libvorbis", "-q:a", "4", ogg_p], check=True)
            os.remove(wav_p)
            print(f"已生成听测音频: {ogg_p}")

    # 2. 绘制全曲 NPS 曲线 + 6 段 4K 落键预览图
    times_s = [e[0] / 1000.0 for e in events]
    t_end = times_s[-1] + 3.0
    t_grid = np.arange(0, t_end, 0.5)
    nps_curve = [
        (bisect.bisect_left(times_s, tg + 1.0) - bisect.bisect_left(times_s, tg - 1.0)) / 2.0
        for tg in t_grid
    ]
    ymax = max(14.0, float(np.max(nps_curve)) + 3.0)

    fig = plt.figure(figsize=(16, 11), dpi=130, facecolor="#111318")
    gs = fig.add_gridspec(3, 3, height_ratios=[1.1, 1.8, 1.8], hspace=0.35, wspace=0.22)

    ax_top = fig.add_subplot(gs[0, :])
    ax_top.set_facecolor("#181c24")
    ax_top.fill_between(t_grid, nps_curve, color="#4cc9f0", alpha=0.25)
    ax_top.plot(t_grid, nps_curve, color="#4cc9f0", lw=1.8)
    ax_top.axhline(10.5, color="#f72585", ls="--", lw=0.9, alpha=0.6, label="10.5 NPS (Dan 3 Avg)")
    ax_top.axhline(15.0, color="#ffbe0b", ls="--", lw=0.9, alpha=0.6, label="15.0 NPS (Dan 3 P95)")
    ax_top.set_xlim(0, t_end)
    ax_top.set_ylim(0, ymax)
    ax_top.set_ylabel("NPS (2s rolling)", color="#e0e6f0", fontsize=9)
    ax_top.set_xlabel("Time (s)", color="#e0e6f0", fontsize=9)
    title_str = f"{meta.get('song',{}).get('artist','')} - {meta.get('song',{}).get('title','')} [{meta.get('version','')}] | BPM={pts[0][1]} offset={offset_ms:.0f}ms"
    ax_top.set_title(title_str, color="white", fontsize=11.5, fontweight="bold")
    ax_top.tick_params(colors="#a0aac0", labelsize=8)
    ax_top.legend(loc="lower right", fontsize=8, facecolor="#181c24", edgecolor="#333a4a", labelcolor="#e0e6f0")

    b_min = events[0][3]
    b_max = events[-1][3]
    span = max(24.0, b_max - b_min)
    # 均匀选取 6 个 16 拍窗口（起/前中/中/中后/高潮/尾声）
    fracs = [0.0, 0.18, 0.38, 0.58, 0.78, 0.94]
    grid_pos = [gs[1, 0], gs[1, 1], gs[1, 2], gs[2, 0], gs[2, 1], gs[2, 2]]

    for spec, frac in zip(grid_pos, fracs):
        b_lo = max(b_min, min(b_max - 16.0, int((b_min + span * frac) // 4) * 4))
        b_hi = b_lo + 16.0
        ax = fig.add_subplot(spec)
        ax.set_facecolor("#14171f")
        for c in range(5):
            ax.axvline(c, color="#2c3345", lw=1.0)
        for b in range(int(b_lo), int(b_hi) + 1):
            is_bar = (b % 4 == 0)
            ax.axhline(b, color="#5a6580" if is_bar else "#252b3b", lw=1.1 if is_bar else 0.5)
        for t0, t1, col, b0, b1 in events:
            if b1 is not None:
                if b1 < b_lo or b0 > b_hi:
                    continue
                ax.add_patch(patches.Rectangle(
                    (col + 0.16, max(b_lo, b0)), 0.68, min(b_hi, b1) - max(b_lo, b0),
                    facecolor="#06d6a0", alpha=0.45, edgecolor="#06d6a0", lw=1.0,
                ))
                if b_lo <= b0 <= b_hi:
                    ax.add_patch(patches.Rectangle(
                        (col + 0.08, b0 - 0.12), 0.84, 0.24,
                        facecolor="#06d6a0", edgecolor="white", lw=0.6,
                    ))
            else:
                if not (b_lo <= b0 <= b_hi):
                    continue
                ax.add_patch(patches.Rectangle(
                    (col + 0.08, b0 - 0.12), 0.84, 0.24,
                    facecolor=color_for_beat(b0), edgecolor="#111318", lw=0.5,
                ))
        ax.set_xlim(0, 4)
        ax.set_ylim(b_lo - 0.5, b_hi + 0.5)
        ax.set_xticks([0.5, 1.5, 2.5, 3.5])
        ax.set_xticklabels(["D", "F", "J", "K"], color="#cfd8ea", fontsize=9, fontweight="bold")
        ax.set_ylabel("Beat", color="#a0aac0", fontsize=8)
        t_lo = b2ms(b_lo) / 1000.0
        ax.set_title(f"Beats {int(b_lo)}-{int(b_hi)} (@ {int(max(0,t_lo)//60):02d}:{max(0,t_lo)%60:04.1f})", color="#f0f4ff", fontsize=9.5, fontweight="bold")
        ax.tick_params(colors="#8d99ae", labelsize=7.5)

    out_png = os.path.join(args.out_dir, "chart_preview.png")
    plt.savefig(out_png, dpi=130, bbox_inches="tight", facecolor=fig.get_facecolor())
    print(f"已生成预览图: {out_png}")


if __name__ == "__main__":
    main()
