// 핫딜다모아24 앱용 서비스 워커
// 화면 파일은 저장해두고, 딜 목록(deals.json)과 JSON 데이터·Supabase는 항상 최신으로 불러와요.
const CACHE = 'hd24-v24';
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
  // JSON 데이터(deals.json 등)는 가로채지 않아요.
  // 예전에는 통신이 실패하면 index.html을 대신 돌려줘서, 페이지가 딜 목록 JSON을 못 읽고
  // Supabase에 남아 있던 12월 초 옛 딜(사진 없음)만 보이는 일이 있었어요.
  if (/\.json$/i.test(url.pathname)) return;
  // 아이콘은 저장본 먼저
  if (url.pathname.includes('/icons/')) {
    e.respondWith(caches.match(req).then(r => r || fetch(req).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
      return res;
    })));
    return;
  }
  // 화면 파일은 네트워크 먼저(수정한 내용이 바로 보이게), 안 되면 저장본
  e.respondWith(
    fetch(req).then(res => {
      // ?t= 같은 캐시 방지용 쿼리가 붙은 요청은 저장하지 않아요(저장본이 계속 쌓이는 것 방지)
      if (res.ok && !url.search) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); }
      return res;
    }).catch(async () => {
      const hit = await caches.match(req) || await caches.match(req, { ignoreSearch: true });
      if (hit) return hit;
      if (req.mode === 'navigate') { const shell = await caches.match('./index.html'); if (shell) return shell; }
      return new Response('', { status: 503, statusText: 'Offline' });
    })
  );
});
