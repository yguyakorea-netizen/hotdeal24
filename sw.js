// 핫딜다모아24 앱용 서비스 워커
// 화면 파일은 저장해두고, 딜 목록(deals.json)과 Supabase는 항상 최신으로 불러와요.
const CACHE = 'hd24-v22';
const SHELL = ['./', './index.html', './style.css', './config.js', './manifest.webmanifest', './icons/icon-192.png', './icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  // 다른 사이트(Supabase, 상품 사진, 쇼핑몰 등)는 건드리지 않아요
  if (url.origin !== location.origin) return;
  // 아이콘 말고는 전부 네트워크 먼저(수정한 내용이 바로 보이게), 안 되면 저장본
  if (!url.pathname.includes('/icons/')) {
    e.respondWith(
      fetch(req).then(res => {
        if (res.ok && !url.pathname.endsWith('deals.json')) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
        return res;
      }).catch(() => caches.match(req).then(r => r || caches.match('./index.html')))
    );
    return;
  }
  // 아이콘은 저장본 먼저
  e.respondWith(caches.match(req).then(r => r || fetch(req).then(res => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
    return res;
  })));
});
