/* 앱 진입점 — 6대 카테고리 라우팅 · 테마 · 모드 배지 */
import { load, state, save } from './store.js';
import { $, $$, todayKo, toast, wireCopyButtons, dday, relDate, esc } from './ui.js';
import { modeLabel, resolveMode } from './providers.js';
import { channels } from './channels.js';
import { initPlatforms, openCategory, refreshHome } from './tab-home.js';
import { initYoutube, showYoutube, showChannel, refreshBadges } from './tab-youtube.js';
import { initMeeting } from './tab-meeting.js';
import { initStatus, refreshStatus } from './tab-status.js';
import { initSettings, refreshKeysSummary, APP_VERSION } from './tab-settings.js';
import { initPcTab, showPc, capturePcLink } from './tab-pc.js';
import { hasCfg } from './worker.js';

const VIEW_OF = {
  home: 'view-home',
  pc: 'view-pc',
  youtube: 'view-youtube',
  channel: 'view-channel',
  sns: 'view-sns',
  giveaway: 'view-giveaway',
  meeting: 'view-meeting',
  keys: 'view-keys',
  status: 'view-status'
};
const NAV_OF = { channel: 'youtube' };
const ROUTES = Object.keys(VIEW_OF);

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
    ? '실전 AI로 동작 중입니다. 눌러서 AI 연결실로 이동'
    : '데모 모드입니다. 눌러서 AI 연결실로 이동';
}

/* ---------------- 홈 타일 ---------------- */
function renderHome() {
  const tiles = $('#homeTiles');
  if (!tiles) return;
  const chs = channels();
  const snsN = (state.platforms?.sns || []).length + (state.platforms?.biz || []).length;
  const gwN = (state.milestones || []).filter((m) => {
    const d = dday(m.date);
    return d.days === null || d.days >= 0;
  }).length;
  const teamN = (state.team || []).length;
  const keyN = ['gemini', 'openai', 'anthropic', 'youtube'].filter((k) => String(state.settings?.keys?.[k] || '').trim()).length;
  const statN = Object.keys(state.channelStats || {}).length;
  const lastMeet = (state.meetings || [])[0];

  const data = [
    {
      go: 'pc', cls: 't-pc', emoji: '🖥️', name: 'PC 작업실',
      desc: '집 노트북에 직접 시키기 — 영상 분석·블로그 소통·빠른 조회',
      meta: hasCfg() ? '연결 설정됨 · 눌러서 상태 보기' : '터널 주소 넣고 연결'
    },
    {
      go: 'youtube', cls: 't-yt', emoji: '🎬', name: '유튜브',
      desc: `${chs.length}개 채널 · 레퍼런스 → 제작 → 업로드`,
      meta: `${chs.filter((c) => c.type === 'shorts').length} 쇼츠 · ${chs.filter((c) => c.type !== 'shorts').length} 롱폼/BGM`
    },
    {
      go: 'sns', cls: 't-sns', emoji: '📱', name: 'SNS',
      desc: '블로그 · 티스토리 · 인스타 · 스레드 + 본업 플레이스/당근',
      meta: `${snsN}개 채널 관리`
    },
    {
      go: 'giveaway', cls: 't-gw', emoji: '🎁', name: '협찬·응모',
      desc: '무료 체험단 · 경품 응모 찾기 & 장부',
      meta: gwN ? `진행 중 ${gwN}건` : '지금 응모 가능한 공고 찾기'
    },
    {
      go: 'meeting', cls: 't-meet', emoji: '💬', name: '회의실',
      desc: '총괄·피클·AI 팀원 업무 보드 & 회의방',
      meta: lastMeet ? `최근 회의 ${relDate(lastMeet.ts || lastMeet.at || '')}` : `팀원 ${teamN}명`
    },
    {
      go: 'keys', cls: 't-key', emoji: '🔌', name: 'AI 연결실',
      desc: 'API 키 · AI 툴 로그인/사용량/비용',
      meta: `${keyN}개 키 연결 · ${resolveMode() === 'live' ? '실전' : '데모'} 모드`
    },
    {
      go: 'status', cls: 't-stat', emoji: '📊', name: '상황실',
      desc: '전 채널 조회수·구독자·시청시간·댓글',
      meta: statN ? `${statN}개 채널 조회됨` : '전체 현황 불러오기'
    }
  ];

  tiles.innerHTML = data.map((t) => `
    <button class="tile ${t.cls}" type="button" data-go="${t.go}">
      <span class="t-ic">${t.emoji}</span>
      <span class="t-body"><b>${t.name}</b><small>${esc(t.desc)}</small></span>
      <span class="t-meta">${esc(t.meta)}</span>
      <span class="t-arrow">›</span>
    </button>`).join('');

  const chips = $('#heroChips');
  if (chips) {
    chips.innerHTML = `
      <button class="chip" type="button" data-go="pc">🖥️ PC 작업실</button>
      <button class="chip" type="button" data-go="youtube">🎬 채널 워크스페이스</button>
      <button class="chip" type="button" data-go="sns">✍️ 블로그 글</button>
      <button class="chip" type="button" data-go="giveaway">🎯 체험단 찾기</button>
      <button class="chip" type="button" data-go="keys">🔑 키 연결</button>`;
  }

  const recent = $('#homeRecent');
  if (recent) {
    const logs = (state.logs || []).slice(0, 5);
    recent.innerHTML = logs.length
      ? logs.map((l) => `<div class="msrow"><span class="tag">${esc(l.action || '작업')}</span><span class="t">${esc(l.title || '')} <span class="tiny muted">${esc(l.platformName || '')}</span></span><span class="d">${relDate(l.ts)}</span></div>`).join('')
      : '<div class="empty"><span class="big">🕘</span>아직 기록이 없습니다.<br>유튜브 채널이나 SNS에서 첫 작업을 해보세요.</div>';
  }
}

