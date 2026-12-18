/* AI 비서실 서비스워커 — 화면(정적 파일)만 캐시합니다.
   AI·YouTube API 같은 외부 요청은 절대 가로채지 않습니다(키·응답을 저장하지 않음).
   온라인일 때는 항상 최신 파일을 먼저 받아오고(자동 업데이트), 오프라인일 때만 캐시를 씁니다. */
const VERSION = '1.7.0';
const CACHE = `ai-office-v${VERSION}`;
const ASSETS = [
  './',
  './index.html',
  './manifest.webmanifest',
  './css/styles.css',
  './js/app.js',
  './js/store.js',
  './js/ui.js',
  './js/providers.js',
  './js/demo.js',
  './js/youtube.js',
  './js/channels.js',
  './js/channel-demo.js',
  './js/video.js',
  './js/upload.js',
  './js/tab-home.js',
  './js/tab-youtube.js',
  './js/tab-meeting.js',
  './js/tab-status.js',
  './js/tab-settings.js',
  './js/tab-pc.js',
  './js/worker.js',
  './js/tab-hotdeal.js',
  './icons/icon.svg',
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
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

async function networkFirst(req, fallbackUrl) {
  try {
    const fresh = await fetch(req, { cache: 'no-store' });
    if (fresh && fresh.ok) {
      const cache = await caches.open(CACHE);
      cache.put(req, fresh.clone()).catch(() => null);
      if (fallbackUrl) cache.put(fallbackUrl, fresh.clone()).catch(() => null);
    }
    return fresh;
  } catch (_) {
    const hit = await caches.match(req);
    if (hit) return hit;
    if (fallbackUrl) {
      const page = await caches.match(fallbackUrl);
      if (page) return page;
    }
    return Response.error();
  }
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  let url;
  try { url = new URL(req.url); } catch (_) { return; }
  // 다른 출처(AI API, YouTube, 네이버 등)는 그대로 통과
  if (url.origin !== self.location.origin) return;
  if (/\.apk$/i.test(url.pathname)) return;   // 앱 설치 파일(APK)은 서비스워커를 거치지 않고 바로 내려받기

  if (req.mode === 'navigate') {
    event.respondWith(networkFirst(req, './index.html'));
    return;
  }
  event.respondWith(networkFirst(req));
});
