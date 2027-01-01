/* 알림만 받습니다. 화면이나 공고를 저장해 두지 않으므로, 옛 공고가 남아 보이는 일이 없습니다. */
"use strict";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
const path = u => /^#\/[\w%.\-/]*$/.test(u || "") ? u : "#/";   /* 이 앱 안의 화면만 엽니다. */
self.addEventListener("push", e => {
  let m = {};
  try { m = e.data.json(); } catch (x) { /* 내용이 없으면 기본 문구로 */ }
  const cut = (v, n) => String(v || "").slice(0, n);
  e.waitUntil(self.registration.showNotification(cut(m.t, 60) || "우리의 첫 집", { body: cut(m.b, 220) || "새 소식을 확인하세요.", icon: "icon-192.png", tag: cut(m.g, 120) || "home", data: path(m.u) }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const u = path(e.notification.data), home = self.registration.scope;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(w => {
    const c = w.find(x => x.url.startsWith(home));
    if (!c) return self.clients.openWindow(home + u);
    c.postMessage({ go: u });
    return c.focus();
  }));
});
