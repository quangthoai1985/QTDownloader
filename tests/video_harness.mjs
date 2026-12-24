// Kiểm tra nút "Tải video": tìm địa chỉ video và các tin nhắn sang app. Chạy tay: node tests/video_harness.mjs
import assert from "node:assert/strict";
import http from "node:http";

await import("../extension/video_url.js");
const { canonical, find } = globalThis.QTDVideo;
const YT = "https://www.youtube.com/watch?v=aqz-KE-bpKQ";

// ------------------------------------------------------------------ địa chỉ
assert.equal(canonical(YT + "&list=PL1"), YT);
assert.equal(canonical("https://www.youtube.com/shorts/aqz-KE-bpKQ"), YT);
assert.equal(canonical("https://www.youtube.com/"), "");
assert.equal(canonical("https://www.facebook.com/watch/?v=12&x=1"), "https://www.facebook.com/watch/?v=12");
assert.equal(canonical("https://www.facebook.com/trang/videos/99/?a=1"), "https://www.facebook.com/trang/videos/99/");
assert.equal(canonical("https://www.facebook.com/trang"), "");
assert.equal(canonical("https://evilyoutube.com/watch?v=aqz-KE-bpKQ"), "");

// DOM giả: các tầng cha của <video>, mỗi tầng có danh sách link và số video bên trong
function video({ player = false, id = null, levels = [] }) {
  let parent = null;
  for (const l of [...levels].reverse()) {
    const p = parent;
    parent = { parentElement: p, querySelectorAll: (s) => (s === "video" ? Array(l.videos || 1).fill({}) : (l.links || []).map((href) => ({ href }))) };
  }
  return { parentElement: parent, closest: (s) => (s.startsWith("#") ? (player ? {} : null) : id && { getAttribute: () => id }) };
}
const FEED = "https://www.facebook.com/";
assert.equal(find(video({ player: true, levels: [{ links: ["https://www.youtube.com/watch?v=bbbbbbbbbbb"] }] }), YT), YT);
assert.equal(find(video({ levels: [{}, { links: [YT, YT + "&t=3"] }] }), "https://www.youtube.com/"), YT);
assert.equal(find(video({ id: "77" }), FEED), "https://www.facebook.com/watch/?v=77");
assert.equal(find(video({ levels: [{ links: [FEED + "reel/5/"] }] }), FEED), FEED + "reel/5/");
// ra khỏi bài đăng (nhiều video) hoặc nhiều link khác nhau → thà báo không biết còn hơn tải nhầm
assert.equal(find(video({ levels: [{}, { videos: 2, links: [FEED + "reel/5/"] }] }), FEED), "");
assert.equal(find(video({ levels: [{ links: [FEED + "reel/5/", FEED + "reel/6/"] }] }), FEED), "");

// ------------------------------------------------------------------ service worker ↔ app giả
const got = [];
let addStatus = 200;
const app = http.createServer((req, res) => {
  let body = "";
  req.on("data", (c) => (body += c));
  req.on("end", () => {
    if (req.method === "POST") got.push([req.url, JSON.parse(body)]);
    res.setHeader("Connection", "close");
    if (req.url === "/api/add-video") res.statusCode = addStatus;
    res.end(JSON.stringify(req.url === "/api/ping" ? { protocol: false }
      : req.url === "/api/video-status" ? { status: "error", needLogin: true, url: YT }
      : addStatus === 400 ? { error: "Không phải video" } : { ok: true, id: "abc" }));
  });
});
await new Promise((r) => app.listen(0, "127.0.0.1", r));
let port = app.address().port;
const on = {};
const ev = (n) => ({ addListener: (f) => (on[n] = f) });
const cookieReads = [];
globalThis.chrome = {
  runtime: { onInstalled: ev("i"), onMessage: ev("message"), getURL: (p) => p },
  contextMenus: { onClicked: ev("m"), removeAll: () => {}, create: () => {} },
  downloads: { onDeterminingFilename: ev("d"), onCreated: ev("c") },
  webRequest: { onHeadersReceived: ev("h") },
  tabs: { onUpdated: ev("u"), onRemoved: ev("r") },
  storage: { sync: { get: async (d) => ({ ...d, port }) }, local: { get: async () => ({ protocol: false }), set: async () => {} },
             session: { get: async () => ({}), set: async () => {}, remove: async () => {} } },
  action: { setBadgeText() {}, setBadgeBackgroundColor() {}, setTitle() {} },
  notifications: { create() {} },
  cookies: { getAll: async (q) => { cookieReads.push(q); return [{ domain: ".youtube.com", name: "SID", value: "x", path: "/" }]; } },
};
await import("../extension/background.js");
const message = (msg, sender = { tab: { id: 1 } }) => new Promise((r) => on.message(msg, sender, r));

assert.deepEqual(await message({ type: "videoAdd", url: YT, quality: "720", title: "T" }), { ok: true, id: "abc" });
assert.deepEqual(got.pop(), ["/api/add-video", { url: YT, quality: "720", title: "T" }]);
assert.equal((await message({ type: "videoStatus", id: "abc" })).needLogin, true);
assert.equal(cookieReads.length, 0, "chưa đồng ý thì không được đọc cookie");
assert.deepEqual(await message({ type: "videoLogin", id: "abc" }), { ok: true });
assert.deepEqual(cookieReads, [{ url: YT }]);               // chỉ cookie của đúng trang app báo
assert.equal(got.pop()[1].cookies[0].name, "SID");
assert.equal((await message({ type: "videoLogin", id: "abc" }, {})).ok, false);
addStatus = 400;
assert.equal((await message({ type: "videoAdd", url: "x" })).error, "Không phải video");
addStatus = 404;
assert.match((await message({ type: "videoAdd", url: YT })).error, /hãy cập nhật app/);
app.closeAllConnections();
await new Promise((r) => app.close(r));
assert.match((await message({ type: "videoAdd", url: YT })).error, /chưa chạy/);
console.log("video_harness: qua");
process.exit(0);
