"""Build a no-overwrite FLAC from integer recording audio and matching metadata."""

import argparse
import base64
import hashlib
from decimal import Decimal, ROUND_HALF_UP
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from mutagen.flac import FLAC, Picture
from mutagen.mp4 import MP4

from lyrics import select_bundle, select_display_bundle, timed_lines


def run(command):
    return subprocess.run(command, capture_output=True, text=True, check=True, timeout=600)


def probe(path):
    return json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)]).stdout)


def pcm_hash(path):
    return run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0",
                "-c:a", "pcm_s32le", "-f", "hash", "-hash", "sha256", "-"]).stdout.strip()


def serial(value):
    if isinstance(value, bytes):
        result = {"type": type(value).__name__, "base64": base64.b64encode(value).decode("ascii")}
        if hasattr(value, "dataformat"):
            result["dataformat"] = int(value.dataformat)
        return result
    if isinstance(value, tuple):
        return {"type": "tuple", "value": [serial(item) for item in value]}
    if isinstance(value, list):
        return [serial(item) for item in value]
    return value


def strings(value):
    values = value if isinstance(value, list) else [value]
    result = []
    for item in values:
        if item is None or item == "":
            continue
        if isinstance(item, bytes):
            try:
                result.append(item.decode("utf-8"))
            except UnicodeDecodeError:
                result.append("base64:" + base64.b64encode(item).decode("ascii"))
        elif isinstance(item, bool):
            result.append("1" if item else "0")
        elif isinstance(item, tuple):
            result.append("/".join(map(str, item)))
        else:
            result.append(str(item))
    return result


def shift_lrc(text, offset):
    def change(match):
        start, minute, second, end = match.groups()
        value = max(Decimal(0), Decimal(minute) * 60 + Decimal(second) + Decimal(str(offset)))
        cs = int((value * 100).to_integral_value(rounding=ROUND_HALF_UP))
        minute, rem = divmod(cs, 6000)
        second, fraction = divmod(rem, 100)
        return f"{start}{minute:02d}:{second:02d}.{fraction:02d}{end}"
    return re.sub(r"(\[|<)(\d+):(\d+(?:\.\d+)?)(\]|>)", change, text)


