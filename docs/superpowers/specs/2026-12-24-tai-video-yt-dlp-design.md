# Thiết kế: tải video bằng yt-dlp (đợt 1)

## Mục đích

Bấm một nút ngay trên video YouTube/Facebook là tải được bằng QT Downloader, không phải dán link và không phải lo công
cụ lỗi thời. Phạm vi người dùng đã duyệt: **chỉ đợt 1**. aria2/torrent không nằm trong đợt này.

## Yêu cầu đã duyệt

- Rê chuột vào video YouTube/Facebook → hiện nút "Tải video" ở góc trên. Bấm → menu: Tốt nhất, 1080p, 720p, Chỉ âm
  thanh. **Chọn xong mới tải**; trước đó extension không gửi gì, app không phân tích gì.
- Video nằm trong danh sách như mục khác: tiến độ, tạm dừng, tải tiếp, hàng đợi, giới hạn tốc độ.
- Không gửi cookie theo mặc định. Trang đòi đăng nhập → app hỏi người dùng. Không hỗ trợ DRM.
- Công cụ tải khi dùng lần đầu; tự kiểm tra bản mới khi mở app và mỗi ngày; kiểm SHA-256, chạy thử rồi mới dùng;
  giữ bản cũ để quay về. Trang "Công cụ" trong Tuỳ chọn: xem phiên bản, cập nhật ngay, tắt tự động.
- Có bản yt-dlp mới thì **không** phải build lại app.

## Cách đã cân nhắc

| Cách | Đánh đổi | Kết quả |
|---|---|---|
| A. Tải công cụ khi dùng lần đầu, tự cập nhật | Bộ cài nhẹ; lần đầu tải ~70 MB (thêm ~93 MB nếu máy chưa có ffmpeg) | **Người dùng chọn** |
| B. Đóng gói sẵn | Dùng ngay nhưng bộ cài nặng, vẫn cần cơ chế cập nhật, kéo theo nghĩa vụ GPL khi phân phối lại | Bỏ |
| C. Nhúng mã yt-dlp vào app | Mỗi lần cập nhật phải build lại | Bỏ |

## Quyết định kỹ thuật (của người làm)

- **Công cụ**: `yt-dlp_win.zip` (không dùng `yt-dlp.exe` đơn: khởi động chậm gấp đôi và để lại thư mục `_MEI` trong
  TEMP mỗi lần bị dừng ngang), `deno-x86_64-pc-windows-msvc.zip`, `ffmpeg-master-latest-win64-gpl-shared.zip` của
  `yt-dlp/FFmpeg-Builds`. SHA-256 lấy từ trường `digest` của GitHub API; thiếu thì từ chối.
- **Mỗi phiên bản một thư mục** `<dữ liệu>\tools\<tên>\<phiên bản>\`; `tools\tools.json` ghi bản đang dùng và bản
  trước. Không ghi đè tệp đang chạy nên cập nhật được cả khi đang tải; lượt tải mới dùng bản mới.
- ffmpeg có sẵn (Tuỳ chọn hoặc PATH, kèm ffprobe) thì dùng luôn. ffmpeg tự tải chỉ làm mới khi cũ hơn 90 ngày vì kho
  đó build lại mỗi ngày.
- Chỉ tự kiểm tra công cụ **đã cài**. Người không dùng tính năng này không bị tải gì.
- Tải bằng chính yt-dlp (tiến trình con), không qua engine HTTP. Dừng = tắt cả cây tiến trình; tải tiếp = chạy lại, yt-dlp
  nối từ tệp `.part` trong thư mục tạm `<tệp>.tdytdl`. Xong mới chuyển tệp ra thư mục đích.
- Giới hạn tốc độ dùng `--limit-rate`; đổi giới hạn giữa chừng có hiệu lực ở lần tiếp tục sau. Giới hạn chung áp riêng
  cho từng video (không chia sẻ với các mục HTTP).
- yt-dlp báo cần đăng nhập → mục chuyển "Lỗi" với mã `login`; app hỏi "Dùng đăng nhập của trình duyệt?". Đồng ý →
  yt-dlp nhận cookie do **extension** gửi. Extension chỉ gửi cookie sau khi app yêu cầu.
- Cookie ghi ra tệp tạm trong thư mục tạm của mục tải, xoá khi yt-dlp thoát; không nằm trên dòng lệnh, không lưu vào CSDL.
- `/api/add-video` chỉ nhận trang YouTube/Facebook qua http(s). URL đặt sau `--` để không bị hiểu là tham số.

## Giới hạn chấp nhận

- YouTube/Facebook đổi giao diện làm hỏng nút → phải cập nhật extension.
- Video trong bảng tin Facebook: nút chỉ hoạt động khi tìm được link của bài; không tìm được thì báo mở video trước.
- Smart App Control có thể chặn yt-dlp/ffmpeg vì chưa ký số (Deno đã ký).
- Phát trực tiếp (live) và danh sách phát: không hỗ trợ.
