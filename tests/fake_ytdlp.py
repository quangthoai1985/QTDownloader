"""yt-dlp giả cho test: in đúng các dòng QTD-* mà core/video.py đọc. Chế độ lấy từ biến FAKE_YTDLP."""
import json
import os
import sys
import time

args = sys.argv[1:]
mode = os.environ.get("FAKE_YTDLP", "ok")
out = args[args.index("-o") + 1].replace("%(ext)s", "mp4")
folder = os.path.dirname(out)
if "--cookies" in args:
    with open(args[args.index("--cookies") + 1], encoding="utf-8") as f:
        text = f.read()
    with open(os.path.join(os.environ["FAKE_LOG"], "cookies.log"), "w", encoding="utf-8") as f:
        f.write(text)
    mode = "ok"
if mode == "login":
    print("ERROR: [facebook] 123: Cannot parse data; Sign in to confirm your age", file=sys.stderr)
    sys.exit(1)
if mode == "live":
    sys.exit(0)
if mode == "no_ffmpeg":
    print("WARNING: You have requested merging of multiple formats but ffmpeg is not installed. The formats won't be merged",
          file=sys.stderr, flush=True)


def say(tag, obj, tail=""):
    print(tag, json.dumps(obj) + tail, flush=True)


say("QTD-INFO", {"title": 'Phim: "Tập 1" / 100% 🎬?', "format_id": "137+140", "filesize_approx": 9999,
                 "requested_formats.:.format_id": ["137", "140"], "requested_formats.:.filesize": [8000, 2000],
                 "requested_formats.:.filesize_approx": [8100]})     # đúng dạng yt-dlp 2026.12.12 in ra
part = os.path.join(folder, "video.f137.mp4.part")
start = os.path.getsize(part) if os.path.exists(part) else 0
with open(part, "ab") as f:
    for done in range(start + 1000, 8001, 1000):
        f.write(b"v" * 1000)
        f.flush()
        say("QTD-P", {"status": "downloading", "downloaded_bytes": done, "total_bytes": 8000, "speed": 5000.0}, " 137")
        time.sleep(0.3 if mode == "slow" else 0.01)
say("QTD-P", {"status": "finished", "downloaded_bytes": 2000, "total_bytes": 2000}, " 140")
if mode == "no_ffmpeg":
    sys.exit(0)
print('QTD-PP {"status": "started", "postprocessor": "Merger"}', file=sys.stderr, flush=True)
os.replace(part, out)
with open(os.path.join(os.environ["FAKE_LOG"], "runs.log"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"start": start, "args": args}) + "\n")
say("QTD-FILE", out)
