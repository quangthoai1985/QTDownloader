"""Tải video qua yt-dlp (yt-dlp giả, không ra Internet)."""
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

import pytest
from conftest import wait_done, wait_until

from qtdownloader.core import video as V
from qtdownloader.core.probe import DownloadError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YT = "https://www.youtube.com/watch?v=aqz-KE-bpKQ"


@pytest.mark.parametrize("url,want", [
    (YT + "&list=PL123&t=5", YT),
    ("https://youtu.be/aqz-KE-bpKQ?si=x", YT),
    ("https://m.youtube.com/shorts/aqz-KE-bpKQ", YT),
    ("https://www.facebook.com/watch/?v=123456&ref=x", "https://www.facebook.com/watch/?v=123456"),
    ("https://www.facebook.com/reel/123?s=1", "https://www.facebook.com/reel/123"),
    ("https://www.facebook.com/trang/videos/ten-bai/99/", "https://www.facebook.com/trang/videos/ten-bai/99/"),
    ("https://fb.watch/abc_1/", "https://fb.watch/abc_1/"),
    ("https://www.youtube.com/", ""), ("https://www.youtube.com/playlist?list=PL1", ""),
    ("https://www.facebook.com/", ""), ("https://youtube.com.evil.vn/watch?v=aqz-KE-bpKQ", ""),
    ("https://evilyoutube.com/watch?v=aqz-KE-bpKQ", ""), ("file:///c:/x", ""), ("--exec=calc", ""),
])
def test_canonical_url(url, want):
    assert V.canonical_video_url(url) == want


def test_args_and_cookies_are_safe():
    a = V.build_args("yt.exe", YT, r"D:\100% phim", quality="1080", deno="d.exe", ffmpeg="ff", connections=99,
                     limit_kb=500)
    assert a[-2:] == ["--", YT] and "--ignore-config" in a and a[a.index("-N") + 1] == "16"
    assert a[a.index("--limit-rate") + 1] == "500K" and "res:1080,fps,vcodec:h264,channels:2,acodec:aac" in a
    assert "--cookies" not in a and "100%% phim" in a[a.index("-o") + 1]
    txt = V.netscape_cookies([
        {"domain": ".facebook.com", "name": "xs", "value": "bí mật", "path": "/", "secure": True, "httpOnly": True,
         "expirationDate": 1900000000.5},
        {"domain": ".x.com", "name": "a", "value": "1\n.evil.com\tTRUE"}, "rác", {"name": "thiếu domain"}])
    assert txt.splitlines()[1:] == ["#HttpOnly_.facebook.com\tTRUE\t/\tTRUE\t1900000000\txs\tbí mật"]


def test_error_messages():
    assert V.classify_error(["ERROR: [youtube] a: Sign in to confirm you’re not a bot. Use --cookies"])[1] is True
    assert V.classify_error(["ERROR: [x] a: This video is DRM protected"]) == (
        "Video được bảo vệ bằng DRM — QT Downloader không tải nội dung này", False)
    assert "không còn" in V.classify_error(["ERROR: [youtube] a: This video is unavailable", "x"])[0]
    assert "Công cụ" in V.classify_error([])[0]
    assert "trực tiếp" in V.missing_output_error([], False)
    assert "ffmpeg" in V.missing_output_error(
        ["WARNING: You have requested merging of multiple formats but ffmpeg is not installed. The formats won't be merged"],
        True,
    )
    assert "trực tiếp" not in V.missing_output_error([], True)


@pytest.fixture
def vid(engine, tmp_path, monkeypatch):
    """Engine với công cụ giả: yt-dlp là script Python chạy bằng trình thông dịch hiện tại."""
    log = tmp_path / "log"
    log.mkdir()
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("PYTHONUTF8", "1")
    real = V.build_args
    monkeypatch.setattr(V, "build_args", lambda exe, *a, **k: [
        sys.executable, os.path.join(ROOT, "tests", "fake_ytdlp.py"), *real(exe, *a, **k)[1:]])
    monkeypatch.setattr(engine.tools, "exe", lambda name: str(tmp_path / (name + ".exe")))
    engine.fake_log = log
    engine.set_mode = lambda m: monkeypatch.setenv("FAKE_YTDLP", m)
    return engine


def test_download_names_file_and_cleans_up(vid, tmp_path):
    ident = vid.call_sync(vid.add_video, YT, "1080", "tên tạm")
    s = wait_done(vid, ident, 20)
    assert s["status"] == "completed", s["error"]
    assert os.path.isfile(s["path"]) and s["size"] == 8000
    assert s["filename"].startswith("Phim_ _Tập 1_ _ 100% 🎬") and s["filename"].endswith(".mp4")
    assert not os.path.exists(V.temp_dir(vid.items[ident]))
    assert s["category"] == "video"


