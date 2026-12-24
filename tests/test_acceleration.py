"""Kết nối treo/chậm, tự dò số kết nối, máy chủ từ chối client tự xưng là Chrome."""
import hashlib
import time

import pytest
import server as test_server
from conftest import wait_done

from qtdownloader.core.tuner import ConnTuner

MB = 1024 * 1024


def run(engine, url, **kw):
    t = time.monotonic()
    s = wait_done(engine, engine.call_sync(engine.add, url, **kw), 60)
    return s, time.monotonic() - t


def check(s, size):
    assert s["status"] == "completed", s["error"]
    with open(s["path"], "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == test_server.sha256_of(size)


def test_hung_connection_is_replaced(engine, srv):
    size = 8 * MB
    s, took = run(engine, f"{srv}/file/hang.bin?size={size}&rate=800&hang=1", connections=4)
    check(s, size)
    assert took < 15, took                      # trước đây phải chờ hết timeout 30 giây


def test_slow_tail_connection_is_replaced(engine, srv):
    size = 8 * MB
    s, took = run(engine, f"{srv}/file/lag.bin?size={size}&rate=1000&lag=1", connections=4)
    check(s, size)
    assert took < 11, took


def test_all_connections_quiet_is_not_fatal(engine, srv):
    """1 kết nối mà treo cũng tự nối lại rồi tải đúng."""
    size = 3 * MB
    engine.call_sync(engine.update_settings, {"max_connections": 2})
    s, took = run(engine, f"{srv}/file/hang2.bin?size={size}&rate=600&hang=1")
    check(s, size)
    assert took < 20, took


def test_browser_name_refused_then_honest_name(engine, srv):
    size = 2 * MB
    url = f"{srv}/file/ua.bin?size={size}&nochrome=1"
    test_server.STATS["refused"] = 0
    assert engine.call_sync(engine.probe_url, url)["size"] == size     # nút "Kiểm tra" trong hộp thoại
    check(run(engine, url, user_agent="Mozilla/5.0 Chrome/155.0")[0], size)
    assert test_server.STATS["refused"] == 1                           # lần sau nhớ, không thử tên Chrome nữa


def test_custom_user_agent_is_respected(engine, srv):
    engine.call_sync(engine.update_settings, {"user_agent": "Chrome tuỳ chỉnh".encode("ascii", "ignore").decode(),
                                              "max_retries": 0})
    s, _ = run(engine, f"{srv}/file/ua2.bin?size={MB}&nochrome=1")
    assert s["status"] == "error"


# ---------------------------------------------------------------- bộ dò số kết nối (mô phỏng, không mạng)
def simulate(rate_of, maximum=16, start=4, seconds=60, cap=lambda t: 99, noise=0.0):
    """rate_of(số kết nối, t) → byte/giây. Trả lịch sử (t, số kết nối đích)."""
    tn, t, got, opened, hist = ConnTuner(maximum, start, 0.0), 0.0, 0.0, 0, []
    k = 0
    while t < seconds:
        target = tn.update(t, int(got), opened, cap(t))
        opened += (target > opened) - (target < opened)
        k += 1
        got += rate_of(opened, t) * 0.12 * (1 + noise * (-1) ** (k // 7))
        t += 0.12
        hist.append((t, target))
    return hist


def share(hist, pred, after=0.0):
    late = [n for t, n in hist if t >= after]
    return sum(map(pred, late)) / len(late)


def test_tuner_grows_when_each_connection_is_limited():
    h = simulate(lambda n, t: n * 1e6)
    assert next(t for t, n in h if n == 16) < 6
    assert share(h, lambda n: n == 16, 6) == 1.0                       # không thử giảm khi biết thêm là nhanh hơn


@pytest.mark.parametrize("noise", [0.0, 0.05])
def test_tuner_does_not_grow_when_line_is_full(noise):
    h = simulate(lambda n, t: 10e6 if n else 0, noise=noise)
    assert share(h, lambda n: n <= 4, 5) > 0.85
    assert max(n for _, n in h) <= 8


def test_tuner_shrinks_after_false_start_and_grows_when_line_frees_up():
    # đang tăng tốc (slow start) lúc dò lần đầu → dễ tưởng nhiều kết nối là tốt; sau đó phải tự giảm
    h = simulate(lambda n, t: min(10e6, 2.5e6 * (1 + t)) if n else 0, start=4, seconds=60)
    assert h[-1][1] <= 4
    h = simulate(lambda n, t: min(n * 1e6, 3e6 if t < 20 else 50e6), seconds=120)
    assert h[-1][1] >= 8


def test_tuner_respects_server_cap():
    h = simulate(lambda n, t: n * 1e6, cap=lambda t: 99 if t < 1 else 3)
    assert max(n for t, n in h if t > 1.2) <= 3


def test_single_connection_download_does_not_teach_host_limit(engine, srv):
    check(run(engine, f"{srv}/file/one.bin?size={3 * MB}&rate=1000", connections=1)[0], 3 * MB)
    assert "127.0.0.1" not in engine.host_conns
