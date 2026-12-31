"""Công cụ ngoài để tải video (yt-dlp, Deno, ffmpeg): tải khi cần, tự cập nhật, quay về bản cũ.

Bố trí: `<dữ liệu>/tools/<tên>/<phiên bản>/…` và `tools/tools.json` ghi bản đang dùng + bản trước. Mỗi phiên bản một
thư mục nên không bao giờ ghi đè tệp đang chạy: đang tải video vẫn cập nhật được, lượt tải sau dùng bản mới.

Mọi gói tải về đều phải khớp SHA-256 do GitHub công bố (`digest`) và chạy thử được rồi mới đưa vào dùng.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import __version__
from .proc import CREATE_NO_WINDOW, clean_env
from .updater import UpdateCheckError, download_verified

log = logging.getLogger("qtdownloader.tools")

API = "https://api.github.com/repos/{repo}/releases/latest"
DAY = 24 * 3600


class ToolError(Exception):
    """Lỗi công cụ, thông điệp tiếng Việt hiển thị được cho người dùng."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    title: str
    purpose: str
    repo: str
    asset: re.Pattern
    exe: str
    test_args: tuple[str, ...]
    min_age_days: int = 0     # kho build lại mỗi ngày → chỉ làm mới khi bản đang dùng cũ hơn chừng này


SPECS: dict[str, ToolSpec] = {s.name: s for s in (
    ToolSpec("yt-dlp", "yt-dlp", "Lấy video từ YouTube, Facebook", "yt-dlp/yt-dlp",
             re.compile(r"^yt-dlp_win\.zip$"), "yt-dlp.exe", ("--version",)),
    ToolSpec("deno", "Deno", "Chạy mã JavaScript mà YouTube yêu cầu", "denoland/deno",
             re.compile(r"^deno-x86_64-pc-windows-msvc\.zip$"), "deno.exe", ("--version",)),
    ToolSpec("ffmpeg", "ffmpeg", "Ghép hình và tiếng", "yt-dlp/FFmpeg-Builds",
             re.compile(r"^ffmpeg-master-latest-win64-gpl-shared\.zip$"), "ffmpeg.exe", ("-version",), 90),
)}


def _valid_ffmpeg(exe: str) -> bool:
    if not exe or not os.path.isfile(exe):
        return False
    folder, ext = os.path.dirname(exe), os.path.splitext(exe)[1]
    if sys.platform == "win32" and ext.lower() != ".exe":
        return False
    return os.path.isfile(os.path.join(folder, "ffprobe" + ext))


def system_ffmpeg(configured: str = "") -> str:
    """ffmpeg có sẵn trên máy dùng được cho yt-dlp (phải kèm ffprobe cùng thư mục); "" nếu không có.

    Trên Windows bỏ qua wrapper .cmd/.bat (yt-dlp --ffmpeg-location chỉ nhận ffmpeg.exe/ffprobe.exe) và duyệt hết
    PATH để một wrapper đứng trước không che mất ffmpeg.exe thật phía sau.
    """
    cfg = configured.strip().strip('"')
    if _valid_ffmpeg(cfg):
        return cfg
    name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        folder = entry.strip().strip('"')
        if not folder:
            continue
        cand = os.path.join(folder, name)
        if _valid_ffmpeg(cand) and (sys.platform == "win32" or os.access(cand, os.X_OK)):
            return cand
    return ""


def smoke_test(exe: Path, args: tuple[str, ...]) -> None:
    try:
        r = subprocess.run([str(exe), *args], capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                           creationflags=CREATE_NO_WINDOW, env=clean_env())
    except subprocess.TimeoutExpired as e:
        raise ToolError(f"{exe.name} không phản hồi khi chạy thử") from e
    except OSError as e:
        if getattr(e, "winerror", 0) in (4551, 1260):
            raise ToolError(f"Windows (Smart App Control hoặc chính sách của máy) chặn {exe.name} vì tệp chưa có "
                            "chữ ký số") from e
        raise ToolError(f"Không chạy được {exe.name}: {e}") from e
    if r.returncode != 0:
        raise ToolError(f"{exe.name} chạy thử bị lỗi (mã {r.returncode})")


def _extract(archive: Path, dest: Path) -> None:
    """Giải nén vào thư mục tạm rồi đổi tên một lần → không có thư mục phiên bản dở dang."""
    tmp = dest.with_name(".tmp-" + dest.name)
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        with zipfile.ZipFile(archive) as z:
            z.extractall(tmp)
        shutil.rmtree(dest, ignore_errors=True)
        for attempt in range(6):
            try:
                os.replace(tmp, dest)
                return
            except PermissionError:       # trình diệt virus đang quét tệp vừa giải nén
                if attempt == 5:
                    raise
                time.sleep(0.5)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


