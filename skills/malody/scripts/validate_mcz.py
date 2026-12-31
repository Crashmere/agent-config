#!/usr/bin/env python3
"""校验 Malody .mc / .mcz 格式合法性，并输出 4K 难度、人体工学与防单调变化度体检报告。

仅依赖 Python 标准库。用法：
    uv run --no-project python validate_mcz.py <chart.mc | chart.mcz>
    uv run --no-project python validate_mcz.py <chart.mc> --strict
"""

import argparse
import bisect
import json
import math
import os
import statistics
import sys
import zipfile
from collections import Counter


def parse_beat(b):
    if not (isinstance(b, list) and len(b) == 3 and all(isinstance(x, int) for x in b)):
        raise ValueError(f"非法 beat 格式: {b!r}")
    if b[0] < 0 or b[2] <= 0 or not (0 <= b[1] < b[2]):
        raise ValueError(f"beat 数值越界（禁止负拍或非法分数）: {b!r}")
    return b[0] + b[1] / b[2]


def shannon_entropy(counts):
    tot = sum(counts.values())
    if tot == 0:
        return 0.0
    h = 0.0
    for c in counts.values():
        if c > 0:
            p = c / tot
            h -= p * math.log2(p)
    return h


def load_mc_and_assets(path):
    """返回 (mc_dict, mc_name, zip_names_or_None, errors)。"""
    errors = []
    if path.lower().endswith(".mcz") or zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                errors.append(f"ZIP CRC 校验失败: {bad}")
            names = zf.namelist()
            for n in names:
                if "/" in n or "\\" in n:
                    errors.append(f".mcz 未平铺在根目录（存在子目录）: {n}")
                if not n.isascii():
                    errors.append(f".mcz 内部文件名非纯 ASCII（易引发跨平台乱码）: {n}")
            mc_names = [n for n in names if n.lower().endswith(".mc")]
            if not mc_names:
                raise SystemExit(f"错误：{path} 中未找到 .mc 文件")
            mc = json.loads(zf.read(mc_names[0]).decode("utf-8-sig"))
            return mc, mc_names[0], set(names), errors
    with open(path, "r", encoding="utf-8-sig") as f:
        mc = json.load(f)
    return mc, os.path.basename(path), None, errors


def build_beat_to_ms(time_points, offset_ms):
    pts = sorted(
        [(parse_beat(t["beat"]), float(t["bpm"])) for t in time_points if float(t.get("bpm", 0)) > 0],
        key=lambda x: x[0],
    )
    if not pts:
        raise ValueError("time[] 中缺少有效的正数 BPM 点")
    cum_ms = [0.0]
    for i in range(1, len(pts)):
        b0, bpm0 = pts[i - 1]
        cum_ms.append(cum_ms[-1] + (pts[i][0] - b0) * 60000.0 / bpm0)
    b_keys = [p[0] for p in pts]

    def b2ms(b):
        if b <= pts[0][0]:
            return (b - pts[0][0]) * 60000.0 / pts[0][1] - offset_ms
        idx = bisect.bisect_right(b_keys, b) - 1
        b0, bpm0 = pts[idx]
        return cum_ms[idx] + (b - b0) * 60000.0 / bpm0 - offset_ms

    return pts, b2ms


