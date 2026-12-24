# Kế hoạch: tải video bằng yt-dlp (đợt 1)

**Mục tiêu:** nút "Tải video" trên YouTube/Facebook → app tải bằng yt-dlp tự cập nhật.
**Thiết kế:** [2026-12-24-tai-video-yt-dlp-design.md](../specs/2026-12-24-tai-video-yt-dlp-design.md)
**Cách làm:** làm trực tiếp trong một phiên, viết test trước cho phần có hành vi. Không commit khi người dùng chưa yêu cầu.

## Ràng buộc chung

- Không vượt DRM; không gửi cookie khi người dùng chưa đồng ý; cookie không nằm trên dòng lệnh, CSDL, nhật ký.
- Tệp chạy được chỉ dùng sau khi khớp SHA-256 và chạy thử `--version` thành công.
- UI chỉ gọi engine qua `engine.call(...)`/`snapshot`. Chuỗi hiển thị tiếng Việt có dấu.
- Test không ra Internet: API GitHub và yt-dlp đều giả lập.

## Tệp

| Tệp | Việc |
|---|---|
| `core/proc.py` (mới) | `KillJob`: job object Windows, đóng app/dừng mục là tắt cả cây tiến trình |
| `core/tools.py` (mới) | `ToolManager`: cài, cập nhật, quay về, trạng thái |
| `core/video.py` (mới) | `canonical_video_url`, `build_args`, `classify_error`, `YtdlTask` |
| `core/engine.py`, `models.py`, `settings.py`, `api_server.py` | loại mục `ytdl`, `add_video`, `video_login`, ba API |
| `ui/dialogs.py`, `ui/main_window.py` | trang "Công cụ", mở cửa sổ tiến trình |
| `extension/video_url.js`, `video.js` (mới), `background.js`, `options.*`, `manifest.json` | nút, menu, hỏi đăng nhập |
| `tests/test_tools.py`, `tests/test_video.py`, `tests/video_harness.mjs` (mới) | kiểm thử |

## Các bước

- [x] 1. `ToolManager.ensure(names)`, `update(name)`, `auto_update()`, `rollback(name)`, `exe(name)`, `snapshot()`.
  Test: cài mới; sai/thiếu SHA-256; chạy thử lỗi thì giữ bản cũ; cập nhật giữ một bản trước; quay về thì tự cập nhật bỏ
  qua bản lỗi; nhiều lượt gọi cùng lúc chỉ tải một lần.
- [x] 2. `YtdlTask` + `Engine.add_video(url, quality, title) -> id`. Test với yt-dlp giả: hoàn tất và đặt tên theo tiêu
  đề; tạm dừng rồi tải tiếp; lỗi cần đăng nhập; cookie bị xoá sau khi chạy; URL lạ bị từ chối.
- [x] 3. API `/api/add-video`, `/api/video-status`, `/api/video-login`; trang "Công cụ".
- [x] 4. Extension: nút, menu, hỏi đăng nhập. Test bằng Node: tìm URL, chỉ gửi khi bấm, cookie chỉ gửi khi đồng ý.
- [x] 5. Toàn bộ test; tải thật từ YouTube; thử nút trên Edge hồ sơ tạm; build `.exe` ra thư mục riêng và thử.
- [x] 6. CHANGELOG, CLAUDE.md, README, THIRD_PARTY_NOTICES.

## Dễ hỏng nhất

- Tiêu đề có ký tự cấm của Windows/emoji → tên tệp vẫn hợp lệ.
- Tắt app giữa chừng → không còn yt-dlp/ffmpeg chạy mồ côi; mở lại tải tiếp được.
- Mất mạng khi tải công cụ lần đầu → mục báo lỗi rõ, bấm Tiếp tục thì thử lại.
- Bấm hai lần cùng một video/chất lượng → không tạo hai mục.
- Video đang phát trực tiếp → báo không hỗ trợ, không treo.