/* ---------------- 라우팅 ---------------- */
function parseHash() {
  const raw = String(location.hash || '').replace(/^#\/?/, '');
  if (!raw) return { route: 'home', arg: '' };
  const [route, arg] = raw.split('/');
  if (!ROUTES.includes(route)) return { route: 'home', arg: '' };
  return { route, arg: decodeURIComponent(arg || '') };
}

function apply(route, arg) {
  if (!ROUTES.includes(route)) route = 'home';
  current = route;
  Object.entries(VIEW_OF).forEach(([r, id]) => {
    const v = document.getElementById(id);
    if (v) v.classList.toggle('active', r === route);
  });
  const nav = NAV_OF[route] || route;
  $$('.tabbtn').forEach((b) => b.setAttribute('aria-selected', String(b.dataset.route === nav)));

  if (route === 'home') renderHome();
  else if (route === 'pc') showPc();
  else if (route === 'youtube') showYoutube();
  else if (route === 'channel') {
    if (arg) showChannel(arg);
    else location.hash = '#youtube';
  } else if (route === 'sns') openCategory('sns');
  else if (route === 'giveaway') openCategory('giveaway');
  else if (route === 'keys') refreshKeysSummary();
  else if (route === 'status') refreshStatus();

  const main = document.querySelector('main.wrap');
  if (main) main.scrollTop = 0;
  window.scrollTo({ top: 0, behavior: 'auto' });
}

function go(route, arg) {
  const target = `#${route}${arg ? `/${encodeURIComponent(arg)}` : ''}`;
  if (location.hash === target) { apply(route, arg); return; }
  location.hash = target;
}

function initRouting() {
  $$('.tabbtn').forEach((b) => b.addEventListener('click', () => go(b.dataset.route)));
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-go]');
    if (t) { e.preventDefault(); go(t.dataset.go); return; }
    const a = e.target.closest('a[href^="#"]');
    if (!a) return;
    const href = a.getAttribute('href');
    if (/^#(home|pc|youtube|sns|giveaway|meeting|keys|status)$/.test(href) || href.startsWith('#channel/')) {
      // 기본 앵커 이동 대신 라우터로 처리
      e.preventDefault();
      const parsed = href.slice(1).split('/');
      go(parsed[0], parsed[1] || '');
    }
  });
  window.addEventListener('hashchange', () => {
    const { route, arg } = parseHash();
    apply(route, arg);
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

  const todayDate = $('#todayDate');
  if (todayDate) todayDate.textContent = todayKo();

  initPlatforms();
  initYoutube();
  initMeeting();
  initStatus();
  initSettings();
  initPcTab();
  initRouting();
  initServiceWorker();
  updateModeBadge();

  const ver = $('#appVersion');
  if (ver) ver.textContent = APP_VERSION;

  $('#themeBtn')?.addEventListener('click', toggleTheme);
  $('#modeBadge')?.addEventListener('click', () => {
    go('keys');
    toast(resolveMode() === 'live' ? '실전 AI 모드입니다' : '데모 모드 — 키를 넣으면 실제 AI로 바뀝니다');
  });

  document.addEventListener('mode:changed', () => {
    updateModeBadge();
    if (current === 'home') renderHome();
    if (current === 'sns' || current === 'giveaway') refreshHome();
    if (current === 'channel') refreshBadges();
    refreshKeysSummary();
  });

  const { route, arg } = parseHash();
  // #worker_url=…&worker_token=… (또는 ?worker_url=…) 로 열렸으면 저장하고 PC 작업실로
  const linked = capturePcLink();
  if (linked) {
    try { history.replaceState(null, '', '#pc'); } catch (e) { /* noop */ }
    apply('pc', '');
    return;
  }
  apply(route, arg);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', boot, { once: true });
} else {
  boot();
}