def estimate_malody_tier(avg_nps, p80, p95, peak2, ln_pct=0.0, ln_tap_ov_pct=0.0, ioi_ent=0.0, burst_sub16=0):
    """结合商店非段位实谱与 Dan v3 标尺，综合峰值密度与长条/技术复杂度估算体感档位。"""
    # 技术加成：复调长条（长条夹单点/高 LN 占比）与高频变速/短爆发会在较低平均 NPS 下显著抬升体感难度
    ln_bonus = min(3.2, ln_tap_ov_pct * 0.11 + max(0.0, ln_pct - 12.0) * 0.04)
    tech_bonus = min(1.5, max(0.0, ioi_ent - 1.7) * 0.8 + min(1.0, burst_sub16 / 60.0) * 0.5)
    # 综合有效强度（兼顾持续密度与峰值爆发，避免低 BPM 动态谱被平均 NPS 低估）
    eff_score = 0.45 * avg_nps + 0.30 * p95 + 0.25 * peak2 + ln_bonus + tech_bonus

    if eff_score < 9.5 and peak2 < 12.0:
        return "约 Lv.14–19（入门 / 偏简，低于 Lv.20 底线）"
    if eff_score < 12.2:
        return "约 Lv.20–23（商店中级 / Regular 1 段区间）"
    if eff_score < 14.8:
        return "约 Lv.24–26（商店主力高难 / Regular 2 段区间）"
    if eff_score < 17.6:
        return "约 Lv.27–28（商店精品高难 / Regular 3 段区间）"
    if eff_score < 21.0:
        return "约 Lv.29–30（Regular 4 段 / 商店顶级区间）"
    return "约 Extra Dan v3 / Lv.31+ 区间"