def test_pause_resume_continues_partial(vid):
    vid.set_mode("slow")
    ident = vid.call_sync(vid.add_video, YT, "best", "")
    wait_until(lambda: vid.snapshot["items"].get(ident, {}).get("downloaded", 0) >= 2000, 20)
    assert vid.snapshot["items"][ident]["size"] == 10000
    assert vid.call_sync(vid.add_video, YT, "best", "") == ident      # bấm lần hai: không tạo mục trùng
    proc = vid.tasks[ident]._proc
    vid.call_sync(vid.pause, ident)
    assert proc.returncode is not None                                # tiến trình đã tắt hẳn
    wait_until(lambda: vid.snapshot["items"][ident]["status"] == "paused")
    vid.set_mode("ok")
    vid.call_sync(vid.resume, ident)
    assert wait_done(vid, ident, 20)["status"] == "completed"
    assert json.loads((vid.fake_log / "runs.log").read_text(encoding="utf-8"))["start"] >= 2000


def test_login_needs_consent_and_cookie_file_is_removed(vid):
    vid.set_mode("login")
    ident = vid.call_sync(vid.add_video, YT, "720", "")
    s = wait_done(vid, ident, 20)
    assert s["status"] == "error" and s["video"]["need_login"] and "đăng nhập" in s["error"]
    assert not (vid.fake_log / "cookies.log").exists()                # chưa đồng ý → không có cookie nào
    cookies = [{"domain": ".youtube.com", "name": "SID", "value": "bimat", "path": "/"}]
    assert vid.call_sync(vid.video_login, ident, cookies)
    wait_until(lambda: vid.items[ident].status == "completed", 20)
    assert "bimat" in (vid.fake_log / "cookies.log").read_text(encoding="utf-8")
    assert "bimat" not in (vid.fake_log / "runs.log").read_text(encoding="utf-8")      # không nằm trên dòng lệnh
    assert "bimat" not in json.dumps(vid.storage.load_all()) and ident not in vid.video_cookies
    assert not os.path.exists(V.temp_dir(vid.items[ident]))


def test_live_and_bad_input(vid):
    vid.set_mode("live")
    ident = vid.call_sync(vid.add_video, YT, "best", "")
    assert "trực tiếp" in wait_done(vid, ident, 20)["error"]
    vid.set_mode("no_ffmpeg")
    ident2 = vid.call_sync(vid.add_video, YT, "1080", "")
    err = wait_done(vid, ident2, 20)["error"]
    assert "ffmpeg" in err and "trực tiếp" not in err
    for bad in (("https://example.com/a.mp4", "best"), (YT, "8k")):
        with pytest.raises(DownloadError):
            vid.call_sync(vid.add_video, *bad)


def test_remove_deletes_partial(vid):
    vid.set_mode("slow")
    ident = vid.call_sync(vid.add_video, YT, "best", "")
    wait_until(lambda: vid.snapshot["items"].get(ident, {}).get("downloaded", 0) > 0, 20)
    tmp = V.temp_dir(vid.items[ident])
    assert os.path.isdir(tmp)
    vid.call_sync(vid.remove, ident, True)
    assert not os.path.exists(tmp)


def test_api(vid):
    from qtdownloader.core.api_server import LocalApiServer
    api = LocalApiServer(vid, 0)

    async def start():
        await api.start()
        api.port = api.server.sockets[0].getsockname()[1]
    vid.call_sync(start)

    def post(path, body, origin="chrome-extension://abc"):
        req = urllib.request.Request(f"http://127.0.0.1:{api.port}{path}", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Origin": origin})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")
    try:
        assert post("/api/add-video", {"url": YT}, "https://www.youtube.com")[0] == 403   # trang web không gọi được
        assert post("/api/add-video", {"url": "https://a.vn/"})[0] == 400
        vid.set_mode("login")
        code, d = post("/api/add-video", {"url": YT, "quality": "best", "title": "x"})
        assert code == 200
        wait_done(vid, d["id"], 20)
        code, st = post("/api/video-status", {"id": d["id"]})
        assert st["needLogin"] is True and st["url"] == YT
        assert post("/api/video-login", {"id": d["id"], "cookies": "x"})[0] == 400
        assert post("/api/video-status", {"id": "khongco"})[0] == 404
    finally:
        vid.call_sync(api.stop)


@pytest.mark.skipif(shutil.which("node") is None, reason="cần Node.js")
def test_extension_video_button():
    r = subprocess.run(["node", os.path.join("tests", "video_harness.mjs")], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
