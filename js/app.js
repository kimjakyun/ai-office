/* 앱 진입점 — 탭 라우팅 · 테마 · 모드 배지만 담당 */
import { load, state, save } from './store.js';
import { $, $$, todayKo, toast, wireCopyButtons } from './ui.js';
import { modeLabel, resolveMode } from './providers.js';
import { initHome, refreshHome } from './tab-home.js';
import { initMeeting } from './tab-meeting.js';
import { initStatus, refreshStatus } from './tab-status.js';
import { initSettings, APP_VERSION } from './tab-settings.js';

const TABS = ['home', 'meeting', 'dash', 'settings'];
const VIEW_OF = { home: 'view-home', meeting: 'view-meeting', dash: 'view-dash', settings: 'view-settings' };
let current = null;

function applyTheme() {
  const pref = state.settings.theme || 'dark';
  const dark = pref === 'auto'
    ? !window.matchMedia('(prefers-color-scheme: light)').matches
    : pref !== 'light';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', dark ? '#080b18' : '#f6f7fb');
  const btn = $('#themeBtn');
  if (btn) {
    btn.textContent = dark ? '🌙' : '☀️';
    btn.title = dark ? '라이트 모드로' : '다크 모드로';
  }
}

function toggleTheme() {
  const nowDark = document.documentElement.dataset.theme === 'dark';
  state.settings.theme = nowDark ? 'light' : 'dark';
  save();
  applyTheme();
}

function updateModeBadge() {
  const badge = $('#modeBadge');
  const text = $('#modeBadgeText');
  if (!badge || !text) return;
  const m = modeLabel();
  text.textContent = m.text;
  badge.dataset.mode = m.mode === 'live' ? 'live' : 'demo';
  badge.title = resolveMode() === 'live'
    ? '실전 AI로 동작 중입니다. 눌러서 설정실로 이동'
    : '데모 모드입니다. 눌러서 설정실로 이동';
}

function go(tab, push = true) {
  if (!TABS.includes(tab)) tab = 'home';
  current = tab;
  TABS.forEach((t) => {
    const view = document.getElementById(VIEW_OF[t]);
    if (view) view.classList.toggle('active', t === tab);
  });
  $$('.tabbtn').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
  if (push && location.hash !== `#${tab}`) {
    try { history.replaceState(null, '', `#${tab}`); } catch (_) { location.hash = `#${tab}`; }
  }
  if (tab === 'dash') refreshStatus();
  if (tab === 'home' && !$('#hubRoot')?.children.length) refreshHome();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function initRouting() {
  $$('.tabbtn').forEach((b) => b.addEventListener('click', () => go(b.dataset.tab)));
  window.addEventListener('hashchange', () => go(String(location.hash || '').replace('#', ''), false));
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href^="#"]');
    if (!a) return;
    const tab = a.getAttribute('href').slice(1);
    if (!TABS.includes(tab)) return;
    e.preventDefault();
    go(tab);
  });
}

function initServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  const stateEl = $('#swState');
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('./sw.js').then((reg) => {
      if (stateEl) stateEl.textContent = ' · 오프라인 캐시 준비됨';
      reg.addEventListener('updatefound', () => {
        if (stateEl) stateEl.textContent = ' · 새 버전 내려받는 중…';
        const sw = reg.installing;
        sw?.addEventListener('statechange', () => {
          if (sw.state === 'activated' && stateEl) stateEl.textContent = ' · 오프라인 캐시 준비됨';
        });
      });
    }).catch((err) => {
      if (stateEl) stateEl.textContent = ' · 오프라인 캐시 미지원';
      console.warn('서비스워커 등록 실패', err);
    });
  });
}

function boot() {
  load();
  applyTheme();
  wireCopyButtons();

  const todayLine = $('#todayLine');
  if (todayLine) todayLine.textContent = `${todayKo()} · 유튜브·SNS·상품·응모 실행실`;

  initHome();
  initMeeting();
  initStatus();
  initSettings();
  initRouting();
  initServiceWorker();
  updateModeBadge();

  const ver = $('#appVersion');
  if (ver) ver.textContent = APP_VERSION;

  $('#themeBtn')?.addEventListener('click', toggleTheme);
  $('#modeBadge')?.addEventListener('click', () => {
    go('settings');
    toast(resolveMode() === 'live' ? '실전 AI 모드입니다' : '데모 모드 — 키를 넣으면 실제 AI로 바뀝니다');
  });

  document.addEventListener('mode:changed', () => {
    updateModeBadge();
    if (current === 'home') refreshHome();
  });

  go(String(location.hash || '').replace('#', '') || 'home', false);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot, { once: true });
} else {
  boot();
}