def tag_lyrics(audio, root, alignment, display="original", language="zh-Hans"):
    root = Path(root)
    bundle = select_display_bundle(root, display, language)
    if not bundle:
        raise ValueError("Original lyric bundle is unavailable")
    offset = alignment["offset_seconds"]
    if not math.isfinite(offset):
        raise ValueError("Invalid lyric offset")
    original = select_bundle(root)
    translation = select_bundle(root, language)
    if translation and translation["language"] != language:
        translation = None
    # All player-facing fields must describe the selected display, never stale prior lyrics.
    for key in ("LYRICS", "LYRICS_LANGUAGE", "SYNCEDLYRICS", "UNSYNCEDLYRICS", "ENHANCED_LYRICS",
                "ENHANCED_LYRICS_LANGUAGE", "LYRICS_ORIGINAL", "LYRICS_ORIGINAL_TEXT",
                "LYRICS_TRANSLATION", "LYRICS_TRANSLATION_TEXT", "LYRICS_TRANSLATION_LANGUAGE"):
        if key in audio:
            del audio[key]
    text = shift_lrc(bundle["lrc"], offset) if bundle["timed_lines"] else bundle["text"]
    audio["LYRICS"] = text
    if bundle["timed_lines"]:
        audio["SYNCEDLYRICS"] = text
    audio["UNSYNCEDLYRICS"] = bundle["text"]
    if bundle["language"]:
        audio["LYRICS_LANGUAGE"] = bundle["language"]
    audio["LYRICS_DISPLAY"] = display
    if original:
        audio["LYRICS_ORIGINAL"] = shift_lrc(original["lrc"], offset) if original["timed_lines"] else original["text"]
        audio["LYRICS_ORIGINAL_TEXT"] = original["text"]
    if translation:
        audio["LYRICS_TRANSLATION"] = shift_lrc(translation["lrc"], offset) if translation["timed_lines"] else translation["text"]
        audio["LYRICS_TRANSLATION_TEXT"] = translation["text"]
        audio["LYRICS_TRANSLATION_LANGUAGE"] = language
    if display != "bilingual":
        enhanced_name = "lyrics-enhanced" if display == "original" else "lyrics-" + language + "-enhanced"
        enhanced = root / (enhanced_name + ".lrc")
        if enhanced.exists() and timed_lines(enhanced.read_text(encoding="utf-8")):
            audio["ENHANCED_LYRICS"] = shift_lrc(enhanced.read_text(encoding="utf-8"), offset)
            if bundle["language"]:
                audio["ENHANCED_LYRICS_LANGUAGE"] = bundle["language"]
    if bundle["summary"].get("songwriters"):
        audio["SONGWRITER"] = bundle["summary"]["songwriters"]
    audio["LYRICS_TIME_OFFSET_MS"] = str(round(offset * 1000))
    audio["LYRICS_ALIGNMENT_JSON"] = json.dumps(alignment, sort_keys=True)
    audio["LYRICS_SOURCE"] = "Apple Music official TTML"
    audio["LYRICS_TIMING"] = "line_synced" if bundle["timed_lines"] else "plain"
    audio["LYRICS_ALIGNMENT_STATUS"] = ("source_timestamps_unmeasured" if alignment.get("method") == "unaligned"
                                       else "manual_offset" if alignment.get("method") == "manual" else "measured")
    for path in root.iterdir():
        if path.name.startswith("lyrics") and path.suffix in (".ttml", ".txt", ".lrc"):
            audio["SOURCE_" + path.name.upper().replace("-", "_").replace(".", "_")] = path.read_text(encoding="utf-8")
    return {"lyrics_lines": len(bundle["text"].splitlines()), "lyrics_timed_lines": bundle["timed_lines"],
            "lyrics_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "lyrics_display": display}


def tag(candidate, args, alignment):
    audio = FLAC(candidate)
    audio.tags.clear()
    audio.clear_pictures()

    def put(key, value):
        values = strings(value)
        if values:
            audio[key] = values

    if args.donor:
        donor = MP4(args.donor)
        if donor.tags.get("cnID") != [int(args.song_id)]:
            raise ValueError("Donor does not match the expected catalog song ID")
        mapping = {
            "©nam": "TITLE", "©ART": "ARTIST", "©alb": "ALBUM", "aART": "ALBUMARTIST",
            "©gen": "GENRE", "©wrt": "COMPOSER", "cprt": "COPYRIGHT", "©cmt": "COMMENT",
            "sonm": "TITLESORT", "soar": "ARTISTSORT", "soal": "ALBUMSORT",
            "soaa": "ALBUMARTISTSORT", "soco": "COMPOSERSORT", "cpil": "COMPILATION",
            "pgap": "GAPLESS_ALBUM", "xid ": "XID", "desc": "DESCRIPTION",
            "ldes": "LONGDESCRIPTION", "rtng": "CONTENT_RATING",
            "cnID": "APPLE_MUSIC_SONG_ID", "atID": "APPLE_MUSIC_ARTIST_ID",
            "plID": "APPLE_MUSIC_ALBUM_ID", "geID": "APPLE_MUSIC_GENRE_ID",
            "sfID": "APPLE_MUSIC_STOREFRONT_ID", "stik": "APPLE_MUSIC_MEDIA_TYPE",
        }
        raw = {}
        for key, value in donor.tags.items():
            if key == "covr":
                continue
            raw[key] = serial(value)
            put("APPLE_MP4_" + key.encode("utf-8").hex().upper(), value)
            if key in mapping:
                put(mapping[key], value)
        put("APPLE_MP4_METADATA_JSON", json.dumps(raw, ensure_ascii=False, sort_keys=True))
        for atom, key, totals in (("trkn", "TRACKNUMBER", ("TRACKTOTAL", "TOTALTRACKS")),
                                  ("disk", "DISCNUMBER", ("DISCTOTAL", "TOTALDISCS"))):
            if atom in donor.tags:
                number, total = donor.tags[atom][0]
                put(key, number)
                for total_key in totals:
                    put(total_key, total)
        if donor.tags.get("©day"):
            put("DATE", donor.tags["©day"][0][:10])
            put("RELEASE_DATE", donor.tags["©day"])

    if args.catalog:
        catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
        if catalog["song"]["id"] != args.song_id:
            raise ValueError("Catalog does not match the expected song ID")
        song = catalog["song"].get("attributes", {})
        album_resource = catalog.get("album", {})
        album = album_resource.get("attributes", {})
        track_total = album.get("trackCount")
        disc_total = album.get("discCount")
        tracks = album_resource.get("relationships", {}).get("tracks", {})
        if disc_total is None and track_total and len(tracks.get("data", [])) == track_total and not tracks.get("next"):
            numbers = [track.get("attributes", {}).get("discNumber") for track in tracks["data"]]
            if all(isinstance(number, int) and number > 0 for number in numbers):
                disc_total = max(numbers)
        put("APPLE_MUSIC_CATALOG_METADATA_JSON", json.dumps(catalog, ensure_ascii=False, sort_keys=True))
        common = {"TITLE": song.get("name"), "ARTIST": song.get("artistName"),
                  "ALBUM": song.get("albumName"), "ALBUMARTIST": album.get("artistName"),
                  "GENRE": song.get("genreNames"), "DATE": song.get("releaseDate"),
                  "COMPOSER": song.get("composerName"), "COPYRIGHT": album.get("copyright"),
                  "TRACKNUMBER": song.get("trackNumber"), "DISCNUMBER": song.get("discNumber"),
                  "TRACKTOTAL": track_total, "TOTALTRACKS": track_total,
                  "DISCTOTAL": disc_total, "TOTALDISCS": disc_total,
                  "COMPILATION": album.get("isCompilation"),
                  "ALBUM_RELEASE_DATE": album.get("releaseDate")}
        for key, value in common.items():
            if key not in audio:
                put(key, value)
        for key, value in {"ISRC": song.get("isrc"), "LABEL": album.get("recordLabel"),
                           "RECORD_LABEL": album.get("recordLabel"), "APPLE_MUSIC_URL": song.get("url"),
                           "APPLE_MUSIC_ALBUM_ID": catalog.get("album", {}).get("id"),
                           "APPLE_MUSIC_ALBUM_URL": album.get("url"),
                           "APPLE_MUSIC_SOURCE_DURATION_MS": song.get("durationInMillis")}.items():
            put(key, value)
    put("APPLE_MUSIC_SONG_ID", args.song_id)
    if "ISRC" not in audio:
        match = re.search(r"[A-Z]{2}[A-Z0-9]{3}[0-9]{7}", audio.get("XID", [""])[0])
        if match:
            put("ISRC", match.group())

    lyric_result = {"lyrics_lines": 0, "lyrics_timed_lines": 0}
    if args.lyrics_dir:
        if select_bundle(args.lyrics_dir) or args.lyrics_display != "original":
            lyric_result = tag_lyrics(audio, args.lyrics_dir, alignment, args.lyrics_display,
                                      args.lyrics_language or "zh-Hans")

    if args.cover:
        stream = probe(args.cover)["streams"][0]
        if stream["codec_name"] not in ("mjpeg", "png"):
            raise ValueError("Use JPEG or PNG artwork")
        cover_path = args.cover
        edge = max(stream["width"], stream["height"])
        if args.cover_size != "max" and edge > int(args.cover_size):
            scale = int(args.cover_size) / edge
            width, height = max(1, round(stream["width"] * scale)), max(1, round(stream["height"] * scale))
            cover_path = candidate.parent / ("cover.jpg" if stream["codec_name"] == "mjpeg" else "cover.png")
            run(["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(args.cover),
                 "-vf", f"scale={width}:{height}", "-frames:v", "1", "-q:v", "2", str(cover_path)])
            stream = probe(cover_path)["streams"][0]
        cover = cover_path.read_bytes()
        picture = Picture()
        picture.type, picture.desc = 3, "Front cover"
        picture.mime = "image/jpeg" if stream["codec_name"] == "mjpeg" else "image/png"
        picture.width, picture.height, picture.depth = stream["width"], stream["height"], 24
        picture.data = cover
        audio.add_picture(picture)
    put("AUDIO_SOURCE", args.audio_source)
    put("METADATA_SOURCE", "Gamdl / Apple Music catalog")
    put("CONVERSION_NOTE", "FLAC preserves the decoded PCM of the supplied recording; no source-extraction claim.")
    if not audio.get("TITLE") or not audio.get("ARTIST"):
        raise ValueError("Required title/artist metadata missing")
    audio.save()
    check = FLAC(candidate)
    if any(check.get(key) != audio.get(key) for key in audio.tags.keys()):
        raise ValueError("Tag round-trip mismatch")
    if [p.data for p in check.pictures] != [p.data for p in audio.pictures]:
        raise ValueError("Cover round-trip mismatch")
    return {"tags": len(check.tags), **lyric_result, "title": check.get("TITLE", [""])[0],
            "album": check.get("ALBUM", [""])[0],
            "cover": [{"width": p.width, "height": p.height} for p in check.pictures],
            "duration": check.info.length, "artist": check.get("ARTIST"),
            "album_artist": check.get("ALBUMARTIST"), "bits": check.info.bits_per_sample,
            "sample_rate": check.info.sample_rate, "channels": check.info.channels}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--donor", type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--song-id", required=True)
    parser.add_argument("--lyrics-dir", type=Path)
    parser.add_argument("--lyrics-language", help="Explicit translation language; default: original lyrics")
    parser.add_argument("--lyrics-display", choices=("original", "bilingual", "translation"),
                        help="Default: original; --lyrics-language alone selects translation")
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--cover-size", default="1600", help="Maximum artwork long edge in pixels, or max; never upscale")
    parser.add_argument("--audio-source", default="User-supplied recording")
    parser.add_argument("--output", type=Path, required=True)
    offsets = parser.add_mutually_exclusive_group()
    offsets.add_argument("--alignment", type=Path)
    offsets.add_argument("--offset", type=float)
    args = parser.parse_args()
    args.lyrics_display = args.lyrics_display or ("translation" if args.lyrics_language else "original")
    if args.cover_size != "max" and (not args.cover_size.isdecimal() or not 1 <= int(args.cover_size) <= 20000):
        parser.error("Cover size must be 1..20000 or max")
    if args.output.exists() or args.output.is_symlink() or args.output.suffix.lower() != ".flac":
        parser.error("Use a new FLAC output path")
    if not args.song_id.isdecimal() or not (args.donor or args.catalog):
        parser.error("A catalog song ID and matching donor or catalog JSON are required")
    alignment = {"offset_seconds": args.offset or 0, "method": "manual" if args.offset is not None else "unaligned"}
    if args.alignment:
        alignment = json.loads(args.alignment.read_text(encoding="utf-8"))
        if alignment.get("reliable") is not True:
            parser.error("Unreliable alignment must not be applied automatically")
    if not math.isfinite(alignment["offset_seconds"]):
        parser.error("Invalid lyric offset")
    stream = next(s for s in probe(args.source)["streams"] if s["codec_type"] == "audio")
    bits = int(stream.get("bits_per_raw_sample") or stream.get("bits_per_sample") or 0)
    if stream.get("sample_fmt") not in ("s16", "s16p", "s32", "s32p") or bits not in (16, 24):
        parser.error("Use 16/24-bit integer recording audio; floating PCM needs separately approved quantization")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".flac-package-", dir=args.output.parent) as stage:
        candidate = Path(stage) / "audio.flac"
        run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(args.source),
             "-map", "0:a:0", "-map_metadata", "-1", "-c:a", "flac", "-compression_level", "8",
             "-sample_fmt", "s16" if bits == 16 else "s32", "-bits_per_raw_sample", str(bits), str(candidate)])
        result = tag(candidate, args, alignment)
        if (result["sample_rate"], result["channels"], result["bits"]) != (int(stream["sample_rate"]), stream["channels"], bits):
            raise ValueError("Audio format changed")
        before, after = pcm_hash(args.source), pcm_hash(candidate)
        if before != after:
            raise ValueError("Decoded PCM mismatch; final file was not published")
        # A same-filesystem hard link publishes atomically without replacing any file.
        os.link(candidate, args.output)
    result.update({"output": str(args.output), "pcm_sha256": after.split("=", 1)[1],
                   "offset_seconds": alignment["offset_seconds"]})
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
