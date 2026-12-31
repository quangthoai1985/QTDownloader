"""Tải video YouTube/Facebook bằng yt-dlp (tiến trình con).

yt-dlp lo lấy địa chỉ luồng, tải và ghép; QT Downloader lo danh sách, tiến độ, dừng/tiếp tục, tên tệp. Dừng = tắt cả
cây tiến trình; tiếp tục = chạy lại, yt-dlp nối từ tệp `.part` trong thư mục tạm của mục tải.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
from collections import deque
from urllib.parse import parse_qs, quote, urlsplit

from . import models as M
from .fileio import mark_of_the_web
from .probe import DownloadError
from .proc import CREATE_NO_WINDOW, KillJob, clean_env
from .tools import ToolError
from .util import now, sanitize_filename, unique_path

log = logging.getLogger("qtdownloader.video")

QUALITIES = {"best": "Tốt nhất", "1080": "1080p", "720": "720p", "audio": "Chỉ âm thanh"}
MAX_COOKIES = 500

_YT_HOST = re.compile(r"(^|\.)youtube\.com$")
_FB_HOST = re.compile(r"(^|\.)facebook\.com$")
_YT_ID = re.compile(r"^[\w-]{11}$")
_FB_PATH = re.compile(r"^/(?:[^/]+/videos/(?:[^/]+/)?\d+|reel/\d+|share/[vr]/[\w-]+|[^/]+/posts/[^/]+|"
                      r"groups/[^/]+/(?:posts|permalink)/\d+)/?$")


def canonical_video_url(url: str) -> str:
    """Địa chỉ gọn của MỘT video YouTube/Facebook; "" nếu không phải (trang chủ, danh sách phát, trang khác)."""
    try:
        u = urlsplit((url or "").strip())
        host = (u.hostname or "").lower()
    except ValueError:
        return ""
    if u.scheme not in ("http", "https"):
        return ""
    q = parse_qs(u.query)
    parts = [p for p in u.path.split("/") if p]
    if host == "youtu.be" or _YT_HOST.search(host):
        if host == "youtu.be":
            vid = parts[0] if parts else ""
        elif parts[:1] == ["watch"]:
            vid = q.get("v", [""])[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "live", "embed"):
            vid = parts[1]
        else:
            vid = ""
        return f"https://www.youtube.com/watch?v={vid}" if _YT_ID.match(vid) else ""
    if host == "fb.watch" and parts:
        return f"https://fb.watch/{quote(parts[0])}/"
    if _FB_HOST.search(host):
        vid = q.get("v", [""])[0]
        if parts[:1] in (["watch"], ["video.php"]) and vid.isdigit():
            return f"https://www.facebook.com/watch/?v={vid}"
        if _FB_PATH.match(u.path):
            return "https://www.facebook.com" + quote(u.path, safe="/%")
    return ""


def format_args(quality: str) -> list[str]:
    if quality == "audio":
        return ["-f", "ba/b", "-S", "channels:2,acodec:aac", "-x", "--audio-format", "m4a"]
    if quality in ("1080", "720"):     # ưu tiên H.264 + AAC: mở được trên mọi máy
        return ["-f", "bv*+ba/b", "-S", f"res:{quality},fps,vcodec:h264,channels:2,acodec:aac", "--merge-output-format", "mp4"]
    return ["-f", "bv*+ba/b", "-S", "res,fps,channels:2,acodec:aac", "--merge-output-format", "mp4"]


# Không lồng `.{…}` trong `.{…}`: yt-dlp không báo lỗi mà in "NA" → mất tiêu đề và kích thước
_FMT = "requested_formats.:."
_INFO = (f"before_dl:QTD-INFO %(.{{title,format_id,filesize,filesize_approx,"
         f"{_FMT}format_id,{_FMT}filesize,{_FMT}filesize_approx}})j")
_PROGRESS = ("download:QTD-P %(progress.{status,downloaded_bytes,total_bytes,total_bytes_estimate,speed})j "
             "%(info.format_id)s")


def build_args(exe: str, url: str, tmpdir: str, *, quality: str, deno: str, ffmpeg: str, connections: int,
               limit_kb: int = 0, cookies: str = "", proxy: str = "", verify_tls: bool = True, retries: int = 10,
               timeout: int = 30, cache: str = "") -> list[str]:
    a = [exe, "--ignore-config", "--encoding", "utf-8", "--no-playlist", "--newline", "--progress",
         "--progress-delta", "0.3", "--match-filters", "!is_live & !is_upcoming",
         "--js-runtimes", f"deno:{deno}", "--ffmpeg-location", ffmpeg,
         "-N", str(max(1, min(16, connections))), "--retries", str(retries), "--socket-timeout", str(timeout),
         *format_args(quality), "--print", _INFO, "--print", "after_move:QTD-FILE %(filepath)j",
         "--progress-template", _PROGRESS,
         "--progress-template", "postprocess:QTD-PP %(progress.{status,postprocessor})j",
         "-o", os.path.join(tmpdir.replace("%", "%%"), "video.%(ext)s")]
    if limit_kb > 0:
        a += ["--limit-rate", f"{limit_kb}K"]
    if cookies:
        a += ["--cookies", cookies]
    if proxy:
        a += ["--proxy", proxy]
    if not verify_tls:
        a.append("--no-check-certificates")
    if cache:
        a += ["--cache-dir", cache]
    return [*a, "--", url]


def netscape_cookies(cookies: list[dict]) -> str:
    """Danh sách cookie của extension → tệp cookies.txt. Bỏ mục có ký tự điều khiển (chèn dòng giả)."""
    out = ["# Netscape HTTP Cookie File"]
    for c in cookies[:MAX_COOKIES]:
        if not isinstance(c, dict):
            continue
        domain, path = str(c.get("domain") or ""), str(c.get("path") or "/")
        name, value = str(c.get("name") or ""), str(c.get("value") or "")
        if not domain or not name or any(re.search(r"[\x00-\x1f]", x) for x in (domain, path, name, value)):
            continue
        try:
            expires = int(float(c.get("expirationDate") or 0))
        except (TypeError, ValueError):
            expires = 0
        row = [domain, "TRUE" if domain.startswith(".") else "FALSE", path, "TRUE" if c.get("secure") else "FALSE",
               str(expires), name, value]
        out.append(("#HttpOnly_" if c.get("httpOnly") else "") + "\t".join(row))
    return "\n".join(out) + "\n"


_LOGIN = re.compile(r"sign in|log ?in\b|logged[- ]in|--cookies|registered users|private video|confirm your age|"
                    r"not a bot|members[- ]only|join this channel", re.I)


def classify_error(lines: list[str]) -> tuple[str, bool]:
    """Dòng lỗi của yt-dlp → (thông điệp tiếng Việt, có phải do cần đăng nhập không)."""
    err = next((ln for ln in reversed(lines) if ln.startswith("ERROR:")), "")
    text = re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)?([\w-]+:\s*)?", "", err).strip()
    if re.search(r"\bDRM\b", text):
        return "Video được bảo vệ bằng DRM — QT Downloader không tải nội dung này", False
    if _LOGIN.search(text):
        return "Trang yêu cầu đăng nhập để xem video này", True
    if re.search(r"video (is )?(unavailable|not available)|has been removed|isn't available", text, re.I):
        return "Video không còn hoặc không xem được ở khu vực của bạn", False
    if re.search(r"getaddrinfo|timed out|Connection|Unable to download webpage", text, re.I):
        return "Lỗi mạng khi mở trang video — kiểm tra kết nối rồi bấm Tiếp tục", False
    if not text:
        return "yt-dlp dừng bất thường — thử lại, hoặc cập nhật công cụ trong Tuỳ chọn → Công cụ", False
    return f"yt-dlp: {text[:300]} — nếu lặp lại, hãy cập nhật công cụ trong Tuỳ chọn → Công cụ", False


def missing_output_error(lines: list[str], started: bool) -> str:
    """yt-dlp thoát 0 nhưng không có tệp kết quả → phân biệt phát trực tiếp với lỗi thiếu ffmpeg/ghép tệp."""
    if any(re.search(r"ffmpeg.*not installed|won't be merged", ln, re.I) for ln in lines):
        return "Không tìm thấy ffmpeg để ghép hình và tiếng — kiểm tra đường dẫn ffmpeg.exe trong Tuỳ chọn"
    if started:
        return "yt-dlp đã tải xong nhưng không tạo được tệp kết quả — thử lại hoặc cập nhật công cụ trong Tuỳ chọn → Công cụ"
    return "Video đang hoặc sắp phát trực tiếp — chưa hỗ trợ"


def temp_dir(item: M.DownloadItem) -> str:
    """Theo mã mục, không theo tên tệp (tên đổi khi biết tiêu đề thật)."""
    return os.path.join(item.save_dir, f".{item.id}.tdytdl")


class YtdlTask:
    def __init__(self, engine, item: M.DownloadItem):
        self.engine = engine
        self.item = item
        self.settings = engine.settings
        self.workers: dict = {}
        self.segmap = None
        self.single_seg = None
        self.ranged = False
        self.speed = 0.0
        self.message = ""
        self._stop = asyncio.Event()
        self._job: KillJob | None = None
        self._proc: asyncio.subprocess.Process | None = None
        self._errors: deque[str] = deque(maxlen=40)
        self._warnings: deque[str] = deque(maxlen=20)
        self._sizes: dict[str, int] = {}       # mã định dạng → kích thước
        self._done: dict[str, int] = {}
        self._started = False
        self._result = ""

    # ------------------------------------------------------------------ điều khiển
    def stop(self) -> None:
        self._stop.set()
        self._kill()

    def set_speed_limit(self, kb: int) -> None:
        self.item.speed_limit_kb = kb
        self.message = "Giới hạn tốc độ mới có hiệu lực sau khi Tạm dừng rồi Tiếp tục"

    def _kill(self) -> None:
        if self._job is not None and self._job.ok:
            self._job.kill()
        if self._proc is not None and self._proc.returncode is None:
            try:
                self._proc.kill()
            except (ProcessLookupError, PermissionError):
                pass

    # ------------------------------------------------------------------ chạy
    async def run(self) -> None:
        item = self.item
        item.status, item.error, item.last_try = M.CONNECTING, "", now()
        item.resumable = True
        item.video["need_login"] = False
        self.engine.changed(item)
        try:
            await self._prepare_tools()
            if not self._stop.is_set():
                await self._download()
            if self._stop.is_set() and item.status != M.COMPLETED:
                self._paused()
        except asyncio.CancelledError:
            self._paused()
            raise
        except (DownloadError, ToolError) as e:
            self._paused() if self._stop.is_set() else self._error(str(e))
        except OSError as e:
            self._error(f"Không ghi hoặc chạy được: {e}")
        except Exception as e:
            log.exception("Lỗi tải video %s", item.url)
            self._error(f"Lỗi nội bộ: {e}")
        finally:
            self._kill()

    async def _prepare_tools(self) -> None:
        """Chờ công cụ sẵn sàng, vẫn dừng được ngay (lượt tải công cụ dùng chung thì để chạy tiếp)."""
        ready = asyncio.ensure_future(self.engine.tools.ensure(("yt-dlp", "deno", "ffmpeg")))
        halted = asyncio.ensure_future(self._stop.wait())
        try:
            while not (ready.done() or halted.done()):
                await asyncio.wait({ready, halted}, timeout=0.5, return_when=asyncio.FIRST_COMPLETED)
                if not ready.done():
                    self.message = self.engine.tools.progress_text()
            if ready.done():
                ready.result()
        finally:
            self.message = ""
            for f in (ready, halted):
                f.cancel()
            await asyncio.gather(ready, halted, return_exceptions=True)

    async def _download(self) -> None:
        item, s, tools = self.item, self.settings, self.engine.tools
        tmp = temp_dir(item)
        os.makedirs(tmp, exist_ok=True)
        limits = [x for x in (item.speed_limit_kb, s.global_speed_limit_kb) if x > 0]
        cookies = self.engine.video_cookies.get(item.id)
        jar = os.path.join(tmp, "cookies.txt") if cookies else ""
        try:
            if jar:
                with open(jar, "w", encoding="utf-8", newline="\n") as f:
                    f.write(netscape_cookies(cookies))
            args = build_args(
                tools.exe("yt-dlp"), item.url, tmp, quality=item.video.get("quality", "best"),
                deno=tools.exe("deno"), ffmpeg=os.path.dirname(tools.exe("ffmpeg")),
                connections=item.connections or s.max_connections, limit_kb=min(limits, default=0), cookies=jar,
                proxy=s.proxy, verify_tls=s.verify_tls, retries=s.max_retries, timeout=s.timeout,
                cache=str(tools.dir / "cache"))
            rc = await self._run_process(args)
        finally:
            if jar:
                try:
                    os.remove(jar)
                except OSError:
                    log.warning("Không xoá được tệp cookie tạm")
        if self._stop.is_set():
            return
        if rc != 0:
            msg, login = classify_error(list(self._errors))
            if login and cookies:
                msg, login = "Tài khoản đang đăng nhập trên trình duyệt cũng không xem được video này", False
            item.video["need_login"] = login
            raise DownloadError(msg)
        if not self._result or not os.path.isfile(self._result):
            raise DownloadError(missing_output_error(list(self._warnings) + list(self._errors),
                                                     self._started or bool(self._result)))
        await self._finish()

    async def _run_process(self, args: list[str]) -> int:
        self._job = KillJob()
        try:
            self._proc = p = await asyncio.create_subprocess_exec(
                *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, limit=1 << 20,
                creationflags=CREATE_NO_WINDOW, env=clean_env())
            self._job.add(p.pid)
            if self._stop.is_set():      # bấm dừng đúng lúc tiến trình đang được tạo
                self._kill()
            await asyncio.gather(self._read(p.stdout), self._read(p.stderr))
            return await p.wait()
        finally:
            self._kill()
            self._job.close()
            self.speed = 0.0

    async def _read(self, stream: asyncio.StreamReader) -> None:
        while True:
            try:
                raw = await stream.readline()
            except ValueError:           # dòng dài quá giới hạn — bỏ qua
                continue
            if not raw:
                return
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                self._on_line(line)
            except (ValueError, TypeError, AttributeError) as e:
                log.warning("Không hiểu dòng của yt-dlp (%s): %s", e, line[:200])

    def _on_line(self, line: str) -> None:
        item = self.item
        tag, _, rest = line.partition(" ")
        if tag == "QTD-P":
            self._started = True
            data, end = json.JSONDecoder().raw_decode(rest)
            fid = rest[end:].strip()
            self._done[fid] = int(data.get("downloaded_bytes") or 0)
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            if total:
                self._sizes[fid] = int(total)
            item.downloaded = sum(self._done.values())
            item.size = max(sum(self._sizes.values()), item.downloaded) if self._sizes else -1
            self.speed = float(data.get("speed") or 0)
            item.status = M.DOWNLOADING
            self.engine.changed(item)
        elif tag == "QTD-INFO":
            self._on_info(json.loads(rest))
        elif tag == "QTD-PP":
            if json.loads(rest).get("status") == "started":
                item.status, self.speed = M.MERGING, 0.0
                self.engine.changed(item)
        elif tag == "QTD-FILE":
            self._result = json.loads(rest)
        else:
            if line.startswith(("ERROR:", "WARNING:")):
                log.info("yt-dlp: %s", line[:500])
                if line.startswith("WARNING:"):
                    self._warnings.append(line)
            self._errors.append(line)

    def _on_info(self, info: dict) -> None:
        self._started = True
        item = self.item
        ids = info.get(_FMT + "format_id")
        for key in ("filesize_approx", "filesize"):        # số chính xác ghi đè số ước lượng
            sizes = info.get(_FMT + key) if ids else [info.get(key)]
            if sizes and len(sizes) == len(ids or [0]):    # yt-dlp bỏ mục trống → không khớp thì không dùng
                self._sizes.update({str(i): int(n) for i, n in zip(ids or [info.get("format_id")], sizes) if n})
        if not item.video.get("named") and info.get("title"):
            self._rename(str(info["title"]), "m4a" if item.video.get("quality") == "audio" else "mp4")
            item.video["named"] = True
        item.status = M.DOWNLOADING
        self.engine.changed(item, persist=True)

    def _rename(self, title: str, ext: str) -> None:
        item = self.item
        taken = {i.path for i in self.engine.items.values() if i.status != M.COMPLETED and i.id != item.id}
        item.filename = unique_path(item.save_dir, sanitize_filename(f"{title[:150]}.{ext}", f"video.{ext}"), taken)

    async def _finish(self) -> None:
        item = self.item
        ext = os.path.splitext(self._result)[1]
        name = os.path.splitext(item.filename)[0] + ext
        if os.path.exists(os.path.join(item.save_dir, name)):
            name = unique_path(item.save_dir, name)
        item.filename = name
        io = asyncio.get_running_loop().run_in_executor
        await io(self.engine.io_pool, os.replace, self._result, item.path)
        await io(self.engine.io_pool, lambda: shutil.rmtree(temp_dir(item), ignore_errors=True))
        mark_of_the_web(item.path, item.url, item.page_url)
        item.size = item.downloaded = os.path.getsize(item.path)
        item.status, item.completed = M.COMPLETED, now()
        self.engine.video_cookies.pop(item.id, None)
        self.engine.changed(item, persist=True)
        self.engine.emit("completed", item)

    def _paused(self) -> None:
        self.item.status = M.QUEUED if self.engine.requeue_on_stop(self.item) else M.PAUSED
        self.engine.changed(self.item, persist=True)

    def _error(self, msg: str) -> None:
        self.item.status, self.item.error = M.ERROR, msg
        self.engine.changed(self.item, persist=True)
        self.engine.emit("error", self.item)
