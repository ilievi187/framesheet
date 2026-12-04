#!/usr/bin/env python3
"""Make a timestamped PNG contact sheet from a local video."""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import math
import os
import subprocess
import sys
import tempfile
import shutil


class FrameSheetError(Exception):
    pass


def run(argv, *, cwd=None, timeout=30):
    try:
        p = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, errors="replace", timeout=timeout)
    except FileNotFoundError as e:
        raise FrameSheetError(f"{argv[0]} not found. Install FFmpeg and ffprobe.") from e
    except subprocess.TimeoutExpired as e:
        raise FrameSheetError(f"{argv[0]} did not finish in {timeout} seconds.") from e
    if p.returncode:
        last_lines = "\n".join(p.stderr.strip().splitlines()[-4:])
        raise FrameSheetError(f"{argv[0]} failed: {last_lines}")
    return p.stdout


def probe(source):
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file",
               "-select_streams", "V:0", "-show_entries", "stream=duration:format=duration",
               "-of", "json", str(source)])
    try:
        data = json.loads(raw)
        stream = data.get("streams", [])[0]
    except (ValueError, IndexError, TypeError) as e:
        raise FrameSheetError("No readable video track found.") from e
    for value in (stream.get("duration"), data.get("format", {}).get("duration")):
        try:
            duration = Decimal(str(value))
        except InvalidOperation:
            continue
        if duration.is_finite() and 0 < duration <= 86_400_000:
            return duration
    raise FrameSheetError("Could not determine a positive video duration.")


def timestamps(duration, count):
    return [duration * (Decimal(i) + Decimal(".5")) / count for i in range(count)]


def label(timestamp):
    whole, milliseconds = divmod(int(timestamp * 1000), 1000)
    minutes, seconds = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{milliseconds:03d}"


def make_sheet(source, output, frames, cols, width):
    if not source.is_file():
        raise FrameSheetError(f"Input is not a local regular file: {source}")
    if not output.parent.is_dir():
        raise FrameSheetError(f"Output directory does not exist: {output.parent}")
    if os.path.lexists(output):
        raise FrameSheetError(f"Output already exists: {output}")
    times = timestamps(probe(source), frames)
    cols = min(cols, frames)
    rows = math.ceil(frames / cols)
    height = (width * 9 // 16 + 1) // 2 * 2
    ff = ["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-filter_threads", "1"]
    with tempfile.TemporaryDirectory(prefix="framesheet-") as dirname:
        folder = Path(dirname)
        for i, t in enumerate(times):
            (folder / "timestamp.txt").write_text(label(t), encoding="ascii")
            vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease:"
                  f"force_divisible_by=2:reset_sar=1,pad={width}:{height+30}:(ow-iw)/2:"
                  f"({height}-ih)/2:color=0x141414,"
                  f"drawtext=textfile=timestamp.txt:expansion=none:fontsize=16:"
                  f"fontcolor=white:x=8:y={height+6}")
            thumb = f"thumb-{i:03d}.png"
            run(ff + ["-ss", f"{t:.6f}", "-threads", "1", "-protocol_whitelist", "file",
                      "-i", str(source), "-map", "0:V:0", "-vf", vf,
                      "-frames:v", "1", "-threads", "1", "-update", "1", thumb], cwd=folder)
            if not (folder / thumb).is_file():
                raise FrameSheetError(f"No decodable frame at {label(t)}. Try fewer tiles.")
        staged = folder / "sheet.png"
        run(ff + ["-framerate", "1", "-start_number", "0", "-i", "thumb-%03d.png",
                  "-vf", f"tile={cols}x{rows}:nb_frames={frames}:padding=4:margin=4:color=0x141414",
                  "-frames:v", "1", "-threads", "1", "-update", "1", staged.name], cwd=folder)
        # Exclusive create, including dangling symlinks and concurrent writers.
        with staged.open("rb") as src:
            with output.open("xb") as dst:
                identity = os.fstat(dst.fileno())
                try:
                    shutil.copyfileobj(src, dst)
                    dst.flush()
                except BaseException:
                    try:
                        current = output.lstat()
                        if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                            output.unlink()
                    except OSError:
                        pass
                    raise
    print(f"{output} ({frames} frames, {cols}×{rows})")


def bounded(lo, hi):
    def parse(value):
        try:
            number = int(value)
        except ValueError as e:
            raise argparse.ArgumentTypeError("must be an integer") from e
        if not lo <= number <= hi:
            raise argparse.ArgumentTypeError(f"must be in {lo}..{hi}")
        return number
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="Local video file")
    parser.add_argument("output", type=Path, help="New .png path")
    parser.add_argument("--frames", type=bounded(1, 36), default=12)
    parser.add_argument("--columns", type=bounded(1, 8), default=4)
    parser.add_argument("--width", type=bounded(160, 480), default=320, help="Tile width in pixels")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".png":
        parser.error("output must end in .png")
    if args.width % 2:
        parser.error("--width must be even")
    try:
        make_sheet(args.video.absolute(), args.output.absolute(), args.frames, args.columns, args.width)
    except (FrameSheetError, OSError) as exc:
        print(f"framesheet: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
