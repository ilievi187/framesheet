# FrameSheet

Turn a video into a timestamped PNG contact sheet before editing. Pick moments to review without scrubbing the full recording. Everything runs locally; inputs are never modified or uploaded.

```sh
python3 framesheet.py "long recording.mp4" "preview.png"
python3 framesheet.py "long recording.mp4" "preview-dense.png" --frames 24 --columns 6 --width 320
```

By default: 12 frames, 4 columns, 320 px per tile. The first video track (excluding cover art) is used. Samples are taken inside equally spaced sections rather than exactly at the start or end. Labels show requested times; the decoded frame can be a little later, depending on the recording. The target must be a new .png file. Existing output is never overwritten. Audio-only files, invalid clips, and input URLs are rejected. No scene detection is attempted.

Requires Python 3 and FFmpeg/ffprobe with scale (including reset_sar), pad, drawtext (and a discoverable font), tile and PNG support. Tested on Ubuntu with FFmpeg 8.0.1. No pip packages.

```sh
python3 -m unittest -v
```

## Support

[Buy me a coffee](https://buymeacoffee.com/aurorauap)

MIT licensed.
