"""Focused synthetic checks; run packaging and metadata cases in their existing environments."""

import asyncio
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from lyrics import select_bundle, select_display_bundle, write_bundle

PLAIN = '<tt xmlns="http://www.w3.org/ns/ttml" xml:lang="en"><body><p>First</p><p>Last</p></body></tt>'
TIMED = PLAIN.replace('<p>', '<p begin="0s">', 1).replace('<p>Last', '<p begin="1s">Last')
BILINGUAL = ('<tt xmlns="http://www.w3.org/ns/ttml" '
             'xmlns:a="http://music.apple.com/lyric-ttml-internal" xml:lang="en">'
             '<head><a:translation xml:lang="zh-Hans">'
             '<a:text for="L2">Last translation</a:text><a:text for="L1">First translation</a:text>'
             '</a:translation></head><body><p begin="0s" a:key="L1">First</p>'
             '<p begin="1s" a:key="L2">Last</p></body></tt>')


class LyricsTests(unittest.TestCase):
    def test_bilingual_pairs_by_key_and_rejects_incomplete_translation(self):
        with tempfile.TemporaryDirectory() as directory:
            write_bundle(BILINGUAL, directory)
            selected = select_display_bundle(directory, "bilingual")
            self.assertEqual(selected["lrc"], "[00:00.00]First / First translation\n[00:01.00]Last / Last translation")
        with tempfile.TemporaryDirectory() as directory:
            write_bundle(BILINGUAL.replace('<a:text for="L2">Last translation</a:text>', ''), directory)
            with self.assertRaisesRegex(ValueError, "complete official"):
                select_display_bundle(directory, "bilingual")

    def test_translation_requires_explicit_selection(self):
        xml = ('<tt xmlns="http://www.w3.org/ns/ttml" '
               'xmlns:a="http://music.apple.com/lyric-ttml-internal" xml:lang="en">'
               '<head><a:translation xml:lang="zh-Hans">'
               '<a:text for="L1">Chinese translation</a:text>'
               '</a:translation></head><body>'
               '<p begin="1s" a:key="L1">Original words</p></body></tt>')
        with tempfile.TemporaryDirectory() as directory:
            write_bundle(xml, directory, enhanced=True)
            selected = select_bundle(directory)
            self.assertEqual((selected["text"], selected["language"]), ("Original words", "en"))
            selected = select_bundle(directory, "zh-Hans")
            self.assertEqual((selected["text"], selected["language"]), ("Chinese translation", "zh-Hans"))

    def test_enhanced_timing_beats_plain_standard_bundle(self):
        with tempfile.TemporaryDirectory() as directory:
            write_bundle(PLAIN, directory)
            write_bundle(TIMED, directory, enhanced=True)
            selected = select_bundle(directory)
            self.assertEqual(selected["name"], "lyrics-enhanced")
            self.assertEqual(selected["timed_lines"], 2)


