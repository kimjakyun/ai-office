/* PC작업실 서비스워커 — 화면 파일만 캐시합니다(노트북 응답·열쇠는 저장하지 않음).
   온라인일 때는 최신 파일을 먼저 받아 오고, 오프라인일 때만 캐시를 씁니다. */
const VERSION = 'pc-1.7.0';
const CACHE = `pc-office-v${VERSION}`;
const ASSETS = [
  './',
  './index.html',
  './manifest.webmanifest',
  '../css/styles.css',
  '../js/ui.js',
  '../js/worker.js',
  '../js/tab-pc.js',
  '../js/tab-ai-room.js',
  '../js/tab-hotdeal.js',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png',
  './icons/favicon-64.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await Promise.all(ASSETS.map((url) => cache.add(url).catch(() => null)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith('pc-office-') && k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;   // 노트북(터널) 응답은 절대 가로채지 않습니다
  if (/\.apk$/i.test(url.pathname)) return;          // 앱 설치 파일(APK)은 브라우저가 바로 내려받게 그대로 둡니다

  event.respondWith((async () => {
    try {
      const fresh = await fetch(req, { cache: 'no-store' });
      const cache = await caches.open(CACHE);
      cache.put(req, fresh.clone()).catch(() => null);
      return fresh;
    } catch (e) {
      const cached = await caches.match(req);
      if (cached) return cached;
      if (req.mode === 'navigate') {
        const page = await caches.match('./index.html');
        if (page) return page;
      }
      throw e;
    }
  })());
});
