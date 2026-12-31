"""Trình quản lý công cụ: GitHub giả trên localhost, "công cụ" là tệp .cmd đóng gói zip."""
import hashlib
import http.server
import io
import json
import re
import sys
import threading
import time
import zipfile

import pytest

from qtdownloader.core.tools import ToolError, ToolSpec, system_ffmpeg

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="công cụ chỉ có cho Windows")


@pytest.fixture
def gh(engine):
    """Máy chủ giả: gh.release(phiên bản, …) đặt bản mới nhất; gh.hits đếm số lần tải gói."""
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/pkg.zip":
                st.hits += 1
                time.sleep(st.delay)
                body = st.zip
            else:
                body = json.dumps(st.meta).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    class State:
        hits, delay, meta, zip = 0, 0.0, {}, b""

        def release(self, ver, code=0, digest=None):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                z.writestr("bin/tool.cmd", f"@exit /b {code}\r\n")
            self.zip = b.getvalue()
            sha = "sha256:" + hashlib.sha256(self.zip).hexdigest() if digest is None else digest
            self.meta = {"tag_name": ver, "published_at": "2026-01-01T00:00:00Z", "assets": [
                {"name": "pkg.zip", "browser_download_url": f"{base}/pkg.zip", "digest": sha, "size": len(self.zip)}]}
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    base = f"http://127.0.0.1:{srv.server_port}"
    st = State()
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    engine.tools.api = base + "/{repo}"
    engine.tools.specs = {"tool": ToolSpec("tool", "Tool", "thử", "a/b", re.compile(r"^pkg\.zip$"), "tool.cmd", ())}
    yield st
    srv.shutdown()


def test_install_update_rollback(engine, gh):
    t = engine.tools
    engine.call_sync(t.auto_update)
    assert gh.hits == 0 and t.exe("tool") == ""                       # chưa dùng thì không tự tải
    gh.release("1.0")
    engine.call_sync(t.ensure, ("tool",))
    assert "1.0" in t.exe("tool")
    engine.call_sync(t.auto_update)
    assert gh.hits == 1                                               # đã mới nhất → không tải lại
    gh.release("2.0")
    engine.call_sync(t.auto_update)
    assert t.state["tool"]["version"] == "2.0" and t.state["tool"]["previous"] == "1.0"
    gh.release("3.0")
    engine.call_sync(t.auto_update)
    assert sorted(p.name for p in (t.dir / "tool").iterdir()) == ["2.0", "3.0"]     # chỉ giữ một bản trước
    assert engine.call_sync(t.rollback, "tool") == "2.0"
    engine.call_sync(t.auto_update)
    assert t.state["tool"]["version"] == "2.0"                        # tự cập nhật bỏ qua bản vừa rời
    assert engine.call_sync(t.update, "tool") == "installed"          # bấm tay thì vẫn được
    assert json.loads((t.dir / "tools.json").read_text(encoding="utf-8"))["tool"]["version"] == "3.0"


@pytest.mark.parametrize("digest", ["", "sha256:" + "0" * 64, "md5:abc"])
def test_rejects_unverified_package(engine, gh, digest):
    gh.release("1.0", digest=digest)
    with pytest.raises(ToolError, match="SHA-256"):
        engine.call_sync(engine.tools.update, "tool")
    assert engine.tools.exe("tool") == "" and engine.tools.snapshot()[0]["error"]
    assert not (engine.tools.dir / "tool.zip").exists()


def test_broken_release_keeps_working_version(engine, gh):
    gh.release("1.0")
    engine.call_sync(engine.tools.update, "tool")
    gh.release("2.0", code=3)
    engine.call_sync(engine.tools.auto_update)                        # không ném lỗi ra ngoài
    assert engine.tools.state["tool"]["version"] == "1.0" and "1.0" in engine.tools.exe("tool")
    assert "chạy thử" in engine.tools.snapshot()[0]["error"]


def test_concurrent_callers_share_one_download(engine, gh):
    gh.release("1.0")
    gh.delay = 0.5
    futs = [engine.call(engine.tools.ensure, ("tool",)) for _ in range(4)]
    for f in futs:
        f.result(20)
    assert gh.hits == 1


def test_offline_error_is_readable(engine):
    engine.tools.api = "http://127.0.0.1:9/{repo}"
    with pytest.raises(ToolError, match="Không kết nối được GitHub"):
        engine.call_sync(engine.tools.update, "deno")


def test_system_ffmpeg_ignores_cmd_wrappers_and_incomplete_dirs(tmp_path, monkeypatch):
    shim = tmp_path / "shim"
    incomplete = tmp_path / "incomplete"
    real = tmp_path / "real"
    for d in (shim, incomplete, real):
        d.mkdir()
    (shim / "ffmpeg.cmd").write_text("@echo off\r\n", encoding="utf-8")
    (shim / "ffprobe.cmd").write_text("@echo off\r\n", encoding="utf-8")
    (incomplete / "ffmpeg.exe").write_bytes(b"")
    (real / "ffmpeg.exe").write_bytes(b"")
    (real / "ffprobe.exe").write_bytes(b"")

    # Chỉ có .cmd hoặc thiếu ffprobe.exe → bỏ qua để app tự tải ffmpeg.exe riêng
    monkeypatch.setenv("PATH", f"{shim};{incomplete}")
    assert system_ffmpeg() == ""
    assert system_ffmpeg(str(shim / "ffmpeg.cmd")) == ""

    # Wrapper .cmd đứng trước trong PATH không được che mất ffmpeg.exe thật phía sau
    monkeypatch.setenv("PATH", f"{shim};{incomplete};{real}")
    assert system_ffmpeg() == str(real / "ffmpeg.exe")
    assert system_ffmpeg(str(shim / "ffmpeg.cmd")) == str(real / "ffmpeg.exe")
    assert system_ffmpeg(f'"{real / "ffmpeg.exe"}"') == str(real / "ffmpeg.exe")