class PackagingTests(unittest.TestCase):
    def test_bilingual_enrichment_updates_display_and_preserves_original_frames(self):
        from enrich_flac import enrich, frame_hash
        from mutagen.flac import FLAC

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "original.flac"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.2",
                            "-c:a", "flac", str(source)], check=True)
            audio = FLAC(source)
            audio["APPLE_MUSIC_SONG_ID"] = "1"
            audio["TITLE"], audio["ARTIST"], audio["COMMENT"] = "Fixture", "Lead", "Preserve me"
            audio["LYRICS"] = "Old translation"
            audio["SYNCEDLYRICS"] = "Old translation"
            audio["LYRICS_ALIGNMENT_JSON"] = json.dumps({"offset_seconds": 0.5, "method": "manual"})
            audio.save()
            materials = root / "materials"
            write_bundle(BILINGUAL, materials)
            (materials / "catalog.json").write_text(json.dumps({"song": {"id": "1"}}))
            output = root / "bilingual.flac"
            receipt = enrich(source, output, materials, "1", "bilingual")
            result = FLAC(output)
            self.assertEqual(result["LYRICS"], ["[00:00.50]First / First translation\n[00:01.50]Last / Last translation"])
            self.assertEqual(result["SYNCEDLYRICS"], result["LYRICS"])
            self.assertEqual(result["COMMENT"], ["Preserve me"])
            self.assertEqual(FLAC(source)["LYRICS"], ["Old translation"])
            self.assertEqual(receipt["frame_sha256"], frame_hash(source))
            self.assertEqual(frame_hash(output), frame_hash(source))
            self.assertIn("LYRICS_ORIGINAL", result)
            self.assertIn("LYRICS_TRANSLATION", result)
            catalog = root / "package-catalog.json"
            catalog.write_text(json.dumps({"song": {"id": "1", "attributes": {
                "name": "Fixture", "artistName": "Lead"}}, "album": {}}))
            packaged = root / "default-package.flac"
            subprocess.run([sys.executable, str(Path(__file__).with_name("package_flac.py")),
                "--source", str(source), "--catalog", str(catalog), "--song-id", "1",
                "--lyrics-dir", str(materials), "--output", str(packaged)],
                check=True, capture_output=True, text=True)
            self.assertEqual(FLAC(packaged)["LYRICS"], ["[00:00.00]First\n[00:01.00]Last"])
            self.assertIn("LYRICS_TRANSLATION", FLAC(packaged))

    def test_timed_fallback_and_plain_only_tags_preserve_recording_format(self):
        from mutagen.flac import FLAC

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.2",
                            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s24le", str(source)], check=True)
            catalog = root / "catalog.json"
            catalog.write_text(json.dumps({"song": {"id": "1", "attributes": {
                "name": "Fixture", "artistName": "Lead", "albumName": "Demo"}}, "album": {}}))
            for timed in (False, True):
                materials = root / str(timed)
                write_bundle(PLAIN, materials)
                if timed:
                    write_bundle(TIMED, materials, enhanced=True)
                output = root / f"{timed}.flac"
                result = subprocess.run([sys.executable, str(Path(__file__).with_name("package_flac.py")),
                    "--source", str(source), "--catalog", str(catalog), "--song-id", "1",
                    "--lyrics-dir", str(materials), "--output", str(output)], check=True, capture_output=True, text=True)
                receipt = json.loads(result.stdout)
                audio = FLAC(output)
                self.assertEqual((audio.info.sample_rate, audio.info.bits_per_sample, audio.info.channels), (48000, 24, 2))
                self.assertEqual(receipt["lyrics_timed_lines"], 2 if timed else 0)
                self.assertEqual(audio.get("SYNCEDLYRICS") is not None, timed)
                self.assertEqual(audio["LYRICS_ALIGNMENT_STATUS"], ["source_timestamps_unmeasured"])
                self.assertEqual(receipt["title"], "Fixture")


class MaterialFetchTests(unittest.TestCase):
    def run_batch(self, denied=False):
        import fetch_metadata

        requests = []
        class FakeAPI:
            async def __aenter__(self):
                requests.append("session-open")
                return self

            async def __aexit__(self, *_):
                requests.append("session-close")

            async def get_song(self, song_id, **_):
                requests.append("song-" + song_id)
                return {"data": [{"id": song_id, "attributes": {"name": "Fixture"},
                                  "relationships": {"albums": {"data": [{"id": "album"}]}}}]}

            async def get_album(self, *_args, **_kwargs):
                requests.append("album")
                return {"data": [{"id": "album", "attributes": {"name": "Demo"}}]}

        class Denied(Exception):
            status_code = 403

        class FakeSong:
            async def get_lyrics(self, syllable, **_):
                requests.append("enhanced" if syllable else "standard")
                if denied:
                    raise Denied()
                return SimpleNamespace(source_ttml=TIMED if syllable else PLAIN)

        async def create(*_args, **_kwargs):
            return FakeAPI()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "batch"
            args = SimpleNamespace(song_ids=["1", "2"], song_id=None, album_id=None, cookies=Path("unused"),
                                   storefront="cn", language="zh-CN", metadata_only=False, output_dir=output)
            with patch.object(fetch_metadata.AppleMusicApi, "from_cookies", create), \
                    patch.object(fetch_metadata.Song, "from_metadata", return_value=FakeSong()), redirect_stdout(io.StringIO()):
                if denied:
                    with self.assertRaises(PermissionError):
                        asyncio.run(fetch_metadata.fetch(args))
                    self.assertTrue((output / "1/catalog.json").exists())
                    self.assertFalse((output / "2").exists())
                else:
                    asyncio.run(fetch_metadata.fetch(args))
                    for song_id in ("1", "2"):
                        exported = json.loads((output / song_id / "lyrics.json").read_text())
                        self.assertEqual(exported["timing"], "line_synced")
                        self.assertIn("[00:01.00]Last", exported["lrc"])
        return requests

    def test_batch_reuses_session_and_album_and_exports_timed_variant(self):
        requests = self.run_batch()
        self.assertEqual(requests.count("session-open"), 1)
        self.assertEqual(requests.count("album"), 1)

    def test_authorization_failure_retains_receipt_and_stops_remaining_requests(self):
        requests = self.run_batch(denied=True)
        self.assertNotIn("song-2", requests)
        self.assertNotIn("enhanced", requests)
        self.assertEqual(requests[-1], "session-close")


if __name__ == "__main__":
    unittest.main()
