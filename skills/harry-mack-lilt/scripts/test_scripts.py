#!/usr/bin/env python3
"""定向单测：验证 harry-mack-lilt 辅助脚本的纯逻辑（无需网络或 FFmpeg）。"""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import ingest_lilt_sofa as ingest  # noqa: E402
import inspect_boundaries as bounds  # noqa: E402
import render_episode as render  # noqa: E402


class IngestHelpersTest(unittest.TestCase):
    def test_cross_basename(self):
        self.assertEqual(ingest.cross_basename(r"C:\Users\Admin\01 - Test.flac"), "01 - Test.flac")
        self.assertEqual(ingest.cross_basename("/tmp/stage/01 - Test.flac"), "01 - Test.flac")

    def test_fmt_lrc_ts(self):
        self.assertEqual(ingest.fmt_lrc_ts(0), "00:00.000")
        self.assertEqual(ingest.fmt_lrc_ts(65432), "01:05.432")
        self.assertEqual(ingest.fmt_lrc_ts(-50), "00:00.000")

    def test_pronunciation_override_single_phone_and_oov(self):
        vocab = {"all", "of", "my", "lyrics", "complex"}
        oov = {"ayy": "/ey"}
        pron = ingest.build_pronunciation_override("All of my lyrics complex, ayy", vocab, oov)
        self.assertEqual(pron, "all of my lyrics complex /ey")
        # 全部命中词典时返回空串，避免不必要覆盖
        self.assertEqual(ingest.build_pronunciation_override("All of my lyrics", vocab, oov), "")
        with self.assertRaises(ValueError):
            ingest.build_pronunciation_override("All of my unkword", vocab, oov)

    def test_build_bilingual_lrc_enhanced_and_linked_translation(self):
        meta = {
            "title": "Demo",
            "artist": "Harry Mack",
            "album": "Omegle Bars 99",
            "beat_title": "Test Beat",
            "composer": "ProdX",
            "words": "Alpha, Beta, Gamma",
            "start": 10.0,
        }
        lines = [
            (12.0, "banter", "[Harry] Ready?", "[Harry] 准备好了吗？"),
            (20.0, "rap", "Live on mic", "拿起麦克风"),
        ]
        aligned = {
            "r_1": {
                "time": 10200,
                "words": [
                    {"text": "Live ", "start": 10200, "end": 10450},
                    {"text": "on ", "start": 10450, "end": 10600},
                    {"text": "mic", "start": 10600, "end": 10900},
                ],
            }
        }
        lrc = ingest.build_bilingual_lrc(meta, lines, aligned, 60000)
        self.assertIn("[00:02.000][Harry] Ready?\n[00:02.000][Harry] 准备好了吗？", lrc)
        self.assertIn(
            "[00:10.200]<00:10.200>Live <00:10.450>on <00:10.600>mic\n[00:10.200]拿起麦克风",
            lrc,
        )


class SpecAndBoundsTest(unittest.TestCase):
    def test_parse_window(self):
        self.assertEqual(bounds.parse_window("intro:10:22.5"), ("intro", 10.0, 22.5))
        with self.assertRaises(ValueError):
            bounds.parse_window("bad:20:10")

    def test_validate_spec(self):
        valid = {
            "source_video": "a.mkv",
            "cover_image": "c.webp",
            "episode": "Omegle Bars 83",
            "artist": "Harry Mack",
            "year": "2023",
            "source_url": "https://example.com",
            "segments": [
                {"track": 1, "slug": "01", "title": "T", "mv_title": "M", "words": "W", "start": 1.0, "end": 2.0}
            ],
        }
        render.validate_spec(valid)
        bad = dict(valid, segments=[{"track": 1, "slug": "01", "title": "T", "mv_title": "M", "words": "W", "start": 5.0, "end": 2.0}])
        with self.assertRaises(ValueError):
            render.validate_spec(bad)


if __name__ == "__main__":
    unittest.main()