def analyze_chart(path):
    mc, mc_name, zip_names, errors = load_mc_and_assets(path)
    warnings = []
    monotony_notes = []

    for req_key in ("meta", "time", "note"):
        if req_key not in mc:
            errors.append(f"缺少顶层必需字段: {req_key}")
    if errors and ("meta" not in mc or "time" not in mc or "note" not in mc):
        return {"errors": errors, "warnings": warnings, "monotony_notes": monotony_notes}

    meta = mc["meta"]
    mode = meta.get("mode")
    keys = int(meta.get("mode_ext", {}).get("column", 0) or 0)
    if mode != 0:
        warnings.append(f"当前 mode={mode}（非 Key 模式 0），4K 人体工学指标仅供参考")

    bg = meta.get("background", "")
    if zip_names is not None and bg and bg not in zip_names:
        errors.append(f"meta.background 引用文件不存在于 .mcz 中: {bg}")

    notes_raw = mc["note"]
    bgms = [n for n in notes_raw if n.get("type") == 1 and "column" not in n]
    if len(bgms) != 1:
        errors.append(f"BGM 音频事件（type=1 且无 column）数量应为 1，实际为 {len(bgms)}")
    offset_ms = float(bgms[0].get("offset", 0)) if bgms else 0.0
    sound_name = bgms[0].get("sound", "") if bgms else ""
    if zip_names is not None and sound_name and sound_name not in zip_names:
        errors.append(f"BGM sound 引用文件不存在于 .mcz 中: {sound_name}")
    if sound_name.lower().endswith(".mp3"):
        warnings.append("音频为 .mp3 格式，建议改为 .ogg 以避免编码器头部延迟导致设备间偏移漂移")

    pts, b2ms = build_beat_to_ms(mc["time"], offset_ms)
    bpm0 = pts[0][1]
    sv_count = len(mc.get("effect", []) or [])

    play_notes = [n for n in notes_raw if "column" in n]
    if not play_notes:
        errors.append("谱面中没有任何可游玩音符")
        return {"errors": errors, "warnings": warnings, "monotony_notes": monotony_notes}

    parsed = []
    for n in play_notes:
        col = n["column"]
        if not isinstance(col, int) or (keys > 0 and not (0 <= col < keys)):
            errors.append(f"非法轨道号 column={col}（总键数={keys}）")
            continue
        b0 = parse_beat(n["beat"])
        t0 = b2ms(b0)
        b1 = parse_beat(n["endbeat"]) if "endbeat" in n else None
        t1 = b2ms(b1) if b1 is not None else None
        if b1 is not None and b1 <= b0:
            errors.append(f"长条 endbeat <= beat: {n}")
        parsed.append((t0, t1, col, b0, b1))

    parsed.sort(key=lambda x: (x[0], x[2]))
    total = len(parsed)
    ln_items = [x for x in parsed if x[1] is not None]
    lns = len(ln_items)
    ts_s = [x[0] / 1000.0 for x in parsed]
    dur_s = max(1.0, ts_s[-1] - ts_s[0])
    avg_nps = total / dur_s

    # 2 秒滑动窗口 NPS 分布
    w_nps = []
    t_cur = ts_s[0]
    while t_cur <= ts_s[-1] - 1.5:
        cnt = bisect.bisect_left(ts_s, t_cur + 2.0) - bisect.bisect_left(ts_s, t_cur)
        w_nps.append((t_cur, cnt / 2.0))
        t_cur += 0.25
    w_vals = sorted(x[1] for x in w_nps) if w_nps else [avg_nps]
    w_raw = [x[1] for x in w_nps] if w_nps else [avg_nps]
    peak_t, peak_nps = max(w_nps, key=lambda x: x[1]) if w_nps else (ts_s[0], avg_nps)
    p10 = w_vals[int(len(w_vals) * 0.10)]
    p50 = w_vals[len(w_vals) // 2]
    p80 = w_vals[int(len(w_vals) * 0.80)]
    p95 = w_vals[int(len(w_vals) * 0.95)]
    nps_std = statistics.pstdev(w_raw) if len(w_raw) > 1 else 0.0
    nps_cv = nps_std / max(avg_nps, 0.01)
    dyn_range = p95 - p10

    abrupt_shifts = 0
    cooldown = 0
    for i in range(8, len(w_raw)):
        if cooldown > 0:
            cooldown -= 1
            continue
        if abs(w_raw[i] - w_raw[i - 8]) >= 5.0:
            abrupt_shifts += 1
            cooldown = 8

    # 按时间聚合行（容差 3 ms）
    rows = []
    for item in parsed:
        if rows and abs(item[0] - rows[-1][0]) < 3.0:
            rows[-1][1].append(item)
        else:
            rows.append([item[0], [item]])

    n_rows = len(rows)
    chord_c = Counter(len(r[1]) for r in rows)
    col_c = Counter(x[2] for x in parsed)

    # 1/16 拍位填满率、同手双押、键型熵与三元独特率
    total_beats = max(1.0, parsed[-1][3] - parsed[0][3])
    slot_fill = n_rows / (total_beats * 4.0)

    masks = []
    same_hand_2k = 0
    total_2k = 0
    for _, r_notes in rows:
        m = 0
        cols = set()
        for it in r_notes:
            m |= 1 << it[2]
            cols.add(it[2])
        masks.append(m)
        if len(cols) == 2:
            total_2k += 1
            if m in (0b0011, 0b1100):
                same_hand_2k += 1
    same_hand_2k_pct = (same_hand_2k / total_2k * 100.0) if total_2k else 0.0

    trigrams = list(zip(masks[:-2], masks[1:-1], masks[2:]))
    trigram_uniq = len(set(trigrams)) / max(1, len(trigrams))

    # 纵连、双押连打、节奏步长熵、留白、倚音、长条碰撞与复调统计
    deltas = []
    ioi_ticks = []
    rest_s = 0.0
    rest_events = 0
    burst_sub16 = 0
    flams = 0
    jk_sub16 = 0
    jk_fast = 0
    jk_3 = 0
    jk_4plus = 0
    cj = 0
    ln_overlap = 0
    short_ln_gap = 0
    dup_note = 0

    step16_ms = 60000.0 / bpm0 / 4.0
    sub16_thr = step16_ms * 0.88
    fast_thr = max(150.0, step16_ms * 1.15)
    # 尾判粘连阈值：取 min(120 ms, 1/8 拍)，避免低 BPM 下把 130–250 ms 的舒适短长条误判为粘连
    min_ln_gap_ms = min(120.0, 60000.0 / bpm0 / 2.0 - 8.0)

    for i in range(1, n_rows):
        dt = rows[i][0] - rows[i - 1][0]
        db = rows[i][1][0][3] - rows[i - 1][1][0][3]
        deltas.append(dt)
        qt = min(192, max(1, int(round(db * 48))))
        ioi_ticks.append(qt)
        if dt >= 600.0:
            rest_s += dt / 1000.0
            rest_events += 1
        if 0.005 < db < 0.21:
            burst_sub16 += 1
        if len(rows[i][1]) >= 2 and len(rows[i - 1][1]) >= 2 and dt <= 220.0:
            cj += 1

    for i in range(1, n_rows - 1):
        dt = rows[i][0] - rows[i - 1][0]
        dt_prev = rows[i - 1][0] - rows[i - 2][0] if i >= 2 else 999.0
        dt_next = rows[i + 1][0] - rows[i][0]
        if 10.0 <= dt <= 68.0 and (dt_prev >= 120.0 or dt_next >= 120.0):
            flams += 1

    ioi_ent = shannon_entropy(Counter(ioi_ticks))
    ioi_chg = sum(1 for i in range(1, len(ioi_ticks)) if abs(ioi_ticks[i] - ioi_ticks[i - 1]) >= 2) / max(
        1, len(ioi_ticks) - 1
    )

    # 长条复调夹单点 & 尾判同步统计
    ln_tap_ov = 0
    ln_rel_sync = 0
    if ln_items:
        lns_sorted = sorted(ln_items, key=lambda x: x[0])
        p_ln = 0
        cur_active = []
        for x in parsed:
            t0 = x[0]
            while p_ln < len(lns_sorted) and lns_sorted[p_ln][0] < t0 - 4.0:
                cur_active.append(lns_sorted[p_ln])
                p_ln += 1
            cur_active = [a for a in cur_active if a[1] > t0 + 4.0]
            if any(a[2] != x[2] for a in cur_active):
                ln_tap_ov += 1

        row_ts = [r[0] for r in rows]
        for x in ln_items:
            t1 = x[1]
            idx = bisect.bisect_left(row_ts, t1 - 12.0)
            synced = False
            while idx < len(row_ts) and row_ts[idx] <= t1 + 12.0:
                if any(it[2] != x[2] for it in rows[idx][1]):
                    synced = True
                    break
                idx += 1
            if synced:
                ln_rel_sync += 1

    ln_tap_ov_pct = ln_tap_ov / total * 100.0
    ln_rel_sync_pct = (ln_rel_sync / lns * 100.0) if lns else 0.0

    # 8 秒窗口相邻段落质感切换度（sec_shift）与长条段落波动
    win_vecs = []
    win_ln_pcts = []
    w_len = 8.0
    n_wins = max(1, int((ts_s[-1] - ts_s[0]) // w_len))
    for wi in range(n_wins):
        wa, wb = (ts_s[0] + wi * w_len) * 1000.0, (ts_s[0] + (wi + 1) * w_len) * 1000.0
        w_rows = [r for r in rows if wa <= r[0] < wb]
        if len(w_rows) < 6:
            continue
        w_notes = sum(len(r[1]) for r in w_rows)
        w_nps_v = w_notes / w_len
        w_2k = sum(1 for r in w_rows if len(r[1]) == 2) / len(w_rows)
        w_3k = sum(1 for r in w_rows if len(r[1]) >= 3) / len(w_rows)
        w_ln = sum(1 for r in w_rows for it in r[1] if it[1] is not None) / max(1, w_notes)
        win_ln_pcts.append(w_ln * 100.0)
        w_dts = [w_rows[k][0] - w_rows[k - 1][0] for k in range(1, len(w_rows))]
        w_ioi_c = sum(1 for k in range(1, len(w_dts)) if abs(w_dts[k] - w_dts[k - 1]) > 25.0) / max(
            1, len(w_dts) - 1
        )
        w_masks = []
        for r in w_rows:
            m = 0
            for it in r[1]:
                m |= 1 << it[2]
            w_masks.append(m)
        w_jk = sum(
            1 for k in range(1, len(w_rows)) if (w_masks[k] & w_masks[k - 1]) and (w_rows[k][0] - w_rows[k - 1][0]) <= 170.0
        ) / max(1, len(w_rows) - 1)
        w_me = shannon_entropy(Counter(w_masks)) / 4.0
        win_vecs.append([w_nps_v / 15.0, w_2k, w_3k * 2.0, w_ln, w_ioi_c, w_jk, w_me])

    sec_shift = 0.0
    if len(win_vecs) >= 2:
        sec_shift = sum(
            math.sqrt(sum((a - b) ** 2 for a, b in zip(win_vecs[k], win_vecs[k - 1])))
            for k in range(1, len(win_vecs))
        ) / (len(win_vecs) - 1)
    ln_sec_std = statistics.pstdev(win_ln_pcts) if len(win_ln_pcts) > 1 else 0.0

    for c in range(max(keys, 4)):
        cn = [x for x in parsed if x[2] == c]
        streak = 0
        for i in range(1, len(cn)):
            p, cur = cn[i - 1], cn[i]
            dt = cur[0] - p[0]
            if dt < 3.0:
                dup_note += 1
            if p[1] is not None:
                if cur[0] <= p[1] + 2.0:
                    ln_overlap += 1
                elif cur[0] - p[1] < min_ln_gap_ms:
                    short_ln_gap += 1
            if dt < sub16_thr:
                jk_sub16 += 1
            elif dt <= fast_thr:
                jk_fast += 1
            if dt <= fast_thr:
                streak += 1
                if streak == 2:
                    jk_3 += 1
                elif streak >= 3:
                    jk_4plus += 1
            else:
                streak = 0

    deltas.sort()
    dt10 = deltas[int(len(deltas) * 0.10)] if deltas else 0.0
    dt25 = deltas[int(len(deltas) * 0.25)] if deltas else 0.0

    if ln_overlap > 0:
        errors.append(f"存在 {ln_overlap} 处长条重叠")
    if dup_note > 0:
        errors.append(f"存在 {dup_note} 处同轨同时刻重复音符")
    if short_ln_gap > 0:
        warnings.append(f"存在 {short_ln_gap} 处长条尾判后间距不足 1/8 拍（易误判粘连；若是刻意紧凑 LN 技可保留）")
    if jk_sub16 > 0:
        warnings.append(f"存在 {jk_sub16} 处亚 16 分（< {sub16_thr:.0f} ms）同轨纵连")
    if jk_4plus > 0:
        warnings.append(f"存在 {jk_4plus} 处 4 连及以上快速同轨纵连")

    # 变化度与防单调提示（仅作商店风格参考，不误伤刻意设计的耐力/Jack 风格谱）
    is_jack_style = (jk_fast / max(1, n_rows) >= 0.20) or (cj / max(1, n_rows) >= 0.22)
    if keys == 4 and dur_s >= 45.0:
        if slot_fill > 0.90 and not is_jack_style:
            monotony_notes.append(
                f"1/16 拍位填满率偏高（{slot_fill:.2f}，商店同级中位数 0.59）：若非刻意耐力流，建议在 1–2 小节微尺度留出呼吸切口"
            )
        if nps_cv < 0.22 and not is_jack_style:
            monotony_notes.append(
                f"动态起伏偏平（NPS CV={nps_cv:.2f}，动态落差={dyn_range:.1f}）：若歌曲本身富有张力变化，建议拉开柔和段与爆发段反差"
            )
        if sec_shift < 0.24:
            monotony_notes.append(
                f"相邻段落切换度偏弱（sec_shift={sec_shift:.2f}，商店中位数 0.37）：各段落配方过于雷同，建议融汇 Tech 流/Jack/灵动长条/纯单点爆发"
            )
        if ioi_ent < 1.05 and ioi_chg < 0.16 and not is_jack_style:
            monotony_notes.append(
                f"节奏步长高度锁定（IOI 熵={ioi_ent:.2f}，步长变化率={ioi_chg:.2f}）：若非纯 Jack/耐力流，建议引入附点呼吸、灵动快小段或 1/24-1/32 换挡"
            )
        if total_2k >= 30 and same_hand_2k_pct < 20.0:
            monotony_notes.append(
                f"同手双押比例偏低（{same_hand_2k_pct:.1f}%，商店中位数 42.0%）：过度规避 OO../..OO 会损失手型反差与镜像呼应"
            )

    ln_pct = round(lns / total * 100, 1)
    tier_est = estimate_malody_tier(
        avg_nps, p80, p95, peak_nps, ln_pct=ln_pct, ln_tap_ov_pct=ln_tap_ov_pct, ioi_ent=ioi_ent, burst_sub16=burst_sub16
    )

    return {
        "file": mc_name,
        "title": meta.get("song", {}).get("title", ""),
        "artist": meta.get("song", {}).get("artist", ""),
        "version": meta.get("version", ""),
        "keys": keys,
        "bpm": bpm0,
        "bpm_changes": len(pts) - 1,
        "sv_count": sv_count,
        "offset_ms": offset_ms,
        "sound": sound_name,
        "total_notes": total,
        "taps": total - lns,
        "lns": lns,
        "ln_pct": ln_pct,
        "ln_tap_ov_pct": round(ln_tap_ov_pct, 1),
        "ln_rel_sync_pct": round(ln_rel_sync_pct, 1),
        "ln_sec_std": round(ln_sec_std, 1),
        "first_s": round(ts_s[0], 2),
        "last_s": round(ts_s[-1], 2),
        "dur_s": round(dur_s, 1),
        "avg_nps": round(avg_nps, 2),
        "p10": round(p10, 1),
        "p50": round(p50, 1),
        "p80": round(p80, 1),
        "p95": round(p95, 1),
        "peak2": round(peak_nps, 1),
        "peak_t": peak_t,
        "nps_cv": round(nps_cv, 3),
        "dyn_range": round(dyn_range, 1),
        "rest_pct": round(rest_s / dur_s * 100.0, 1),
        "rest_events": rest_events,
        "abrupt_shifts": abrupt_shifts,
        "slot_fill": round(slot_fill, 2),
        "sec_shift": round(sec_shift, 3),
        "ioi_ent": round(ioi_ent, 2),
        "ioi_chg": round(ioi_chg, 2),
        "trigram_uniq": round(trigram_uniq, 2),
        "same_hand_2k_pct": round(same_hand_2k_pct, 1),
        "burst_sub16": burst_sub16,
        "flams": flams,
        "col_counts": [col_c[i] for i in range(max(keys, 4))],
        "chord_pct": {k: round(chord_c[k] / n_rows * 100, 1) for k in sorted(chord_c)},
        "chord_cnt": dict(sorted(chord_c.items())),
        "dt10": round(dt10, 0),
        "dt25": round(dt25, 0),
        "jk_sub16": jk_sub16,
        "jk_fast": jk_fast,
        "jk_3": jk_3,
        "jk_4plus": jk_4plus,
        "cj": cj,
        "ln_overlap": ln_overlap,
        "short_ln_gap": short_ln_gap,
        "dup_note": dup_note,
        "tier_est": tier_est,
        "errors": errors,
        "warnings": warnings,
        "monotony_notes": monotony_notes,
    }


def main():
    parser = argparse.ArgumentParser(description="校验 Malody .mc/.mcz 格式并输出 4K 难度、人体工学与防单调体检报告")
    parser.add_argument("target", help=".mc 或 .mcz 文件路径")
    parser.add_argument("--strict", action="store_true", help="将 warning 也视为非零退出码")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    res = analyze_chart(args.target)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print("=" * 78)
        print(f"Malody 谱面体检: {res.get('artist','')} - {res.get('title','')} [{res.get('version','')}]")
        print("=" * 78)
        if "total_notes" in res:
            print(
                f"基础信息  : {res['keys']}K | BPM={res['bpm']} (变速={res['bpm_changes']}, SV={res['sv_count']}) | "
                f"offset={res['offset_ms']:.0f}ms | audio={res['sound']}"
            )
            print(
                f"物量时长  : {res['total_notes']} 键（单点 {res['taps']} / 长条 {res['lns']} [{res['ln_pct']}%]）| "
                f"{res['first_s']}s -> {res['last_s']}s ({res['dur_s']}s)"
            )
            pt = res["peak_t"]
            print(
                f"NPS 曲线  : Avg={res['avg_nps']} | P10={res['p10']} P50={res['p50']} P80={res['p80']} P95={res['p95']} "
                f"| Peak(2s)={res['peak2']} @ {int(pt//60):02d}:{pt%60:05.2f}"
            )
            print(f"体感估算  : {res['tier_est']}")
            cc = res["col_counts"][: res["keys"] or 4]
            tot = max(1, res["total_notes"])
            print("轨道均衡  : " + "  ".join(f"C{i}={c} ({c/tot*100:.1f}%)" for i, c in enumerate(cc)))
            if len(cc) == 4:
                lh, rh = cc[0] + cc[1], cc[2] + cc[3]
                print(f"双手均衡  : 左手={lh} ({lh/tot*100:.1f}%) | 右手={rh} ({rh/tot*100:.1f}%)")
            print(
                "键型分布  : "
                + "  ".join(f"{k}K={res['chord_cnt'][k]} ({res['chord_pct'][k]}%)" for k in res["chord_pct"])
                + f"  | 同手2K={res['same_hand_2k_pct']}%"
            )
            print(
                f"节奏与技术: dt10={res['dt10']:.0f}ms dt25={res['dt25']:.0f}ms | 16分纵连={res['jk_fast']} "
                f"(3连={res['jk_3']}, 4+连={res['jk_4plus']}, 亚16分={res['jk_sub16']}) | 双押连打(CJ)={res['cj']} "
                f"| 亚16分爆发={res['burst_sub16']} | 倚音Flam={res['flams']}"
            )
            print(
                f"变化与动态: 1/16填满率={res['slot_fill']} | NPS_CV={res['nps_cv']} 落差={res['dyn_range']} "
                f"突变={res['abrupt_shifts']} 留白={res['rest_pct']}%({res['rest_events']}次) | 段落切换={res['sec_shift']}"
            )
            print(
                f"织体丰富度: IOI熵={res['ioi_ent']} 步长变化={res['ioi_chg']} 三元独特={res['trigram_uniq']} | "
                f"长条夹单点={res['ln_tap_ov_pct']}% 尾判同步={res['ln_rel_sync_pct']}% 长条波动={res['ln_sec_std']}"
            )
            print(
                f"物理红线  : 长条重叠={res['ln_overlap']} | 重复音符={res['dup_note']} | 尾判紧贴(参考)={res['short_ln_gap']}"
            )
        if res["errors"]:
            print("\n[硬错误 - 必须修复]")
            for e in res["errors"]:
                print("  -", e)
        if res["warnings"]:
            print("\n[手感参考提示 - 若属刻意创意设计可保留，否则排查算法误叠]")
            for w in res["warnings"]:
                print("  -", w)
        if res.get("monotony_notes"):
            print("\n[变化度与防单调提示 - 对标商店非段位精品实谱]")
            for m in res["monotony_notes"]:
                print("  -", m)
        if not res["errors"] and not res["warnings"] and not res.get("monotony_notes"):
            print("\n结论: 格式、手感与变化度体检全部通过。")

    if res["errors"] or (args.strict and res["warnings"]):
        sys.exit(1)


if __name__ == "__main__":
    main()
