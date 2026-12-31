# Lịch sử thay đổi

Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/); phiên bản theo [SemVer](https://semver.org/lang/vi/).
Mỗi lần làm việc, Agent thêm mục mới **ở trên cùng** (ngày, việc đã làm, lỗi gặp phải, việc còn dở).

## [Chưa phát hành]

### Việc còn dở / ưu tiên kế tiếp
- Người dùng nộp đơn tại signpath.org/apply, cấu hình SignPath + biến/secret của repo (`.signpath/README.md`).
- Kiểm thử với nhiều máy chủ thật hơn (mới có GitHub, Hetzner, YouTube, Facebook). Chưa đo được lợi ích đa kết nối với máy
  chủ xa vì Hetzner/OVH giới hạn số yêu cầu.
- Trần tốc độ khoảng 90 MB/s (một nhân CPU, httpx + asyncio); thử nghiệm nhiều luồng + `ssl` đạt 625–772 MB/s. Chỉ có
  ích với mạng trên ~700 Mbps.
- Token ghép đôi cho API `127.0.0.1:41888`.
- Bấm thử menu chuột phải thật trên Chrome/Edge/Cốc Cốc khi app tắt (chưa tự động hoá được: CDP không bấm được menu
  ngữ cảnh, công cụ điều khiển màn hình chỉ được xem trình duyệt).
- CI GitHub Actions chạy test cho mọi PR; xin chứng thư ký mã cho dự án nguồn mở (SignPath Foundation / Certum).
- Bật "Private vulnerability reporting" trên GitHub (SECURITY.md hướng người báo lỗ hổng tới đó).

## [1.2.1] — 2026-12-31

Sửa lỗi không tải được video YouTube/Facebook trên máy có tệp wrapper `ffmpeg.cmd`/`.bat` trong `PATH`.

### Sửa
- **Tải video trên máy có wrapper `ffmpeg.cmd`/`.bat` trong PATH**: `system_ffmpeg()` trước đây dùng `shutil.which("ffmpeg")`
  nên nhận nhầm `ffmpeg.cmd` (như shim trong `~/.local/bin`) làm bản `ffmpeg` hợp lệ và không tải `ffmpeg.exe` riêng,
  trong khi `yt-dlp --ffmpeg-location` trên Windows chỉ nhận `ffmpeg.exe`/`ffprobe.exe` → tải xong 2 luồng nhưng không
  ghép được. Giờ trên Windows chỉ nhận `ffmpeg.exe` + `ffprobe.exe` thật và duyệt hết `PATH`; nếu không có thì tự tải
  bản `ffmpeg.exe` riêng.
- **Thông báo lỗi tải video chính xác hơn**: phân biệt trường hợp `yt-dlp` thiếu `ffmpeg` / không tạo được tệp kết quả
  với trường hợp bỏ qua livestream thay vì luôn báo nhầm *"Video đang hoặc sắp phát trực tiếp — chưa hỗ trợ"*.

## [1.2.0] — 2026-12-24

Tải video YouTube/Facebook ngay trên trang, công cụ tự cập nhật, bộ tăng tốc thông minh hơn.

> Dùng extension thì cần **tải lại extension** (trang quản lý tiện ích → nút tải lại) để có nút "Tải video".

### Thêm
- **Nút "Tải video" trên YouTube và Facebook**: rê chuột vào video, chọn Tốt nhất / 1080p / 720p / Chỉ âm thanh rồi mới tải.
  Có tiến độ, tạm dừng, tải tiếp kể cả sau khi mở lại app. Trang đòi đăng nhập thì nút hỏi trước; chỉ khi đồng ý
  extension mới gửi cookie, và app không lưu cookie vào danh sách tải. Không tải nội dung có DRM. Hãy tôn trọng bản
  quyền và điều khoản của trang.
- **Công cụ tự cập nhật** ([yt-dlp](https://github.com/yt-dlp/yt-dlp), Deno, ffmpeg): tải khi dùng lần đầu, kiểm SHA-256
  và chạy thử rồi mới dùng, tự kiểm tra bản mới mỗi ngày, quay về được bản trước. Xem ở **Tuỳ chọn → Công cụ**.

### Thay đổi
- **Thay kết nối bị treo hoặc quá chậm**: trước đây một kết nối im lặng làm cả tệp chờ hết 30 giây.
- **Tự dò số kết nối** (tắt được ở **Tuỳ chọn → Kết nối**): số đã đặt là mức tối đa; app bắt đầu với 4 và chỉ mở thêm khi
  tốc độ thật sự tăng. Tệp lớn đầu tiên từ máy chủ giới hạn theo kết nối có thể chậm hơn 1–2 giây vì phải dò.
- **Thử lại bằng tên thật** `QTDownloader` khi máy chủ từ chối app vì tự xưng là trình duyệt (vd Hetzner).

### Sửa
- Đoạn bị huỷ khi chưa ghi xong xuống đĩa thì tải lại phần chưa ghi.

### Giới hạn đã biết
- Chưa thử: bảng tin Facebook khi đã đăng nhập, tải bằng tài khoản thật, nút trên Chrome/Cốc Cốc. Chưa hỗ trợ video đang
  phát trực tiếp và danh sách phát.
- yt-dlp và ffmpeg chưa ký số nên máy bật Smart App Control có thể chặn.

### Hạ tầng
- **Chuẩn bị ký số miễn phí qua SignPath Foundation** (Windows 11 bật Smart App Control chặn hẳn bộ cài chưa ký,
  không có nút "Run anyway"): `.signpath/` (2 artifact configuration: `app` ký `QTDownloader.exe` trước khi đóng gói,
  `installer` ký bộ cài; hướng dẫn cấu hình), workflow phát hành có bước ký tự bật khi repo có biến
  `SIGNPATH_ORGANIZATION_ID` (+ `SIGNPATH_PROJECT_SLUG`, `SIGNPATH_SIGNING_POLICY_SLUG`, secret `SIGNPATH_API_TOKEN`),
  kiểm chữ ký trước khi xuất bản, ghi lại `SHA256SUMS.txt` sau khi ký (`package_release.py --sums-only`), chế độ chạy
  thử không xuất bản (`publish`), liệt kê tệp chương trình chưa ký trong gói. `docs/CODE_SIGNING.md` (chính sách ký
  số, vai trò, quyền riêng tư — song ngữ), mục README, `.github/CODEOWNERS`. README/ghi chú phát hành nói đúng về
  Smart App Control thay cho "More info → Run anyway".

## [1.1.0] — 2026-10-25

Đổi tên **TDownload → QT Downloader**, có bộ cài Windows và tự cập nhật như QT PDF Pro.

### Thay đổi
- **Đổi tên ứng dụng** thành **QT Downloader** ở mọi chỗ người dùng thấy (cửa sổ, khay, hộp thoại, extension).
  Tên kỹ thuật `QTDownloader`: `QTDownloader.exe`, gói Python `qtdownloader` (`python -m qtdownloader`), thư mục dữ
  liệu `%LOCALAPPDATA%\QTDownloader` (`qtdownloader.db`, `logs\qtdownloader.log`), biến `QTDOWNLOADER_DATA`
  (vẫn nhận `TDOWNLOAD_DATA`), giao thức `qtdownloader://`, mục khởi động cùng Windows `QTDownloader`, thư mục tải mặc
  định `Downloads\QTDownloader` cho người dùng mới. Repo GitHub: `quangthoai1985/QTDownloader` (`GITHUB_REPO`).
- **Chuyển dữ liệu của bản cũ** (`core/settings.py: resolve_data_dir`): lần đầu mở, `%LOCALAPPDATA%\TDownload` được
  đổi tên thành `%LOCALAPPDATA%\QTDownloader` (kèm `tdownload.db` + `-wal`/`-shm` → `qtdownloader.db`). Không đổi tên
  được (bản cũ đang mở) thì dùng tạm thư mục cũ, lần mở sau thử lại; không bao giờ ghi đè thư mục mới đã có.
- **Gỡ khoá registry của bản cũ** khi mở app (`integration.remove_legacy`): `HKCU\Software\Classes\tdownload` và mục
  Run `TDownload` (trỏ tới exe cũ — để lại thì Windows mở cả bản cũ). Tuỳ chọn đang bật thì ghi lại dưới tên mới.
  Link `tdownload://` vẫn được app nhận. **Extension phải cập nhật** (tải gói extension mới, "Tải lại") để dùng
  `qtdownloader://`; extension cũ vẫn gửi link được khi app đang chạy.

### Thêm
- **Bộ cài Inno Setup 6** (`installer.iss` + `installer/Vietnamese.isl`, UTF-8 BOM + CRLF) →
  `release\QTDownloader-<ver>-setup.exe`: cài theo người dùng **không cần UAC** vào
  `%LOCALAPPDATA%\Programs\QT Downloader`, lối tắt Start (+ màn hình nền tuỳ chọn), trang giấy phép MIT, kèm
  `LICENSE.txt`/`THIRD_PARTY_NOTICES.md`/`licenses\`, App Paths (Win+R `QTDownloader`), `AppMutex` để nhận ra app
  đang mở (app tạo mutex `QTDownloader.AppMutex`), **đăng ký gỡ cài đặt với Windows** (Cài đặt › Ứng dụng). Trình
  gỡ cài đặt xoá giao thức + mục khởi động (tên mới và cũ), hỏi có xoá dữ liệu không (gỡ im lặng thì giữ; tệp đã tải
  không bị đụng). `AppId` = `INNO_APP_ID` trong `qtdownloader/__init__.py` — **không bao giờ đổi**.
- `tools/package_release.py` biên dịch bộ cài bằng ISCC (`--no-installer` để bỏ qua), thêm bản sao
  `TDownload-<ver>-win64.zip` cho bản ≤ 1.0.3 (chỉ nhận tên này), `SHA256SUMS.txt` liệt kê mọi tệp.
- **Tự kiểm tra & cập nhật như QT PDF Pro**:
  - hỏi GitHub **mỗi lần mở app** (~1 giây sau khi cửa sổ hiện, `Engine.startup_update` gọi từ `ui/app.py`; test/CLI
    không gọi) và 1 lần/ngày nếu app chạy liên tục dưới khay;
  - có bản mới → báo ngay (thông báo khay + nút trên thanh trạng thái), không bật hộp thoại;
  - bản đã cài (`updater.is_installed()` = cạnh exe có `unins000.exe`) → **tải ngầm** bộ cài về
    `%LOCALAPPDATA%\QTDownloader\updates\` (`updater.download_verified`: bắt buộc khớp SHA-256, sai/huỷ thì xoá),
    không hiện trong danh sách tải; xong → nút **Khởi động lại để cập nhật lên x.y.z** (app thoát, chạy bộ cài
    `/SILENT /LAUNCHAPP`, cài xong tự mở lại); không bấm thì **cài im lặng khi thoát app** (`/VERYSILENT`, không mở
    lại; không cài khi lịch hẹn tắt máy);
  - mở bản mới lần đầu → "Đã cập nhật QT Downloader từ x lên y"; bộ cài đã dùng được dọn;
  - bản giải nén (zip) chỉ được báo, nút "Tải bản mới" tải gói zip như trước;
  - tuỳ chọn mới **Tự tải ngầm bản mới…** (`auto_download_updates`, mặc định bật).
- Workflow **Phát hành** (`.github/workflows/release.yml`): đẩy tag `vX.Y.Z` → build, test, đóng gói, cài/gỡ thử
  bộ cài trên Windows rồi tạo GitHub Release kèm mọi tệp và ghi chú lấy từ CHANGELOG.
- Test mới: `tests/test_installer.py` (đối chiếu `installer.iss` với mã), `tests/test_rename_migration.py`, thêm kịch
  bản tải ngầm / sai SHA-256 / gói tên cũ trong `tests/test_updater.py`, gỡ khoá cũ trong `tests/test_integration.py`.

### Việc còn dở
- Bản phát hành được build bằng GitHub Actions (`.github/workflows/release.yml`, máy Windows): chạy test, `build.bat`,
  `tools/package_release.py`, cài thử im lặng → chạy app đã cài (kiểm `/api/ping`) → gỡ im lặng, rồi mới tạo Release.
  Chưa thử trên máy người dùng thật: cập nhật từ 1.0.3 lên 1.1.0 (chuyển dữ liệu, extension cũ).
- Đổi tên repo trên GitHub (Settings → Repository name → `QTDownloader`); GitHub tự chuyển hướng tên cũ nên bản
  ≤ 1.0.3 vẫn thấy bản phát hành mới.

## [1.0.3] — 2026-10-19

### Sửa lỗi
- Extension: app đang chạy (kể cả dưới khay) mà trình duyệt **vẫn hiện hộp thoại/khung tải xuống** song song với hộp
  thoại của TDownload. Nguyên nhân: bắt ở `downloads.onCreated` — sự kiện này chạy song song với giao diện tải của
  trình duyệt nên luôn huỷ muộn. Nay bắt ở `downloads.onDeterminingFilename`: trình duyệt tạm giữ lượt tải tới khi
  extension gọi `suggest()`; nhận thì huỷ ngay tại đó (không gọi `suggest`) nên trình duyệt không hiện gì, không nhận
  thì `suggest()` để trình duyệt tải bình thường. Trình duyệt không có API này thì vẫn dùng `onCreated`.
  `tests/ext_harness.mjs` thêm kịch bản 6–7.

## [1.0.2] — 2026-10-19

Bản phát hành mã nguồn mở đầu tiên.

### Thay đổi
- **Phát hành mã nguồn mở theo giấy phép MIT** — ai cũng có thể dùng, sửa và đóng góp. Thêm `LICENSE`,
  `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, mẫu issue/PR trong `.github/`.
- `THIRD_PARTY_NOTICES.md` + thư mục `licenses/` (Qt/PySide6 LGPL-3.0, Python PSF, httpx, h2, certifi MPL-2.0…);
  `tools/package_release.py` đóng chúng vào cả hai gói zip. Test `tests/test_release_files.py` kiểm các tệp này và
  chặn đưa tư liệu dịch ngược phần mềm khác vào repo.
- `build.bat` bỏ các gói không dùng mà PyInstaller kéo theo (click, rich, pygments, markdown-it, colorama, zstandard,
  pywin32) → gói nhỏ hơn, ít giấy phép phải kèm.
- Hộp thoại Giới thiệu ghi giấy phép MIT và link repo.

## [1.0.1] — 2026-10-19

Extension dùng được khi ứng dụng chưa chạy.

### Thêm
- Menu chuột phải "Tải bằng TDownload" (và nút "Tải" video trên popup): app tắt → mở tab tạm `launch.html`, trang
  này điều hướng tới `tdownload://open?minimized=1`; chờ API lên (10 giây; 15 giây nếu app từng báo đã bật giao thức)
  rồi gửi link. Không được thì `chrome.downloads.download` cho trình duyệt tải, kèm huy hiệu "!", tiêu đề nút và
  thông báo hệ thống nêu lý do. Luồng HLS và "tải tất cả liên kết" không có đường lui → chỉ báo lỗi.
- Điều hướng từ trang của extension (thay vì `tabs.create` thẳng tới `tdownload://`) để hộp thoại của trình duyệt có ô
  **"Luôn cho phép"** — tích một lần, lần sau app tự mở không hỏi.
- `/api/ping` trả thêm `protocol`; extension nhớ vào `storage.local` → app báo chưa bật giao thức thì rơi về trình
  duyệt ngay, không chờ.
- Popup khi app tắt: nút **Mở TDownload** + một dòng hướng dẫn. Tuỳ chọn extension mới "Tự mở TDownload khi app chưa
  chạy" (mặc định bật). Thêm quyền `notifications`.
- App: tuỳ chọn **Cho phép trình duyệt mở TDownload** (Tuỳ chọn → Trình duyệt) đăng ký
  `HKCU\Software\Classes\tdownload`, bỏ chọn thì gỡ; **Khởi động cùng Windows (thu nhỏ xuống khay)**
  (Tuỳ chọn → Chung) ghi `HKCU\...\CurrentVersion\Run` với `--minimized`. Cả hai mặc định tắt; khi mở app, tuỳ chọn
  đang bật mà đường dẫn app đã đổi thì ghi lại. Chạy từ mã nguồn: lệnh là `pythonw "<repo>\run_tdownload.py"`
  (đường dẫn tuyệt đối vì trình duyệt chạy lệnh ở thư mục bất kỳ).
- `ui/app.py` nhận `tdownload://open[?minimized=1]` và `tdownload://add?url=…&referer=…&filename=…` (chỉ nhận
  http/https, luôn hiện hộp thoại xác nhận; chịu được dạng `tdownload://open/?…` mà Windows truyền vào); chuyển sang
  phiên bản đang chạy kèm cờ có hiện cửa sổ hay không.
- Test: `tests/test_integration.py` (phân tích URL, đăng ký/gỡ trên khoá tạm `HKCU\Software\TDownloadTest`, giữ link
  tới khi UI sẵn sàng) và `tests/ext_harness.mjs` (chạy `background.js` thật với API `chrome` giả: 5 kịch bản).

### Sửa
- Link extension gửi ngay lúc app vừa khởi động bị **mất** (API mở trước khi cửa sổ nối sự kiện; khi bật "Hiện hộp
  thoại xác nhận" sự kiện `browser_add` rơi vào khoảng trống). Engine giữ sự kiện tới khi giao diện gọi
  `ui_ready()`.
- Extension có thể lặp vô hạn "gửi app → lỗi → trình duyệt tải → bắt lại → gửi app…" khi app trả lời ping nhưng
  `/api/add` lỗi. Link cố ý giao lại cho trình duyệt giờ được ghi nhớ để `downloads.onCreated` bỏ qua.

### Đã kiểm thử
- Edge 155 hồ sơ tạm, app tắt, giao thức **chưa đăng ký**: tab tạm đứng suốt thời gian chờ (Edge không hiện hộp
  thoại nào), đóng lại, trình duyệt nhận tải, có thông báo; popup hiện nút "Mở TDownload".
- Giao thức **đăng ký thật** (tạm thời, trỏ vào bản mã nguồn với dữ liệu tạm; đã gỡ sau khi thử): `Start-Process
  tdownload://…` mở app xuống khay, chuyển `add`/`open` sang phiên bản đang chạy. Trên Edge: hộp thoại "This site is
  trying to open TDownload" (Open/Cancel, kèm ô "Always allow chrome-extension://…"); không bấm thì sau 15 giây rơi
  về trình duyệt tải. Có "luôn cho phép": bấm → app tự mở → hộp thoại thêm link hiện đúng tên tệp tiếng Việt sau
  ~2,5 giây (từ mã nguồn).

### Thay đổi
- Repo chuyển sang **công khai** để tính năng báo bản mới hoạt động; đã kiểm với GitHub thật (không đăng nhập đọc
  được Release `v1.0.0`, SHA-256 của gói khớp).

## [1.0.0] — 2026-10-19

Phiên bản đầu tiên, làm trong một phiên với Claude Code.

### Thiết kế
- Viết tài liệu thiết kế engine [docs/THIET_KE.md](docs/THIET_KE.md): vì sao đa kết nối nhanh hơn, chia
  đoạn động, tải tiếp, lớp mạng, tích hợp trình duyệt, HLS.
- Chọn công nghệ Python + PySide6 + httpx vì máy phát triển không có .NET/Rust.

### Thêm — engine (`tdownload/core/`)
- Chia đoạn động: kết nối xong lấy nửa sau đoạn còn lại lớn nhất, tái dùng keep-alive.
- Cửa sổ yêu cầu thích nghi (~4 giây tải, 512 KB–64 MB); cắt đoạn sau cửa sổ đang bay để không huỷ kết nối.
- Ngưỡng chia đoạn động theo tốc độ đo được (tối thiểu 128 KB) để phần cuối tệp không dồn cho 1 kết nối.
- Mở dần kết nối (0,12 s/cái); AIMD theo host khi gặp 429/503/từ chối kết nối/403 ở kết nối phụ; nhớ giới hạn
  theo host, 30 giây sau thử tăng lại.
- Probe bằng `GET Range: bytes=0-0`; đọc `Content-Disposition` (cả `filename*` UTF-8); kiểm `Content-Range` từng
  phản hồi; `If-Range` với ETag mạnh / Last-Modified; tệp trên server đổi → tải lại từ đầu, không trộn dữ liệu.
- Server không hỗ trợ Range / không có `Content-Length` → chế độ 1 kết nối (đứt thì tải lại từ đầu).
- Ghi thẳng vào tệp sparse đã đặt trước kích thước (`.tdpart`), không cần bước ghép phần.
- Checkpoint 3 giây (chụp vị trí → fsync → lưu SQLite); tự tải tiếp khi mở lại app.
- Tải đồng thời từ nhiều mirror (mirror khác kích thước bị loại).
- Giới hạn tốc độ token bucket: toàn cục + riêng từng tệp, đổi được khi đang tải.
- Hàng đợi (số tệp đồng thời, thứ tự), lịch hẹn giờ bắt đầu/dừng theo ngày trong tuần, hành động khi xong.
- Kiểm checksum (`sha256:`/`md5:`…), tự tìm tệp `.sha256` cạnh link.
- Mark-of-the-Web (`Zone.Identifier`) cho tệp tải xong.
- Kiểm dung lượng ổ trước khi tải; cảnh báo server trả `text/html`.
- HLS: chọn biến thể, tải song song segment, ghép `.ts`/`.mp4` (fMP4), remux bằng ffmpeg nếu có; từ chối luồng mã
  hoá và luồng live.
- API cục bộ `127.0.0.1:41888` (`/api/ping`, `/api/add`, `/api/add-batch`) kiểm Host/Origin/CORS.
- CLI `python -m tdownload.cli`.

### Thêm — giao diện (`tdownload/ui/`)
- Cửa sổ chính kiểu IDM: thanh công cụ, cây phân loại (Tệp nén/Tài liệu/Âm nhạc/Chương trình/Video/Khác, Chưa
  xong, Đã xong, Hàng đợi), bảng có thanh tiến trình, ô tìm kiếm, thanh trạng thái (tốc độ, giới hạn nhanh).
- Hộp thoại: Thêm URL (tự kiểm tra máy chủ, chọn chất lượng HLS, nâng cao: referer/cookie/mirror/checksum/giới
  hạn), Tải hàng loạt (mẫu `[001-100]`, lọc theo đuôi), Tuỳ chọn, Lịch hẹn, Thuộc tính + Cập nhật địa chỉ tải,
  Tải xong, Đếm ngược tắt máy.
- Cửa sổ tiến trình: thanh phân đoạn tô màu theo kết nối, bảng kết nối, đồ thị tốc độ, giới hạn tốc độ riêng.
- Khay hệ thống, theo dõi clipboard, kéo-thả link, dán nhiều link, nhập `.txt`/`.ef2` của IDM, xuất danh sách.
- Chỉ chạy 1 phiên bản; mở lần 2 kèm URL thì chuyển sang phiên bản đang chạy.
- Bộ icon SVG tự vẽ, đổi màu theo sáng/tối.

### Thêm — extension (`extension/`, Manifest V3)
- Tự chuyển tải xuống sang TDownload theo đuôi tệp/MIME, kích thước tối thiểu, danh sách trang loại trừ; app không
  chạy thì để trình duyệt tự tải.
- Menu chuột phải: tải link/ảnh/video, tải liên kết đã chọn, tải tất cả liên kết trên trang.
- Dò HLS/DASH/video trên tab, hiện trong popup kèm nút tải; huy hiệu số lượng.
- Trang tuỳ chọn: cổng, đuôi tệp, kích thước tối thiểu, trang loại trừ.

### Thêm — phiên bản & cập nhật
- `tdownload/__init__.py` (`__version__`, `GITHUB_REPO`) là nguồn duy nhất của số phiên bản; test bắt lệch với
  `extension/manifest.json` và CHANGELOG.
- `TDownload.exe` có tài nguyên phiên bản Windows (Properties → Details) sinh từ `__version__`
  (`tools/make_version_file.py`).
- Phát hiện bản mới qua GitHub Releases (`core/updater.py`): tự kiểm tra 1 lần/ngày (chỉ khi có giao diện, sau
  khởi động 20 giây), menu Trợ giúp → Kiểm tra bản mới…, hộp thoại hiện ghi chú phát hành, nút "Có bản x.y.z" trên
  thanh trạng thái, thông báo khay; "Tải bản mới" tải gói `TDownload-x.y.z-win64.zip` bằng chính TDownload và kiểm
  SHA-256 theo `SHA256SUMS.txt` của Release; "Bỏ qua bản này"; tuỳ chọn tắt. Địa chỉ API đổi được bằng biến
  `TDOWNLOAD_UPDATE_URL`.
- `tools/package_release.py` tạo `release/` gồm zip app, zip extension, `SHA256SUMS.txt`.

### Thêm — kiểm thử & đóng gói
- `tests/server.py`: máy chủ mô phỏng giới hạn tốc độ/kết nối, rớt kết nối, không Range, không độ dài, Range ngắn,
  tệp thay đổi, chuyển hướng, HLS.
- 32 test pytest (segments, đa kết nối nhanh hơn, resume sau khi tắt engine, rớt 35% kết nối, 503, giới hạn tốc độ,
  mirror, checksum, HLS, hàng đợi, luật Origin của API, Mark-of-the-Web, đồng bộ phiên bản, kiểm tra cập nhật với
  GitHub Releases giả lập).
- `build.bat` (PyInstaller) → `dist\TDownload\TDownload.exe` ~90 MB; `tools/make_icons.py`.
- Tài liệu: README, [docs/DE_XUAT_TINH_NANG.md](docs/DE_XUAT_TINH_NANG.md), CLAUDE.md.

### Đã kiểm chứng
- Server giới hạn 1 MB/s mỗi kết nối, tệp 20 MB: 1 kết nối 20,0 s → 8 kết nối 4,5 s; SHA-256 khớp.
- Edge 155 (hồ sơ tạm): extension bắt link và huỷ tải của trình duyệt, TDownload tải với UA của Edge, hash khớp;
  dò được HLS; "Tải tất cả liên kết" qua popup gửi đúng 2 link, bỏ `mailto:`.
- Bản `.exe`: API trả lời, Origin lạ bị chặn 403, link qua API tải về đúng thư mục phân loại, có `Zone.Identifier`.

### Sửa trong quá trình phát triển
- Trùng tên `Engine.start()` (khởi động) với tiếp tục tải → đổi thành `Engine.resume()`.
- Cờ `_stop` dùng chung khiến không chuyển được sang 1 kết nối → thuộc tính `halted`.
- Tạm dừng lúc đang probe xoá mất tiến độ đã lưu → cờ `_probed`.
- Đa kết nối chậm ở tệp nhỏ → ngưỡng chia động, mở kết nối nhanh hơn, cửa sổ đầu nhỏ hơn.
- Tải hàng loạt dùng cookie của trang cho mọi link (có thể gửi sang host khác) → cookie theo từng link.
- Console cp1252 làm crash khi in tiếng Việt → ép UTF-8.
- `.bat` UTF-8 + LF làm `cmd.exe` đọc sai → ASCII + CRLF.
- `settings.json` có BOM bị bỏ qua → đọc `utf-8-sig`.
- Nút chuẩn của Qt hiện tiếng Anh, `&` trong tên tab mất → `vi_buttons()`/`ask()`, `&&`.
- Bản build 151 MB → loại numpy/PIL/opengl32sw → ~90 MB.
- Test đọc snapshot trước khi kịp cập nhật → dùng `.get()`.
- Test "server giới hạn 2 kết nối" dùng tệp 4 MB nên engine không bao giờ mở kết nối thứ 3 (ngưỡng chia 1 MB) →
  test chỉ qua nhờ may về thời gian; đổi sang tệp 12 MB.
- Chế độ "chỉ 1 phiên bản" dùng chung tên cho mọi thư mục dữ liệu → bản chạy thử với `TDOWNLOAD_DATA` đánh thức
  app đang dùng; nay tên gắn với thư mục dữ liệu.
