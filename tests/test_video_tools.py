"""Tests with real FFmpeg on a 4-second video made on the fly; Whisper is faked.

Needs ffmpeg and ffprobe on PATH (or FFMPEG_PATH / FFPROBE_PATH).
Run: python -m unittest discover -s tests -v
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from video_tools_mcp import server as s  # noqa: E402


def run(coro):
    return json.loads(asyncio.run(coro))


class HelpersTest(unittest.TestCase):
    def test_timestamps(self):
        self.assertEqual(s._ts2s("01:02:03"), 3723)
        self.assertEqual(s._ts2s("02:03"), 123)
        self.assertEqual(s._ts2s("7.5"), 7.5)
        self.assertEqual(s._s2ts(3723), "01:02:03")

    def test_safe_name_keeps_words(self):
        self.assertEqual(s._safe_name("intro clip-1"), "intro_clip-1")

    def test_slug(self):
        self.assertEqual(s._slug("Educação Pública, já!"), "educacao_publica_ja")


@unittest.skipUnless(shutil.which(s.FFMPEG) and shutil.which(s.FFPROBE), "ffmpeg/ffprobe not found")
class FfmpegTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="vt_"))
        self.video = self.dir / "talk.mp4"
        subprocess.run(
            [s.FFMPEG, "-y", "-v", "error",
             "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=4",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(self.video)],
            check=True, capture_output=True)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_info(self):
        out = run(s.vt_info(s.InfoIn(video_path=str(self.video))))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["resolution"], "320x240")
        self.assertEqual(out["fps"], 25.0)

    def test_cut_keeps_the_name(self):
        out = run(s.vt_cut_reel(s.CutIn(video_path=str(self.video), start_time="00:00:01",
                                         end_time="00:00:03", output_name="intro clip")))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(Path(out["output"]).name, "intro_clip.mp4")
        info = run(s.vt_info(s.InfoIn(video_path=out["output"])))
        self.assertAlmostEqual(s._ts2s(info["duration"]), 2, delta=1)
        listed = run(s.vt_list(s.ListIn(folder=str(self.dir))))
        self.assertEqual(listed["videos"][0]["cuts"], 1)

    def test_cut_rejects_reversed_times(self):
        out = run(s.vt_cut_reel(s.CutIn(video_path=str(self.video), start_time="00:00:03",
                                         end_time="00:00:01", output_name="x")))
        self.assertEqual(out["status"], "error")

    def test_transcribe_writes_lines(self):
        segments = [{"start": 0, "end": 1.5, "text": " Hello "}, {"start": 1.5, "end": 3, "text": "world"}]
        fake = types.ModuleType("whisper")
        fake.load_model = lambda size: types.SimpleNamespace(transcribe=lambda *a, **k: {"segments": segments})
        with mock.patch.dict(sys.modules, {"whisper": fake}):
            out = run(s.vt_transcribe(s.TranscribeIn(video_path=str(self.video))))
        self.assertEqual(out["status"], "ok")
        lines = Path(out["transcript_path"]).read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "# Transcript: talk.mp4")
        self.assertIn("[00:00:00 > 00:00:01] Hello", lines)
        self.assertIn("[00:00:01 > 00:00:03] world", lines)
        srt = Path(out["srt_path"]).read_text(encoding="utf-8")
        self.assertTrue(srt.startswith("1\n00:00:00,000 --> 00:00:01,500\nHello\n"))
        self.assertIn("2\n00:00:01,500 --> 00:00:03,000\nworld", srt)

    def test_cut_silence(self):
        # 1 s of tone, 1.5 s of silence, 1 s of tone, 0.5 s of silence
        talk = self.dir / "talk_gaps.mp4"
        subprocess.run(
            [s.FFMPEG, "-y", "-v", "error",
             "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=4",
             "-f", "lavfi", "-i", "aevalsrc=0.5*sin(2*PI*440*t)*(between(t\\,0\\,1)+between(t\\,2.5\\,3.5)):s=48000:d=4",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(talk)],
            check=True, capture_output=True)
        out = run(s.vt_cut_silence(s.SilenceIn(video_path=str(talk))))
        self.assertEqual(out["status"], "ok", out)
        self.assertGreater(out["removed_s"], 1.0)
        info = run(s.vt_info(s.InfoIn(video_path=out["output"])))
        self.assertLess(s._ts2s(info["duration"]), 3)
        plan = json.loads(Path(out["map"]).read_text(encoding="utf-8"))
        from video_tools_mcp import silence
        self.assertLess(silence.to_cut_time(plan, 3.0), 3.0 - 1.0)

    def test_rename_moves_video_and_transcript(self):
        self.video.with_suffix(".md").write_text("# Transcript: talk.mp4\n", encoding="utf-8")
        with mock.patch.object(s, "VIDEOS_DIR", self.dir / "library"):
            out = run(s.vt_rename(s.RenameIn(video_path=str(self.video), tipo="interview",
                                             tema="Saúde mental", data="20261202")))
        self.assertEqual(out["new"], f"{s.PREFIX}_INTERVIEW_20261202_saude_mental.mp4")
        md = Path(out["md"]).read_text(encoding="utf-8")
        self.assertIn(out["new"], md)


class ToolsTest(unittest.TestCase):
    def test_six_tools(self):
        names = sorted(t.name for t in asyncio.run(s.mcp.list_tools()))
        self.assertEqual(names, ["vt_cut_reel", "vt_cut_silence", "vt_info", "vt_list", "vt_rename", "vt_transcribe"])


if __name__ == "__main__":
    unittest.main()