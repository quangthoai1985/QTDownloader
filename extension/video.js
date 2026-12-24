// Nút "Tải video" ở góc trên video YouTube/Facebook. Chỉ gửi yêu cầu khi người dùng chọn chất lượng.
(async () => {
  const { videoButton } = await chrome.storage.sync.get({ videoButton: true });
  if (!videoButton) return;

  const QUALITIES = [["best", "Tốt nhất"], ["1080", "1080p"], ["720", "720p"], ["audio", "Chỉ âm thanh"]];
  const MIN_W = 200, MIN_H = 120;
  const CSS = `
    :host { all: initial; }
    .box { position: fixed; z-index: 2147483647; font: 500 13px/1.4 "Segoe UI", system-ui, sans-serif; color: #fff; }
    .box[hidden], .panel[hidden] { display: none; }
    button { font: inherit; color: inherit; border: 0; cursor: pointer; }
    button:focus-visible { outline: 2px solid #fff; outline-offset: 1px; }
    .main { display: block; margin-left: auto; padding: 7px 12px; border-radius: 8px; background: #2563eb;
            box-shadow: 0 1px 6px rgba(0,0,0,.45); }
    .main:hover { background: #1d4ed8; }
    .panel { margin-top: 6px; width: 220px; padding: 6px; border-radius: 10px; background: #1f2430;
             box-shadow: 0 4px 18px rgba(0,0,0,.5); box-sizing: border-box; }
    .panel button { display: block; width: 100%; padding: 8px 10px; border-radius: 6px; background: transparent; text-align: left; }
    .panel button:hover { background: #374151; }
    .panel p { margin: 6px 10px; font-weight: 400; overflow-wrap: anywhere; }`;

  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "closed" });       // trang không với tới nút
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(CSS);
  root.adoptedStyleSheets = [sheet];
  const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text || "" });
  const box = el("div", "box");
  const main = el("button", "main", "⬇ Tải video");
  const panel = el("div", "panel");
  box.append(main, panel);
  root.append(box);
  box.hidden = panel.hidden = true;

  let current = null;       // video đang rê chuột
  let hideTimer = 0;
  let run = 0;              // mỗi lần mở bảng/đổi video tăng 1 → vòng hỏi trạng thái cũ tự dừng

  // Chỉ nhận thao tác thật của người dùng; không để trang nhận được cú bấm (dừng phát, mở bài…)
  const onClick = (btn, fn) => btn.addEventListener("click", (e) => { if (e.isTrusted) fn(); });
  for (const t of ["click", "dblclick", "mousedown", "mouseup", "pointerdown", "pointerup", "keydown", "keyup"]) {
    box.addEventListener(t, (e) => e.stopPropagation());
  }

  const send = async (msg) => {
    try {
      return (await chrome.runtime.sendMessage(msg)) || { ok: false, error: "Extension không phản hồi" };
    } catch {
      return { ok: false, error: "Extension vừa được cập nhật — hãy tải lại trang" };
    }
  };

  function show(text, buttons = []) {
    panel.replaceChildren(...(text ? [el("p", "", text)] : []), ...buttons.map(([label, fn]) => {
      const b = el("button", "", label);
      onClick(b, fn);
      return b;
    }));
    panel.hidden = false;
  }

  function close() {
    run++;
    panel.hidden = true;
  }

  function menu() {
    const url = current ? QTDVideo.find(current, location.href) : "";
    run++;
    if (!url) return show("Chưa xác định được video này. Hãy mở riêng video rồi bấm lại.");
    show("", QUALITIES.map(([q, label]) => [label, () => start(url, q)]));
  }

  async function start(url, quality) {
    const me = ++run;
    show("Đang gửi sang QT Downloader…");
    const title = document.title.replace(/^\(\d+\+?\)\s*/, "").replace(/\s*[-|]\s*(YouTube|Facebook)$/i, "");
    const r = await send({ type: "videoAdd", url, quality, title });
    if (me !== run) return;
    if (!r.ok) return show(r.error);
    show("Đã thêm vào QT Downloader ✓");
    await watch(r.id, me);
  }

  // Chờ app báo đã bắt đầu tải; nếu trang đòi đăng nhập thì hỏi người dùng tại đây.
  async function watch(id, me) {
    for (let i = 0; i < 300 && me === run; i++) {
      await new Promise((ok) => setTimeout(ok, 2000));
      const s = await send({ type: "videoStatus", id });
      if (me !== run) return;
      if (!s.ok) return;
      if (s.needLogin) {
        box.hidden = false;
        return show("Video này cần đăng nhập. Gửi cookie đăng nhập của trang này sang QT Downloader trên máy bạn để tải?", [
          ["Dùng đăng nhập của tôi", () => login(id)],
          ["Không", close],
        ]);
      }
      if (s.status === "error") return show(s.error);
      if (!["connecting", "queued"].includes(s.status)) {
        setTimeout(() => { if (me === run) close(); }, 1500);
        return;
      }
    }
  }

  async function login(id) {
    const me = ++run;
    show("Đang gửi đăng nhập…");
    const r = await send({ type: "videoLogin", id });
    if (me !== run) return;
    if (!r.ok) return show(r.error);
    show("Đang tải lại bằng đăng nhập của bạn…");
    await watch(id, me);
  }

  onClick(main, () => (panel.hidden ? menu() : close()));

  // YouTube đẩy thẻ <video> ra ngoài khung khi chưa phát → lấy khung trình phát làm mốc
  const rectOf = (v) => (v.closest("#movie_player, #shorts-player") || v).getBoundingClientRect();

  function place() {
    if (!current) return;
    const r = rectOf(current);
    const gone = !current.isConnected || r.width < MIN_W || r.height < MIN_H || r.bottom < 60 || r.top > innerHeight - 40;
    if (gone) {
      if (panel.hidden) { box.hidden = true; current = null; }
      return;
    }
    const parent = document.fullscreenElement && document.fullscreenElement.tagName !== "VIDEO"
      ? document.fullscreenElement : document.documentElement;
    if (host.parentNode !== parent) parent.append(host);
    box.style.top = Math.max(r.top, 0) + 12 + "px";
    box.style.right = Math.max(document.documentElement.clientWidth - r.right, 0) + 12 + "px";
  }

  function hover(x, y) {
    const inside = [...document.querySelectorAll("video")].filter((v) => {
      const r = rectOf(v);
      return r.width >= MIN_W && r.height >= MIN_H && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom
        && getComputedStyle(v).visibility !== "hidden";
    });
    const video = inside.find((v) => !v.paused) || inside[0];
    clearTimeout(hideTimer);
    if (video) {
      if (video !== current && !panel.hidden) return;        // đang chọn dở cho video khác
      current = video;
      box.hidden = false;
      place();
    }
    if (panel.hidden) hideTimer = setTimeout(() => { if (panel.hidden) box.hidden = true; }, video ? 3000 : 400);
  }

  let last = 0;
  document.addEventListener("mousemove", (e) => {
    if (e.timeStamp - last < 120) return;
    last = e.timeStamp;
    if (e.composedPath().includes(host)) return clearTimeout(hideTimer);
    hover(e.clientX, e.clientY);
  }, { capture: true, passive: true });
  document.addEventListener("click", (e) => { if (!e.composedPath().includes(host)) close(); }, true);
  addEventListener("scroll", place, { capture: true, passive: true });
  addEventListener("resize", place, { passive: true });
  document.addEventListener("fullscreenchange", place);
})();
