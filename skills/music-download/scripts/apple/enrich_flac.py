"""Add Apple original/bilingual lyrics to a new FLAC without changing audio frames."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from mutagen.flac import FLAC
from package_flac import pcm_hash, tag_lyrics


def frame_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        if handle.read(4) != b"fLaC":
            raise ValueError("Expected native FLAC")
        while True:
            header = handle.read(4)
            if len(header) != 4:
                raise ValueError("Truncated FLAC metadata")
            handle.seek(int.from_bytes(header[1:], "big"), 1)
            if header[0] & 128:
                break
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def enrich(source, output, lyrics_dir, song_id, display="original", language="zh-Hans"):
    source, output, lyrics_dir = Path(source), Path(output), Path(lyrics_dir)
    if output.suffix.lower() != ".flac" or output.exists() or output.is_symlink():
        raise ValueError("Use a new FLAC output path")
    before = FLAC(source)
    if before.get("APPLE_MUSIC_SONG_ID") != [song_id]:
        raise ValueError("Source FLAC does not match the expected Apple song ID")
    catalog = json.loads((lyrics_dir / "catalog.json").read_text(encoding="utf-8"))
    if catalog["song"]["id"] != song_id:
        raise ValueError("Lyric catalog does not match the source FLAC")
    if before.get("LYRICS_ALIGNMENT_JSON"):
        alignment = json.loads(before["LYRICS_ALIGNMENT_JSON"][0])
    else:
        alignment = {"offset_seconds": 0, "method": "unaligned"}
    frames, pcm = frame_hash(source), pcm_hash(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".flac-enrich-", dir=output.parent) as stage:
        candidate = Path(stage) / "audio.flac"
        shutil.copy2(source, candidate)
        audio = FLAC(candidate)
        result = tag_lyrics(audio, lyrics_dir, alignment, display, language)
        audio.save()
        check = FLAC(candidate)
        if dict(check.tags) != dict(audio.tags) or [p.data for p in check.pictures] != [p.data for p in before.pictures]:
            raise ValueError("Metadata or artwork readback mismatch")
        for key, value in before.tags.items():
            if key.upper().startswith(("LYRICS", "SOURCE_LYRICS")) or key.upper() in (
                    "SYNCEDLYRICS", "UNSYNCEDLYRICS", "ENHANCED_LYRICS", "ENHANCED_LYRICS_LANGUAGE", "SONGWRITER"):
                continue
            if check.get(key) != value:
                raise ValueError("Unrelated metadata changed: " + key)
        if frame_hash(candidate) != frames or pcm_hash(candidate) != pcm:
            raise ValueError("Audio changed; output was not published")
        os.link(candidate, output)
    result.update({"output": str(output.resolve()), "originalRetained": str(source.resolve()),
                   "pcm_sha256": pcm.split("=", 1)[1], "frame_sha256": frames,
                   "song_id": song_id, "title": check["TITLE"][0], "artist": check.get("ARTIST"),
                   "album": check.get("ALBUM", [""])[0], "duration": check.info.length,
                   "sample_rate": check.info.sample_rate, "bits": check.info.bits_per_sample,
                   "channels": check.info.channels, "offset_seconds": alignment["offset_seconds"],
                   "cover": [{"width": p.width, "height": p.height} for p in check.pictures]})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--song-id", required=True)
    parser.add_argument("--lyrics-dir", type=Path, required=True)
    parser.add_argument("--lyrics-display", choices=("original", "bilingual", "translation"), default="original")
    parser.add_argument("--lyrics-language", default="zh-Hans", help="Translation language for explicit bilingual/translation mode")
    args = parser.parse_args()
    print(json.dumps(enrich(args.source, args.output, args.lyrics_dir, args.song_id,
                           args.lyrics_display, args.lyrics_language), ensure_ascii=False))


if __name__ == "__main__":
    main()