class ToolManager:
    def __init__(self, engine):
        self.engine = engine
        self.dir: Path = engine.data_dir / "tools"
        self.api = os.environ.get("QTDOWNLOADER_TOOLS_API") or API
        self.specs = SPECS
        self._jobs: dict[str, asyncio.Task] = {}
        self._work: dict[str, dict] = {}       # tên → {"stage", "done", "total"} khi đang chạy, {"error"} khi lỗi
        self.state: dict[str, dict] = {}
        try:
            raw = json.loads((self.dir / "tools.json").read_text(encoding="utf-8"))
            self.state = {k: v for k, v in raw.items() if k in self.specs and isinstance(v, dict)}
        except (OSError, ValueError, AttributeError):
            pass

    # ------------------------------------------------------------------ tra cứu
    def _save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "tools.json.tmp"
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.dir / "tools.json")

    def _version_dir(self, name: str, version: str) -> Path:
        return self.dir / name / re.sub(r"[^\w.\-]", "_", version)

    def _find_exe(self, name: str, version: str) -> Path | None:
        folder = self._version_dir(name, version)
        return next(iter(sorted(folder.rglob(self.specs[name].exe))), None) if version and folder.is_dir() else None

    def managed_exe(self, name: str) -> str:
        exe = self._find_exe(name, self.state.get(name, {}).get("version", ""))
        return str(exe) if exe else ""

    def exe(self, name: str) -> str:
        """Đường dẫn tệp chạy; "" nếu chưa có. ffmpeg ưu tiên bản có sẵn trên máy."""
        if name == "ffmpeg":
            return system_ffmpeg(self.engine.settings.ffmpeg_path) or self.managed_exe(name)
        return self.managed_exe(name)

    def progress_text(self) -> str:
        for name, w in list(self._work.items()):
            if w.get("stage") == "downloading":
                pct = f" {w['done'] * 100 // w['total']}%" if w.get("total") else ""
                return f"Đang tải công cụ {self.specs[name].title}{pct} (chỉ lần đầu)…"
            if w.get("stage"):
                return f"Đang cài công cụ {self.specs[name].title}…"
        return "Đang chuẩn bị công cụ tải video…"

    def snapshot(self) -> list[dict]:
        out = []
        for name, spec in self.specs.items():
            st = self.state.get(name, {})
            out.append({"name": name, "title": spec.title, "purpose": spec.purpose,
                        "version": st.get("version", ""), "previous": st.get("previous", ""),
                        "checked": st.get("checked", 0.0), **{"stage": "", "error": ""}, **self._work.get(name, {})})
        return out

    # ------------------------------------------------------------------ thao tác
    async def ensure(self, names: tuple[str, ...]) -> None:
        """Bảo đảm các công cụ có mặt; thiếu thì tải về."""
        for name in names:
            if not await self._io(self.exe, name):
                await self.update(name)

    async def update(self, name: str) -> str:
        """Cài hoặc cập nhật ngay. Trả "installed" | "latest". Gọi trùng lúc thì dùng chung một lượt tải."""
        return await self._run(name, manual=True)

    async def _run(self, name: str, manual: bool) -> str:
        job = self._jobs.get(name)
        if job is None or job.done():
            job = asyncio.get_running_loop().create_task(self._update(name, manual))
            self._jobs[name] = job
        return await asyncio.shield(job)   # mục tải bị dừng không được huỷ lượt tải công cụ dùng chung

    async def auto_update(self) -> None:
        """Kiểm tra các công cụ ĐÃ cài. Chưa dùng tính năng tải video thì không tải gì."""
        self.engine.settings.last_tools_check = time.time()
        self.engine.settings.save(self.engine.settings_path)
        await self._io(self._cleanup)
        for name in self.specs:
            if not await self._io(self.managed_exe, name):
                continue
            try:
                if await self._run(name, manual=False) == "installed":
                    self.engine.emit("message", f"Đã cập nhật {self.specs[name].title} lên {self.state[name]['version']}")
            except ToolError as e:
                log.warning("Cập nhật %s: %s", name, e)

    async def rollback(self, name: str) -> str:
        """Quay về bản trước; tự cập nhật sẽ bỏ qua bản vừa rời cho tới khi có bản mới hơn."""
        job = self._jobs.get(name)
        if job is not None and not job.done():
            raise ToolError("Đang cập nhật công cụ này — hãy chờ xong")
        st = self.state.get(name, {})
        prev = st.get("previous", "")
        if not await self._io(self._find_exe, name, prev):
            raise ToolError("Không còn bản trước để quay về")
        self.state[name] = {**st, "version": prev, "previous": "", "blocked": st["version"]}
        self._save()
        return prev

    async def shutdown(self) -> None:
        jobs = [j for j in self._jobs.values() if not j.done()]
        for j in jobs:
            j.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)

    # ------------------------------------------------------------------ nội bộ
    async def _io(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.engine.io_pool, fn, *args)

    async def _latest(self, client: httpx.AsyncClient, spec: ToolSpec) -> dict:
        try:
            r = await client.get(self.api.format(repo=spec.repo), timeout=15.0, headers={
                "Accept": "application/vnd.github+json", "User-Agent": f"QTDownloader/{__version__}"})
            if r.status_code in (403, 429):
                raise ToolError("GitHub đang giới hạn lượt kiểm tra — thử lại sau")
            if r.status_code != 200:
                raise ToolError(f"GitHub trả lỗi HTTP {r.status_code} khi hỏi bản {spec.title}")
            d = r.json()
            asset = next((a for a in d.get("assets") or [] if spec.asset.match(str(a.get("name", "")))), None)
        except httpx.HTTPError as e:
            raise ToolError(f"Không kết nối được GitHub để tải {spec.title}: {e}") from e
        except (ValueError, AttributeError) as e:
            raise ToolError("Phản hồi của GitHub không hợp lệ") from e
        if asset is None:
            raise ToolError(f"Bản phát hành mới nhất của {spec.title} chưa có gói cho Windows")
        version = str(d.get("tag_name") or "").lstrip("v")
        if spec.min_age_days:      # tag cố định "latest" → lấy ngày phát hành làm phiên bản
            version = str(d.get("published_at") or "")[:10]
        if not version:
            raise ToolError(f"Không đọc được phiên bản {spec.title}")
        algo, _, sha = str(asset.get("digest") or "").partition(":")
        return {"version": version, "url": str(asset.get("browser_download_url") or ""),
                "sha256": sha if algo == "sha256" else "", "size": int(asset.get("size") or 0)}

    async def _update(self, name: str, manual: bool) -> str:
        spec = self.specs[name]
        if sys.platform != "win32" and self.specs is SPECS:
            raise ToolError("Tải công cụ tự động chỉ hỗ trợ Windows")
        archive = self.dir / f"{name}.zip"
        self._work[name] = {"stage": "checking"}
        error = ""
        try:
            st = self.state.get(name, {})
            installed = await self._io(self.managed_exe, name)
            async with self.engine.make_client(http2=False) as c:
                info = await self._latest(c, spec)
                ver = info["version"]
                if installed:
                    self.state[name] = st = {**st, "checked": time.time()}
                    self._save()
                    young = time.time() - st.get("installed", 0) < spec.min_age_days * DAY
                    if ver == st["version"] or (not manual and (young or ver == st.get("blocked"))):
                        return "latest"
                if not await self._io(self._find_exe, name, ver):
                    self._work[name] = {"stage": "downloading", "done": 0, "total": info["size"]}

                    def progress(done: int, total: int) -> None:
                        self._work[name] = {"stage": "downloading", "done": done, "total": total}
                    await download_verified(c, info["url"], archive, info["sha256"], info["size"], progress,
                                            what=f"gói {spec.title}")
                    self._work[name] = {"stage": "installing"}
                    await self._io(_extract, archive, self._version_dir(name, ver))
            self._work[name] = {"stage": "installing"}
            exe = await self._io(self._find_exe, name, ver)
            if exe is None:
                raise ToolError(f"Gói {spec.title} không có {spec.exe}")
            try:
                await self._io(smoke_test, exe, spec.test_args)
            except ToolError:
                await self._io(shutil.rmtree, self._version_dir(name, ver), True)
                raise
            self.state[name] = {"version": ver, "previous": st.get("version", "") if installed else "",
                                "installed": time.time(), "checked": time.time()}
            self._save()
            await self._io(self._cleanup, name)
            log.info("Đã cài %s %s", name, ver)
            return "installed"
        except (ToolError, UpdateCheckError) as e:
            error = str(e)
            raise ToolError(error) from e
        except (OSError, zipfile.BadZipFile) as e:
            error = f"Không cài được {spec.title}: {e}"
            raise ToolError(error) from e
        finally:
            self._work.pop(name, None)
            if error:
                self._work[name] = {"error": error}
            try:
                archive.unlink(missing_ok=True)
            except OSError:
                pass

    def _cleanup(self, only: str = "") -> None:
        """Xoá phiên bản cũ hơn bản trước. Đang có video tải thì thôi — tiến trình có thể còn dùng thư mục đó."""
        if self.engine.video_active():
            return
        for name in ([only] if only else self.specs):
            st = self.state.get(name, {})
            folder = self.dir / name
            busy = not only and self._work.get(name, {}).get("stage")   # đang cài: bản mới chưa ghi vào state
            if not st or not folder.is_dir() or busy:
                continue
            keep = {self._version_dir(name, v).name for v in (st.get("version"), st.get("previous")) if v}
            for d in folder.iterdir():
                if d.is_dir() and d.name not in keep and not d.name.startswith(".tmp-"):
                    shutil.rmtree(d, ignore_errors=True)
