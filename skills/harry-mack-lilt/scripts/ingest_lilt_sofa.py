#!/usr/bin/env python3
"""在 nas 上批量上传优化 FLAC 单曲与 4K MV 至 Lilt，运行分段链式 SOFA 逐字对齐并维护单曲集歌单。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "http://127.0.0.1:18089/lilt/api"
DEFAULT_ORIGIN = "http://127.0.0.1:18089"
DEFAULT_SOFA_DICT = "/opt/lilt/bin/lyrics-model/model/english-dictionary.txt"
CHUNK_SIZE = 16 * 1024 * 1024  # 16 MiB（低于 Lilt 单片 32 MiB 上限）

SUNG_UNIT = re.compile(r"[\u3400-\u9fff]|['\u2019]?[A-Za-z]+(?:['\u2019][A-Za-z]+)*")

# 高频说唱与 Harry Mack 专有名词 OOV 音素覆盖表（单音素须以 '/' 开头）
DEFAULT_OOV_PRONUNCIATION = {
    "'less": "l/eh/s",
    "ayy": "/ey",
    "bruh": "b/r/ah",
    "dap": "d/ae/p",
    "dawg": "d/ao/g",
    "douchebag": "d/uw/sh/b/ae/g",
    "freestyle's": "f/r/iy/s/t/ay/l/z",
    "freestyles": "f/r/iy/s/t/ay/l/z",
    "gon": "g/ao/n",
    "gt": "jh/iy/t/iy",
    "hella": "hh/eh/l/ah",
    "homie": "hh/ow/m/iy",
    "hoodie": "hh/uh/d/iy",
    "i'ma": "ay/m/ah",
    "illest": "ih/l/ih/s/t",
    "kickflip": "k/ih/k/f/l/ih/p",
    "leds": "eh/l/iy/d/iy/z",
    "minecraft": "m/ay/n/k/r/ae/f/t",
    "omegle": "ow/m/iy/g/ah/l",
    "realest": "r/iy/l/ih/s/t",
    "repping": "r/eh/p/ih/ng",
    "steez": "s/t/iy/z",
    "swag": "s/w/ae/g",
    "vamanos": "v/aa/m/ah/n/ow/s",
    "wheelie": "w/iy/l/iy",
}


def cross_basename(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def fmt_lrc_ts(ms: int) -> str:
    ms = max(0, int(round(ms)))
    m = ms // 60000
    s = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{m:02d}:{s:02d}.{rem:03d}"


def normalize_pronunciation_entry(entry: str) -> str:
    entry = entry.strip().lower().replace("\u2019", "'")
    return entry


def load_sofa_vocab(dict_path: str) -> set[str]:
    vocab: set[str] = set()
    with open(dict_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                vocab.add(line.strip().split("\t", 1)[0])
    return vocab


def build_pronunciation_override(text: str, vocab: set[str], oov_map: dict[str, str]) -> str:
    matches = list(SUNG_UNIT.finditer(text))
    if not matches:
        return ""
    tokens: list[str] = []
    needs_override = False
    for m in matches:
        w = m.group(0).lower().replace("\u2019", "'")
        if w in vocab:
            tokens.append(w)
        elif w in oov_map:
            tokens.append(normalize_pronunciation_entry(oov_map[w]))
            needs_override = True
        else:
            raise ValueError(f"英语词 '{w}' 不在 SOFA 词典或 OOV 覆盖表中（所在行: {text!r}）")
    return " ".join(tokens) if needs_override else ""


def find_missing_oov_words(lyrics_tracks: list[dict], vocab: set[str], oov_map: dict[str, str]) -> list[str]:
    missing: set[str] = set()
    for t in lyrics_tracks:
        for row in t["lines"]:
            kind, en = row[1], row[2]
            if kind != "rap":
                continue
            for m in SUNG_UNIT.finditer(en):
                w = m.group(0).lower().replace("\u2019", "'")
                if w not in vocab and w not in oov_map:
                    missing.add(w)
    return sorted(missing)


def format_enhanced_en_line(aligned_row: dict | None, fallback_text: str, line_ms: int) -> str:
    words = aligned_row.get("words") if aligned_row else None
    if not words:
        return f"[{fmt_lrc_ts(line_ms)}]{fallback_text}"
    parts = []
    for w in words:
        w_start = max(line_ms, int(round(w["start"])))
        parts.append(f"<{fmt_lrc_ts(w_start)}>{w['text']}")
    return f"[{fmt_lrc_ts(line_ms)}]" + "".join(parts)


def build_bilingual_lrc(meta: dict, lines_spec: list, aligned_map: dict, track_dur_ms: int) -> str:
    beat_title = meta.get("beat_title", "")
    composer = meta.get("composer", "")
    words = meta.get("words", "")
    credit_parts = []
    if beat_title:
        credit_parts.append(f"Beat: '{beat_title}'" + (f" Prod. {composer}" if composer else ""))
    elif composer:
        credit_parts.append(f"Prod. {composer}")
    if words:
        credit_parts.append(f"Words: {words}")

    out = [
        f"[ti:{meta['title']}]",
        f"[ar:{meta['artist']}]",
        f"[al:{meta['album']}]",
        "[by:Antigravity + Lilt SOFA]",
    ]
    if credit_parts:
        out.append(f"[00:00.000]{' | '.join(credit_parts)}")

    prev_ms = 500
    for idx, row in enumerate(lines_spec):
        orig_sec, kind, en, zh = row[0], row[1], row[2], row[3]
        row_id = f"r_{idx}"
        rel_ms = max(500, int(round((float(orig_sec) - float(meta["start"])) * 1000)))
        rel_ms = min(rel_ms, max(500, track_dur_ms - 500))

        if kind == "rap" and row_id in aligned_map:
            al = aligned_map[row_id]
            ms = max(prev_ms, int(round(al["time"])))
            en_line = format_enhanced_en_line(al, en, ms)
        else:
            ms = max(prev_ms, rel_ms)
            en_line = f"[{fmt_lrc_ts(ms)}]{en}"

        out.append(en_line)
        if zh:
            out.append(f"[{fmt_lrc_ts(ms)}]{zh}")
        prev_ms = ms

    return "\n".join(out) + "\n"


class LiltClient:
    def __init__(self, base: str, origin: str):
        self.base = base.rstrip("/")
        self.origin = origin

    def req(self, route: str, method: str = "GET", payload=None, raw_bytes: bytes | None = None,
            extra_headers: dict | None = None, timeout: int = 600):
        url = self.base + route
        headers = {"Origin": self.origin}
        body = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        elif raw_bytes is not None:
            body = raw_bytes
        if extra_headers:
            headers.update(extra_headers)
        r = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            err = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {e.code} {method} {route}: {err}") from e

    def json(self, route: str, method: str = "GET", payload=None, raw_bytes: bytes | None = None,
             extra_headers: dict | None = None, timeout: int = 600) -> dict:
        _, _, data = self.req(route, method, payload, raw_bytes, extra_headers, timeout)
        return json.loads(data.decode("utf-8")) if data else {}

    def upload_media(self, path: str, kind: str = "audio") -> tuple[dict, str, int]:
        size = os.path.getsize(path)
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while b := f.read(1024 * 1024):
                h.update(b)
        fp = h.hexdigest()
        upload = self.json("/uploads", method="POST", payload={
            "filename": os.path.basename(path),
            "size": size,
            "fingerprint": fp,
            "kind": kind,
        })["upload"]

        if not upload.get("duplicate") and upload.get("status") == "uploading":
            with open(path, "rb") as f:
                while upload["offset"] < size:
                    offset = upload["offset"]
                    f.seek(offset)
                    chunk = f.read(min(CHUNK_SIZE, size - offset))
                    ack = self.json(
                        f"/uploads/{urllib.parse.quote(upload['id'])}",
                        method="PATCH",
                        raw_bytes=chunk,
                        extra_headers={
                            "Content-Type": "application/octet-stream",
                            "Upload-Offset": str(offset),
                        },
                    )
                    upload = ack["upload"]

        done = self.json(f"/uploads/{urllib.parse.quote(upload['id'])}/complete", method="POST", payload={})
        return done, fp, size


def run_windowed_sofa(client: LiltClient, track: dict, rap_items: list[dict], duration_ms: int,
                      vocab: set[str], oov_map: dict[str, str], step: int = 14, lookahead: int = 3) -> tuple[dict, list[str]]:
    aligned_all: dict[str, dict] = {}
    job_ids: list[str] = []
    pos = 0
    prev_end_ms: int | None = None
    n = len(rap_items)

    while pos < n:
        keep_end = min(n, pos + step)
        win_end = min(n, keep_end + lookahead) if keep_end < n else n
        chunk = rap_items[pos:win_end]

        if prev_end_ms is None:
            start_ms = max(0, chunk[0]["orig_rel_ms"] - 1200)
        else:
            start_ms = min(max(0, prev_end_ms - 250), max(0, chunk[0]["orig_rel_ms"] - 1000))

        if win_end < n:
            end_ms = min(duration_ms, rap_items[win_end]["orig_rel_ms"] + 3500)
        else:
            end_ms = min(duration_ms, chunk[-1]["orig_rel_ms"] + 6500)
        if end_ms <= start_ms + 1000:
            end_ms = min(duration_ms, start_ms + 15000)

        lines_payload = []
        for item in chunk:
            row = {
                "id": item["id"],
                "text": item["en"],
                "time": item["orig_rel_ms"],
                "locked": False,
            }
            pron = build_pronunciation_override(item["en"], vocab, oov_map)
            if pron:
                row["pronunciation"] = pron
            lines_payload.append(row)

        print(f"    SOFA 窗口 [{pos}..{keep_end - 1}] (+{win_end - keep_end} 前瞻) {start_ms/1000:.2f}s..{end_ms/1000:.2f}s ...")
        job_id = client.json(
            f"/tracks/{urllib.parse.quote(track['id'])}/lyrics-jobs",
            method="POST",
            payload={
                "kind": "align",
                "audioVersion": track["audioVersion"],
                "expectedLyricsVersion": track["lyricsVersion"],
                "language": "en",
                "start": int(start_ms),
                "end": int(end_ms),
                "lines": lines_payload,
            },
        )["job"]["id"]

        deadline = time.time() + 300
        res_map = None
        while time.time() < deadline:
            st = client.json(f"/lyrics-jobs/{urllib.parse.quote(job_id)}")["job"]
            if st["status"] == "done":
                res_map = {r["id"]: r for r in st.get("results", [])}
                break
            if st["status"] in ("error", "cancelled"):
                raise RuntimeError(f"SOFA 任务 {job_id} 失败({st['status']}): {st.get('error')}")
            time.sleep(0.8)
        if res_map is None:
            raise TimeoutError(f"SOFA 任务 {job_id} 超时")

        job_ids.append(job_id)
        for k in range(pos, keep_end):
            rid = rap_items[k]["id"]
            if rid in res_map:
                aligned_all[rid] = res_map[rid]

        last_kept = aligned_all.get(rap_items[keep_end - 1]["id"])
        if last_kept and last_kept.get("words"):
            prev_end_ms = int(round(last_kept["words"][-1]["end"]))
        elif last_kept:
            prev_end_ms = int(round(last_kept["time"])) + 1500
        else:
            prev_end_ms = rap_items[keep_end - 1]["orig_rel_ms"] + 1500
        pos = keep_end

    return aligned_all, job_ids


def main() -> int:
    parser = argparse.ArgumentParser(description="在 nas 上上传 FLAC/MV 至 Lilt，执行 SOFA 双语对齐并更新歌单。")
    parser.add_argument("stage_dir", help="包含 manifest.json、lyrics_draft.json、audio/、mv/ 的暂存目录")
    parser.add_argument("--lyrics-draft", default="lyrics_draft.json", help="暂存目录下的双语歌词 JSON 文件名")
    parser.add_argument("--oov-json", help="可选：自定义 OOV 音素覆盖 JSON（{word: arpabet}）")
    parser.add_argument("--playlist", default="Harry Mack", help="目标手动歌单名称（默认 Harry Mack）")
    parser.add_argument("--playlist-desc", default="Harry Mack Freestyle 单曲集：按期收录无广告完整互动版、响度优化 FLAC 与中英双语同步歌词。", help="新建歌单简介")
    parser.add_argument("--tags", nargs="*", default=["Freestyle", "Omegle Bars"], help="附加到曲目的标签")
    parser.add_argument("--artist", default="Harry Mack", help="MV 艺人名（默认 Harry Mack）")
    parser.add_argument("--base", default=DEFAULT_BASE, help="Lilt API 基地址")
    parser.add_argument("--origin", default=DEFAULT_ORIGIN, help="同源 Origin 请求头")
    parser.add_argument("--sofa-dict", default=DEFAULT_SOFA_DICT, help="SOFA 英文词典路径")
    parser.add_argument("--check-oov-only", action="store_true", help="仅检查缺失 OOV 词并退出，不上传")
    parser.add_argument("--skip-mv", action="store_true", help="跳过 MV 上传")
    args = parser.parse_args()

    stage_dir = os.path.abspath(args.stage_dir)
    with open(os.path.join(stage_dir, args.lyrics_draft), encoding="utf-8") as f:
        lyrics_list = json.load(f)

    oov_map = dict(DEFAULT_OOV_PRONUNCIATION)
    if args.oov_json:
        with open(args.oov_json, encoding="utf-8") as f:
            oov_map.update({k.lower(): v for k, v in json.load(f).items()})

    vocab = load_sofa_vocab(args.sofa_dict)
    missing = find_missing_oov_words(lyrics_list, vocab, oov_map)
    if missing:
        print(f"发现 {len(missing)} 个未在 SOFA 词典或 OOV 表中的说唱词:", missing, file=sys.stderr)
        return 2
    if args.check_oov_only:
        print("OOV 检查通过，所有说唱词均已覆盖。")
        return 0

    with open(os.path.join(stage_dir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    lyrics_by_track = {t["track"]: t for t in lyrics_list}

    client = LiltClient(args.base, args.origin)
    receipt: dict = {"tracks": [], "mvs": [], "playlist": None}
    uploaded_track_ids: list[str] = []

    for item in manifest:
        tnum = item["track"]
        lmeta = lyrics_by_track[tnum]
        flac_name = item.get("flac_filename") or cross_basename(item["flac_path"])
        flac_file = os.path.join(stage_dir, "audio", flac_name)
        print(f"\n=== [音频 {tnum}] 上传 {flac_name} ===")
        done, _, _ = client.upload_media(flac_file, kind="audio")
        track_id = done["track"]["id"]
        dup = bool(done.get("duplicate"))
        print(f"  已入库 trackId={track_id} (duplicate={dup})")
        uploaded_track_ids.append(track_id)

        track = client.json(f"/tracks/{urllib.parse.quote(track_id)}")["track"]
        dur_ms = int(round(track["duration"] * 1000))

        rap_items = [
            {
                "id": f"r_{idx}",
                "orig_rel_ms": max(0, int(round((float(row[0]) - float(lmeta["start"])) * 1000))),
                "en": row[2],
                "zh": row[3],
            }
            for idx, row in enumerate(lmeta["lines"])
            if row[1] == "rap"
        ]

        aligned_map, job_ids = run_windowed_sofa(client, track, rap_items, dur_ms, vocab, oov_map)
        drifts = [abs(aligned_map[r["id"]]["time"] - r["orig_rel_ms"]) / 1000.0 for r in rap_items if r["id"] in aligned_map]
        avg_drift = sum(drifts) / len(drifts) if drifts else 0.0
        max_drift = max(drifts) if drifts else 0.0
        print(f"    对齐完成 ({len(aligned_map)}/{len(rap_items)} 行, {len(job_ids)} 窗口): avg_drift={avg_drift:.2f}s, max_drift={max_drift:.2f}s")

        lrc_text = build_bilingual_lrc(lmeta, lmeta["lines"], aligned_map, dur_ms)
        lrc_out = os.path.join(stage_dir, "lyrics", f"{lmeta['slug']}.lrc")
        os.makedirs(os.path.dirname(lrc_out), exist_ok=True)
        with open(lrc_out, "w", encoding="utf-8") as f:
            f.write(lrc_text)

        patched = client.json(
            f"/tracks/{urllib.parse.quote(track_id)}",
            method="PATCH",
            payload={
                "tags": args.tags,
                "lyricsText": lrc_text,
                "expectedUpdatedAt": track["updatedAt"],
                "expectedLyricsVersion": track["lyricsVersion"],
                "expectedAudioVersion": track["audioVersion"],
            },
        )["track"]
        print(f"    写回成功: lyricsType={patched.get('lyricsType')}, tags={patched.get('tags')}")

        st_rng, _, hdr4 = client.req(f"/tracks/{urllib.parse.quote(track_id)}/stream?quality=original", extra_headers={"Range": "bytes=0-3"})
        if st_rng != 206 or hdr4 != b"fLaC":
            raise RuntimeError(f"音频流校验失败 {track_id}: status={st_rng}, hdr={hdr4!r}")
        st_cov, hdr_cov, _ = client.req(f"/tracks/{urllib.parse.quote(track_id)}/cover", method="HEAD")
        if st_cov != 200 or not hdr_cov.get("Content-Type", "").startswith("image/"):
            raise RuntimeError(f"封面校验失败 {track_id}: status={st_cov}")

        receipt["tracks"].append({
            "trackNumber": tnum,
            "id": track_id,
            "title": patched["title"],
            "album": patched["album"],
            "artist": patched["artist"],
            "composer": patched.get("composer", ""),
            "duration": patched["duration"],
            "format": patched["format"],
            "sampleRate": patched["sampleRate"],
            "bitDepth": patched["bitDepth"],
            "size": patched["size"],
            "lyricsType": patched["lyricsType"],
            "sofaAvgDriftSec": round(avg_drift, 2),
            "sofaMaxDriftSec": round(max_drift, 2),
            "lrcFile": os.path.basename(lrc_out),
            "duplicate": dup,
        })

    if not args.skip_mv:
        for item in manifest:
            if not item.get("mv_path") and not item.get("mv_filename"):
                continue
            mv_name = item.get("mv_filename") or cross_basename(item["mv_path"])
            mv_file = os.path.join(stage_dir, "mv", mv_name)
            print(f"\n=== [MV {item['track']}] 上传 {mv_name} ===")
            done, _, _ = client.upload_media(mv_file, kind="mv")
            mv = done["mv"]
            mv_id = mv["id"]
            dup = bool(done.get("duplicate"))
            mv = client.json(
                f"/mvs/{urllib.parse.quote(mv_id)}",
                method="PATCH",
                payload={
                    "title": item["mv_title"],
                    "artist": args.artist,
                    "expectedUpdatedAt": mv["updatedAt"],
                },
            )["mv"]
            st_mv, _, _ = client.req(f"/mvs/{urllib.parse.quote(mv_id)}/stream?quality=original", extra_headers={"Range": "bytes=0-15"})
            if st_mv != 206:
                raise RuntimeError(f"MV 流校验失败 {mv_id}: {st_mv}")
            st_poster, hdr_poster, _ = client.req(f"/mvs/{urllib.parse.quote(mv_id)}/cover", method="HEAD")
            if st_poster != 200 or not hdr_poster.get("Content-Type", "").startswith("image/"):
                raise RuntimeError(f"MV 海报校验失败 {mv_id}: {st_poster}")
            print(f"  MV 核验通过: {mv_id} ({mv['width']}x{mv['height']} {mv['videoCodec']}+{mv['audioCodec']}, dup={dup})")
            receipt["mvs"].append({
                "trackNumber": item["track"],
                "id": mv_id,
                "title": mv["title"],
                "artist": mv["artist"],
                "width": mv["width"],
                "height": mv["height"],
                "duration": mv["duration"],
                "size": mv["size"],
                "duplicate": dup,
            })

    if args.playlist:
        lib = client.json("/library")
        existing = next((p for p in lib.get("playlists", []) if p.get("name") == args.playlist and p.get("kind") == "manual"), None)
        if existing:
            pl = client.json(
                f"/playlists/{urllib.parse.quote(existing['id'])}",
                method="PUT",
                payload={"addTrackIds": uploaded_track_ids},
            )["playlist"]
            print(f"\n=== 已更新歌单「{pl['name']}」({pl['id']})，共 {len(pl['trackIds'])} 首 ===")
        else:
            pl = client.json(
                "/playlists",
                method="POST",
                payload={
                    "name": args.playlist,
                    "kind": "manual",
                    "description": args.playlist_desc,
                    "trackIds": uploaded_track_ids,
                },
            )["playlist"]
            print(f"\n=== 已创建歌单「{pl['name']}」({pl['id']})，共 {len(pl['trackIds'])} 首 ===")
        receipt["playlist"] = {"id": pl["id"], "name": pl["name"], "kind": pl["kind"], "trackIds": pl["trackIds"]}

    out_receipt = os.path.join(stage_dir, "lilt_receipt.json")
    with open(out_receipt, "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2, ensure_ascii=False)
    print("\n全部 Lilt 入库、SOFA 对齐与回读核验通过！回执:", out_receipt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
