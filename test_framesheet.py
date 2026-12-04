import os
from decimal import Decimal
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from framesheet import label, timestamps


ROOT = Path(__file__).resolve().parent


class TimingTests(unittest.TestCase):
    def test_midpoints(self):
        self.assertEqual(timestamps(Decimal(12), 3), [Decimal(2), Decimal(6), Decimal(10)])

    def test_label(self):
        self.assertEqual(label(Decimal("3661.2399")), "01:01:01.239")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
class CLITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.source = cls.folder / "тест [1] %02d.mp4"
        cls.audio = cls.folder / "only audio.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "color=black:s=128x72:r=12:d=4", "-c:v", "mpeg4", str(cls.source)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        "sine=d=1", str(cls.audio)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def cli(self, video, output, *opts):
        return subprocess.run([sys.executable, str(ROOT / "framesheet.py"), str(video), str(output), *opts],
                              text=True, capture_output=True, timeout=30)

    def test_real_png_caption_and_paths(self):
        out = self.folder / "contact sheet %01d.png"
        result = self.cli(self.source, out, "--frames", "5", "--columns", "3", "--width", "180")
        self.assertEqual(result.returncode, 0, result.stderr)
        raw = out.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">2I", raw[16:24])
        self.assertEqual((w, h), (556, 276))
        pixels = subprocess.check_output(["ffmpeg", "-v", "error", "-pattern_type", "none",
                                         "-i", str(out), "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"])
        self.assertGreater(max(pixels[(110*w+6)*3:(131*w+130)*3]), 220, "expected white timestamp lettering")

    def test_no_overwrite(self):
        out = self.folder / "keep.png"
        out.write_bytes(b"keep me")
        result = self.cli(self.source, out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(out.read_bytes(), b"keep me")

    def test_no_overwrite_dangling_symlink(self):
        out = self.folder / "dangling.png"
        target = self.folder / "never-created.png"
        os.symlink(target, out)
        self.assertEqual(self.cli(self.source, out).returncode, 1)
        self.assertTrue(out.is_symlink())
        self.assertFalse(target.exists())

    def test_audio_only_is_rejected(self):
        out = self.folder / "nothing.png"
        result = self.cli(self.audio, out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("No readable video track", result.stderr)
        self.assertFalse(out.exists())

    def test_caps_and_png_extension(self):
        self.assertEqual(self.cli(self.source, self.folder / "x.png", "--frames", "37").returncode, 2)
        self.assertEqual(self.cli(self.source, self.folder / "x.jpeg").returncode, 2)
        self.assertEqual(self.cli(self.source, self.folder / "x.png", "--width", "163").returncode, 2)

    def test_single_thumbnail(self):
        out = self.folder / "single.png"
        result = self.cli(self.source, out, "--frames", "1", "--width", "160")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1×1", result.stdout)


if __name__ == "__main__":
    unittest.main()
