"""Tự dò số kết nối: chỉ giữ thêm kết nối khi tốc độ thật sự tăng.

Leo đồi trên số kết nối: đo tốc độ thực ở mức hiện tại, thử gấp đôi, tăng đáng kể thì giữ và thử tiếp, không thì quay
về. Đã ổn định thì lâu lâu đo lại (giảm trước, tăng sau) vì đường truyền thay đổi theo thời gian. Chỉ làm tính toán,
không I/O — HttpTask báo số byte đã nhận và làm theo `target`.
"""

from __future__ import annotations

SETTLE = 0.5            # chờ kết nối mới tăng tốc rồi mới đo
MEASURE = 1.0
OPEN_TIMEOUT = 8.0      # không đạt được số kết nối đích (tệp sắp xong, không còn gì để chia) → thôi dò
MIN_GAIN = 1.15         # gấp đôi kết nối phải nhanh hơn ít nhất 15% mới đáng giữ
SCALES = 1.4            # nhanh hơn chừng này: máy chủ giới hạn theo kết nối → khỏi thử giảm
KEEP = 0.95             # giảm nửa kết nối mà vẫn giữ được 95% tốc độ → dùng ít hơn
RECHECK = 8.0
RECHECK_MAX = 60.0
START = 4


class ConnTuner:
    def __init__(self, maximum: int, start: int, t: float):
        self.maximum = max(1, maximum)
        self.target = max(1, min(self.maximum, start))
        self.settled = False
        self._up = True
        self._scales = False
        self._trial_from = 0        # số kết nối trước khi thử; 0 = đang đo mức gốc
        self._base = 0.0
        self._pause = RECHECK
        self._next = 0.0
        self._restart(t)

    def _restart(self, t: float) -> None:
        self._changed = t
        self._ready: float | None = None
        self._mark = (0.0, 0)

    def _settle(self, t: float, changed: bool) -> None:
        self.settled = True
        self._trial_from = 0
        self._pause = RECHECK if changed else min(RECHECK_MAX, self._pause * 2)
        self._next = t + self._pause

    def _try(self, t: float, limit: int) -> bool:
        new = min(limit, self.target * 2) if self._up else max(1, self.target // 2)
        if new == self.target:
            return False
        self._trial_from, self.target = self.target, new
        self._restart(t)
        return True

    def _sample(self, t: float, received: int, opened: int) -> float | None:
        if opened != self.target:
            self._ready = None
            return None
        if self._ready is None:
            self._ready = t
        if t - self._ready < SETTLE or not self._mark[0] or self._mark[0] < self._ready:
            self._mark = (t, received)
            return None
        dt = t - self._mark[0]
        return (received - self._mark[1]) / dt if dt >= MEASURE else None

    def update(self, t: float, received: int, opened: int, cap: int) -> int:
        limit = max(1, min(self.maximum, cap))
        if self.target > limit:               # máy chủ vừa từ chối bớt kết nối
            self.target = limit
            self._settle(t, False)
            return self.target
        if self.settled:
            if t < self._next:
                return self.target
            self.settled = False
            self._up = not self._up or self._scales
            self._restart(t)
        rate = self._sample(t, received, opened)
        if rate is None:
            if t - self._changed > OPEN_TIMEOUT:
                if self._trial_from:
                    self.target = min(limit, self._trial_from)
                self._settle(t, False)
            return self.target
        if not self._trial_from:              # vừa đo xong mức gốc
            self._base = rate
            if not self._try(t, limit):
                self._settle(t, False)
            return self.target
        before = self._trial_from
        need = MIN_GAIN if self._up else KEEP
        if rate >= self._base * need and rate > 0:
            if self._up:
                self._scales = rate >= self._base * SCALES
            self._base = rate
            if not self._try(t, limit):
                self._settle(t, True)
        else:
            if self._up:
                self._scales = False
            self.target = min(limit, before)
            self._settle(t, False)
        return self.target
