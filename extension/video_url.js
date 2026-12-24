// Tìm địa chỉ trang của một thẻ <video> trên YouTube/Facebook. Không gửi gì đi đâu; video.js gọi khi cần.
globalThis.QTDVideo = (() => {
  const YT_ID = /^[\w-]{11}$/;
  const FB_PATH = /^\/(?:[^/]+\/videos\/(?:[^/]+\/)?\d+|reel\/\d+|share\/[vr]\/[\w-]+)\/?$/;

  // Địa chỉ gọn của một video, "" nếu link không trỏ tới một video. App kiểm lại lần nữa (core/video.py).
  function canonical(href) {
    let u;
    try { u = new URL(href); } catch { return ""; }
    const parts = u.pathname.split("/").filter(Boolean);
    if (/(^|\.)youtube\.com$/.test(u.hostname)) {
      const id = parts[0] === "watch" ? u.searchParams.get("v") : /^(shorts|live|embed)$/.test(parts[0]) ? parts[1] : "";
      return YT_ID.test(id || "") ? "https://www.youtube.com/watch?v=" + id : "";
    }
    if (/(^|\.)facebook\.com$/.test(u.hostname)) {
      const v = u.searchParams.get("v") || "";
      if ((parts[0] === "watch" || parts[0] === "video.php") && /^\d+$/.test(v)) return "https://www.facebook.com/watch/?v=" + v;
      return FB_PATH.test(u.pathname) ? "https://www.facebook.com" + u.pathname : "";
    }
    return "";
  }

  // Trình phát chính của trang thì lấy địa chỉ trang; video trong bảng tin/xem trước thì lấy link của chính bài đó.
  function find(video, pageUrl) {
    const page = canonical(pageUrl);
    if (page && (video.closest("#movie_player, #shorts-player") || /facebook\.com\/reel\//.test(page))) return page;
    const tagged = video.closest("[data-video-id]");
    const id = tagged && tagged.getAttribute("data-video-id");
    if (/facebook\.com/.test(pageUrl) && /^\d+$/.test(id || "")) return "https://www.facebook.com/watch/?v=" + id;
    for (let el = video.parentElement, n = 0; el && n < 25; el = el.parentElement, n++) {
      if (el.querySelectorAll("video").length > 1) break;      // đã ra ngoài bài đăng
      const found = new Set([...el.querySelectorAll("a[href]")].map((a) => canonical(a.href)).filter(Boolean));
      if (found.size === 1) return [...found][0];
      if (found.size > 1) break;                               // không chắc link nào là của video này
    }
    return page;
  }

  return { canonical, find };
})();
