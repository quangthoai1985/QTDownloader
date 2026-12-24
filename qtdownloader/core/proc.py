"""Chạy công cụ ngoài (yt-dlp…) sao cho không bao giờ để lại tiến trình mồ côi.

yt-dlp tự gọi thêm Deno và ffmpeg. Windows không tự tắt tiến trình con khi tắt tiến trình cha, nên gom cả cây vào một
Job Object: đóng job (kể cả khi QT Downloader bị tắt đột ngột) thì Windows tắt mọi tiến trình trong đó.
"""

from __future__ import annotations

import os
import subprocess
import sys

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def clean_env() -> dict[str, str]:
    """Biến môi trường cho công cụ ngoài: bỏ dấu vết PyInstaller của app (yt-dlp cũng đóng gói bằng PyInstaller)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI_") and k != "_MEIPASS2"}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


class KillJob:
    """Job Object với KILL_ON_JOB_CLOSE. Ngoài Windows không làm gì (`ok` = False)."""

    def __init__(self) -> None:
        self._h = None
        self.ok = False
        if sys.platform != "win32":
            return
        import ctypes
        from ctypes import wintypes as w

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.OpenProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        k.CloseHandle.argtypes = [w.HANDLE]
        self._k = k
        self._h = k.CreateJobObjectW(None, None)
        if not self._h:
            return
        info = Extended()
        info.Basic.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        self.ok = bool(k.SetInformationJobObject(self._h, 9, ctypes.byref(info), ctypes.sizeof(info)))

    def add(self, pid: int) -> bool:
        if not self.ok:
            return False
        h = self._k.OpenProcess(0x0101, False, pid)   # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if not h:
            return False
        try:
            return bool(self._k.AssignProcessToJobObject(self._h, h))
        finally:
            self._k.CloseHandle(h)

    def kill(self) -> None:
        if self._h:
            self._k.TerminateJobObject(self._h, 1)

    def close(self) -> None:
        if self._h:
            self._k.CloseHandle(self._h)
            self._h, self.ok = None, False
