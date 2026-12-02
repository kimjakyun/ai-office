/* 실행실 — 분야 → 플랫폼 → 4개 원클릭 액션 */
import {
  state, FIELDS, platformsOf, findPlatform, addPlatform, updatePlatform, deletePlatform,
  platformMeta, addLog, logsOf, hasYtKey, getKey, save
} from './store.js';
import {
  $, $$, esc, toast, copyText, mdToHtml, dateKey, relDate, todayKo, errorNotice,
  compact, fmtNum, dday, uid
} from './ui.js';
import { askJson, askText, resolveMode, pickProvider } from './providers.js';
import {
  demoTopics, demoBench, demoWrite, demoVideo, demoShop, demoApply, demoNeighbor, demoCommentReply, demoGiveawayEvents, demoMusicWrite
} from './demo.js';
import { ytReady, getChannel, searchTrending, getRecentVideos, durationText, getComments, videoUrl, studioVideoUrl } from './youtube.js';

let view = { field: null, pid: null };
let currentAction = 'topic';
const resultCache = new Map();
let memoryLogs = [];
let photos = [];            // 네이버 블로그 사진(메모리 전용, 기기 밖으로 나가지 않음)
let ytStatus = null;        // { ch, recent, activeVideo, comments }
let pendingWrite = null;    // 소재·레퍼런스에서 넘어온 글쓰기 재료 { text, autoRun }

const BASE_ACTIONS = [
  { id: 'topic', em: '🔍', label: '소재 찾기', desc: '오늘 쓸 주제 5개' },
  { id: 'write', em: '✍️', label: '글·대본 쓰기', desc: '플랫폼 맞춤 원고' },
  { id: 'bench', em: '🔥', label: '레퍼런스', desc: '잘 되는 공식 분석' },
  { id: 'status', em: '📋', label: '현황·메모', desc: '완료 체크·기록' }
];

/* 음악·BGM 성격 플랫폼인지 */
function isMusicPlatform(p) {
  return !!p && (p.id === 'yt-bgm' || /bgm|음악|music|플레이리스트/i.test(`${p.name || ''} ${p.desc || ''}`));
}

function actionsFor(p) {
  if (p?.id === 'sn-blog') {
    return [
      ...BASE_ACTIONS.slice(0, 2),
      { id: 'neighbor', em: '💬', label: '이웃소통·답글', desc: '댓글·답글 초안' },
      ...BASE_ACTIONS.slice(2)
    ];
  }
  // 음악·BGM 채널은 대본이 아니라 "곡 프롬프트·가사"를 만든다
  if (isMusicPlatform(p)) {
    return BASE_ACTIONS.map((a) => (a.id === 'write' ? { ...a, em: '🎵', label: '곡 프롬프트·가사 만들기', desc: 'Suno 프롬프트·가사' } : a));
  }
  // 본업 마케팅은 "소재·키워드 / 글·답글 / 상위노출 레퍼런스 / 현황·바로가기"로 부른다
  if (view.field === 'biz') {
    return [
      { id: 'topic', em: '🔍', label: '소재·키워드 찾기', desc: '지역·서비스 키워드' },
      { id: 'write', em: '✍️', label: '소식·글·답글 쓰기', desc: '플랫폼 맞춤 문안' },
      { id: 'bench', em: '🔥', label: '상위노출 레퍼런스', desc: '잘 되는 업체 공식' },
      { id: 'status', em: '📋', label: '현황·바로가기', desc: '관리창·체크' }
    ];
  }
  // 응모·협찬 분야는 "소재"가 아니라 실제 응모 공고를 찾는다
  if (view.field === 'giveaway') {
    return BASE_ACTIONS.map((a) => (a.id === 'topic' ? { ...a, em: '🎯', label: '공고·경품 찾기', desc: '지금 응모 가능한 공고' } : a));
  }
  return BASE_ACTIONS;
}

/* 데모 모드에서 주제를 비워두면 화면이 자연스럽도록 쓰는 예시 키워드 */
const SAMPLES = {
  biz: '대전 유성구 에어컨 분해세척',
  youtube: '겨울 에어컨 곰팡이',
  sns: '원룸 곰팡이 제거 후기',
  shop: '무선 미니 가습기',
  giveaway: '캡슐세제 체험단'
};

const SHOP_LINKS = {
  'sh-coupang': [
    { label: '쿠팡 검색', url: (q) => `https://www.coupang.com/np/search?q=${encodeURIComponent(q)}` },
    { label: '쿠팡파트너스', url: () => 'https://partners.coupang.com/' }
  ],
  'sh-naver': [
    { label: '네이버쇼핑', url: (q) => `https://search.shopping.naver.com/search/all?query=${encodeURIComponent(q)}` },
    { label: '스마트스토어 센터', url: () => 'https://sell.smartstore.naver.com/' }
  ],
  'sh-ohou': [
    { label: '오늘의집 검색', url: (q) => `https://ohou.se/search?query=${encodeURIComponent(q)}` }
  ],
  'sh-toss': [
    { label: '토스', url: () => 'https://toss.im/' }
  ],
  'sh-aliexpress': [
    { label: '알리 검색', url: (q) => `https://ko.aliexpress.com/w/wholesale-${encodeURIComponent(q)}.html` }
  ]
};

const GIVEAWAY_LINKS = [
  { label: '택배의여왕', url: 'https://tqueens.net/' },
  { label: '더베스트 체험단(어메이커스)', url: 'https://bestreview.amakers.co.kr/' },
  { label: '레뷰', url: 'https://www.revu.net/' }
];

/* 본업 채널별 관리·점검 바로가기 */
const BIZ_LINKS = {
  'bz-place': [
    { label: '스마트플레이스 관리센터', url: () => 'https://new.smartplace.naver.com/' },
    { label: '내 플레이스 공개페이지', url: () => 'https://m.place.naver.com/' },
    { label: '네이버 검색 순위 확인', url: (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}` }
  ],
  'bz-danggn': [
    { label: '당근 비즈프로필', url: () => 'https://business.daangn.com/' },
    { label: '당근마켓', url: () => 'https://www.daangn.com/' },
    { label: '네이버 검색 순위 확인', url: (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}` }
  ],
  'bz-home': [
    { label: '네이버 서치어드바이저', url: () => 'https://searchadvisor.naver.com/' },
    { label: '구글 서치 콘솔', url: () => 'https://search.google.com/search-console' },
    { label: '빙 웹마스터', url: () => 'https://www.bing.com/webmasters' },
    { label: '네이버 검색 순위 확인', url: (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}` }
  ],
  'bz-kakao': [
    { label: '카카오톡 채널 관리자', url: () => 'https://center-pf.kakao.com/' },
    { label: '숨고 프로', url: () => 'https://soomgo.com/' },
    { label: '네이버 검색 순위 확인', url: (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}` }
  ]
};

/* ---------------- 공통 ---------------- */
function fieldOf(id) { return FIELDS.find((f) => f.id === id); }

function systemFor(field, p) {
  const base = '너는 한국의 1인 사업자·크리에이터를 돕는 실전 콘텐츠 전략가다. 교과서적인 말 대신 오늘 바로 실행할 수 있는 구체적인 한국어로 답한다.';
  const map = {
    biz: (() => {
      const bp = state.bizProfile || {};
      const who = bp.name ? `"${bp.name}"${bp.category ? `(${bp.category})` : ''}` : '자균 님의 본업 반짝반짝홈케어(대전·세종 에어컨·냉난방기 분해세척 전문)';
      const local = bp.category || '대전·세종';
      return `대상은 ${who}이고, 지금 쓰는 채널은 "${p.name}"(${p.desc || ''})다. ${p.guide || ''} 지역(${local}) 검색 노출과 문의 전환을 최우선으로 생각한다. 업체명·지역을 자연스럽게 반복해라.`;
    })(),
    youtube: `대상 채널은 유튜브 "${p.name}"(${p.desc || ''})다. ${p.guide || ''} 시청 지속시간과 클릭률을 최우선으로 생각한다.`,
    sns: `대상 플랫폼은 "${p.name}"이다. ${p.guide || ''} 이 플랫폼의 알고리즘·문체·길이 관습을 정확히 따른다.`,
    shop: `대상 판매 채널은 "${p.name}"이다. ${p.guide || ''} 과장 없이 실제 구매 전환을 만드는 카피를 쓴다.`,
    giveaway: `대상은 "${p.name}"이다. ${p.guide || ''} 운영자가 '이 사람에게 맡기고 싶다'고 느끼는 지원글을 쓴다.`
  };
  return `${base} ${map[field] || ''}`;
}

function inputValue() {
  const el = $('#pInput');
  return el ? el.value.trim() : '';
}

function setCache(html) {
  resultCache.set(`${view.field}:${view.pid}:${currentAction}`, html);
}

function logEntry(action, title, text) {
  const p = findPlatform(view.field, view.pid);
  addLog({ field: view.field, pid: view.pid, platformName: p?.name || '', action, title: String(title || '').slice(0, 90), text: String(text || '').slice(0, 4000) });
  memoryLogs = logsOf(view.pid, 8);
}

/* ---------------- 허브 ---------------- */
export function initHome() {
  renderHub();
  const chips = $('#heroChips');
  if (chips) {
    chips.innerHTML = FIELDS.map((f) => `<button class="chip" data-jump="${f.id}">${f.emoji} ${f.label}</button>`).join('');
    chips.addEventListener('click', (e) => {
      const b = e.target.closest('[data-jump]');
      if (!b) return;
      const card = document.querySelector(`.fieldcard[data-field="${b.dataset.jump}"]`);
      if (card) {
        card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        card.style.outline = '2px solid var(--accent)';
        setTimeout(() => { card.style.outline = ''; }, 1200);
      }
    });
  }
  document.addEventListener('click', (e) => {
    const open = e.target.closest('[data-open]');
    if (open) {
      const [field, pid] = open.dataset.open.split(':');
      openPlatform(field, pid);
      return;
    }
    // 소재 · 레퍼런스 결과에서 [✍️ 이 소재로 쓰기] → 글·대본 쓰기로 이동해 즉시 생성
    const w = e.target.closest('[data-write-from]');
    if (w) {
      e.preventDefault();
      startWriteFrom(w.dataset.writeFrom);
      return;
    }
    // 공고·경품 카드의 [📌 응모 장부에 담기] → 현황판 D-Day 장부에 저장
    const sv = e.target.closest('[data-gw-save]');
    if (sv) {
      e.preventDefault();
      saveGiveaway(sv.dataset.gwTitle, sv.dataset.gwDate, sv.dataset.gwLink);
    }
  });
}

/* 응모 장부(현황판 D-Day)에 저장 */
function saveGiveaway(title, dateStr, link) {
  const t = String(title || '').trim().slice(0, 120);
  if (!t) return;
  const d = normIsoDate(dateStr) || dateKey();
  state.milestones = state.milestones || [];
  if (state.milestones.some((m) => m.title === t && m.date === d)) {
    toast('이미 응모 장부에 담겨 있습니다');
    return;
  }
  state.milestones.push({ id: uid(), title: t, date: d, link: String(link || ''), src: '공고·경품 찾기' });
  save();
  toast('📌 현황판 D-Day 장부에 담았습니다');
}

function normIsoDate(v) {
  const s = String(v || '').trim();
  let m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (m) return s;
  m = /^(\d{4})[.\/](\d{1,2})[.\/](\d{1,2})$/.exec(s);
  if (m) return `${m[1]}-${String(m[2]).padStart(2, '0')}-${String(m[3]).padStart(2, '0')}`;
  m = /^(\d{1,2})\s*[.\/월]\s*(\d{1,2})/.exec(s);
  if (m) return `${new Date().getFullYear()}-${String(m[1]).padStart(2, '0')}-${String(m[2]).padStart(2, '0')}`;
  return '';
}

/* 결과 카드의 [✍️ 이 소재로 쓰기] 버튼 처리 */
function startWriteFrom(text) {
  const p = findPlatform(view.field, view.pid);
  if (!p) return;
  if (!actionsFor(p).some((a) => a.id === 'write')) return;
  currentAction = 'write';
  pendingWrite = { text: String(text || '').trim().slice(0, 400), autoRun: true };
  $$('[data-act]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.act === currentAction)));
  renderPanel();
  const panel = $('#panel');
  if (panel) panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
  toast('✍️ 글·대본 쓰기로 넘어가 바로 생성합니다');
}

function setHeroVisible(on) {
  const hero = document.querySelector('#view-home .hero');
  if (hero) hero.style.display = on ? '' : 'none';
}

function renderHub() {
  const root = $('#hubRoot');
  if (!root) return;
  view = { field: null, pid: null };
  setHeroVisible(true);
  root.innerHTML = `<div class="hub-grid">${FIELDS.map(fieldCard).join('')}</div>`;
  // 추가 폼 이벤트
  $$('[data-add-toggle]', root).forEach((btn) => {
    btn.addEventListener('click', () => {
      const panel = document.getElementById(`add-${btn.dataset.addToggle}`);
      panel.classList.toggle('show');
      if (panel.classList.contains('show')) panel.querySelector('input')?.focus();
    });
  });
  $$('[data-addsubmit]', document).forEach((btn) => {
    if (btn.dataset.bound) return;
    btn.dataset.bound = '1';
    btn.addEventListener('click', (ev) => {
      ev.preventDefault();
      const field = btn.dataset.addsubmit;
      const panel = document.getElementById(`add-${field}`);
      const name = panel.querySelector('[name="name"]').value.trim();
      if (!name) { toast('이름을 입력해 주세요'); return; }
      const data = {
        name,
        desc: panel.querySelector('[name="desc"]')?.value.trim() || '',
        guide: panel.querySelector('[name="guide"]')?.value.trim() || '',
        channelId: panel.querySelector('[name="channelId"]')?.value.trim() || ''
      };
      const p = addPlatform(field, data);
      toast(`"${p.name}" 추가했습니다`);
      renderHub();
    });
  });
}

function fieldCard(f) {
  const list = platformsOf(f.id);
  const today = dateKey();
  return `<div class="fieldcard" data-field="${f.id}">
    <div class="fh">
      <div class="femoji">${f.emoji}</div>
      <div><h3>${f.label}</h3><div class="fdesc">${f.desc}</div></div>
      <button class="btn btn-sm btn-ghost fadd" data-add-toggle="${f.id}" type="button">＋ 추가</button>
    </div>
    <div class="plats">
      ${list.map((p) => platBtn(f.id, p, today)).join('') || '<div class="empty">아직 없습니다. ＋ 추가로 만드세요.</div>'}
    </div>
    <div class="addpanel" id="add-${f.id}">
      <div class="field"><label>이름</label><input type="text" name="name" placeholder="${f.id === 'biz' ? '예: 네이버 예약, 인스타 계정' : f.id === 'youtube' ? '예: 쇼츠 브이로그' : f.id === 'sns' ? '예: 유튜브 커뮤니티' : f.id === 'shop' ? '예: 11번가' : '예: 지역 맛집 체험단'}"></div>
      <div class="field"><label>한 줄 설명</label><input type="text" name="desc" placeholder="이 플랫폼에서 하는 일"></div>
      <div class="field"><label>이 플랫폼만의 규칙 (AI에게 지시할 말)</label><input type="text" name="guide" placeholder="예: 반말 유지, 30초 이내, 단점 1개 필수"></div>
      ${f.id === 'youtube' ? '<div class="field"><label>채널 @핸들 (선택)</label><input type="text" name="channelId" placeholder="@myhandle 또는 UC…"></div>' : ''}
      <div class="row"><button class="btn btn-sm btn-primary" data-addsubmit="${f.id}" type="button">추가</button></div>
    </div>
  </div>`;
}

function platBtn(field, p, today) {
  const done = platformMeta(p.id).done?.[today];
  const linked = field === 'youtube' && p.channelId;
  const logs = logsOf(p.id, 1).length;
  return `<button class="plat ${done ? 'done' : ''}" data-open="${field}:${p.id}" type="button">
    <span style="min-width:0;flex:1">
      <span class="pname">${esc(p.name)}</span>
      <span class="pdesc">${esc(p.desc || '바로 열기')}</span>
    </span>
    ${linked ? '<span class="pmeta">연동</span>' : ''}
    ${logs ? '<span class="pmeta" style="color:var(--muted)">기록</span>' : ''}
    <span class="pgo">${done ? '✓' : '›'}</span>
  </button>`;
}

/* ---------------- 작업실 ---------------- */
function openPlatform(field, pid) {
  view = { field, pid };
  currentAction = 'topic';
  setHeroVisible(false);
  renderWork();
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderWork() {
  const f = fieldOf(view.field);
  const p = findPlatform(view.field, view.pid);
  if (!f || !p) { renderHub(); return; }
  const root = $('#hubRoot');
  root.innerHTML = `
    <div class="workbar">
      <button class="back" id="hubBack" type="button">← 실행실</button>
      <div class="crumb">${f.emoji} ${f.label} · <b>${esc(p.name)}</b></div>
    </div>
    <div class="card">
      <div class="workhead">
        <div class="ic">${f.emoji}</div>
        <div style="min-width:0">
          <h2>${esc(p.name)}</h2>
          <div class="sub">${esc(p.desc || f.desc)}${p.custom ? ' · 내가 추가' : ''}</div>
        </div>
        <div class="tools">
          <button class="mini-ic" id="pEdit" title="이름·설명 수정" type="button">✏️</button>
          <button class="mini-ic" id="pDel" title="삭제" type="button">🗑</button>
        </div>
      </div>
      <div class="renamebox" id="renameBox">
        <input type="text" id="rnName" value="${esc(p.name)}" aria-label="이름">
        <input type="text" id="rnDesc" value="${esc(p.desc || '')}" aria-label="설명">
        <button class="btn btn-sm btn-primary" id="rnSave" type="button">저장</button>
        <button class="btn btn-sm btn-ghost" id="rnCancel" type="button">취소</button>
      </div>
      <div class="actions4">
        ${actionsFor(p).map((a) => `<button class="act" data-act="${a.id}" aria-pressed="${a.id === currentAction}" type="button">
          <span class="em">${a.em}</span><b>${a.label}</b><small>${a.desc}</small>
        </button>`).join('')}
      </div>
      <div class="panel" id="panel"></div>
    </div>`;

  $('#hubBack').addEventListener('click', () => renderHub());
  $$('[data-act]', root).forEach((b) => b.addEventListener('click', () => {
    currentAction = b.dataset.act;
    $$('[data-act]', root).forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.act === currentAction)));
    renderPanel();
  }));
  $('#pEdit').addEventListener('click', () => {
    $('#renameBox').classList.toggle('show');
    if ($('#renameBox').classList.contains('show')) $('#rnName').focus();
  });
  $('#rnCancel').addEventListener('click', () => $('#renameBox').classList.remove('show'));
  $('#rnSave').addEventListener('click', () => {
    const name = $('#rnName').value.trim();
    if (!name) { toast('이름을 입력해 주세요'); return; }
    updatePlatform(view.field, view.pid, { name, desc: $('#rnDesc').value.trim() });
    toast('수정했습니다');
    renderWork();
  });
  $('#pDel').addEventListener('click', () => {
    if (!confirm(`"${p.name}"을(를) 목록에서 삭제할까요?\n메모와 기록도 함께 사라집니다.`)) return;
    deletePlatform(view.field, view.pid);
    toast('삭제했습니다');
    renderHub();
  });
  renderPanel();
}

function renderPanel() {
  const panel = $('#panel');
  if (!panel) return;
  const p = findPlatform(view.field, view.pid);
  if (!p) return;
  const key = `${view.field}:${view.pid}:${currentAction}`;
  const cached = resultCache.get(key);

  if (currentAction === 'status') {
    panel.innerHTML = statusPanelHtml();
    wireStatusPanel();
    return;
  }

  if (currentAction === 'neighbor') {
    panel.innerHTML = neighborPanelHtml();
    wireNeighbor();
    return;
  }

  const a = actionsFor(p).find((x) => x.id === currentAction) || BASE_ACTIONS[0];
  panel.innerHTML = `
    <div class="panel-title">${a.em} ${a.label}</div>
    <div class="panel-desc">${panelDesc()}</div>
    <div class="field">
      <label for="pInput">${inputLabel()}</label>
      <input type="text" id="pInput" placeholder="${inputPlaceholder()}" value="${esc(pendingWrite?.text || '')}">
    </div>
    ${extraFields(p)}
    ${view.field === 'biz' ? bizProfileHtml(p) : ''}
    ${currentAction === 'write' && p.id === 'sn-blog' ? photoBoxHtml(p) : ''}
    <div class="row">
      <button class="btn btn-primary" id="pRun" type="button">${runLabel()}</button>
      <span class="spacer"></span>
      <span class="tag ${resolveMode() === 'live' ? 'badge-live' : 'badge-demo'}">${resolveMode() === 'live' ? '실전 AI' : '데모'}</span>
    </div>
    <div class="loader" id="pLoader"><span class="spin"></span><span id="pLoaderText">${a.label} 중…</span></div>
    <div class="result ${cached ? 'show' : ''}" id="pResult">${cached || ''}</div>`;

  $('#pRun').addEventListener('click', () => runAction(currentAction));
  $('#pInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') runAction(currentAction); });
  if (p.id === 'sn-blog' && currentAction === 'write') wirePhotoBox();
  if (view.field === 'biz') wireBizProfile(p);
  if (cached) wireResultExtras();

  // 소재·레퍼런스에서 넘어온 경우: 주제를 채우고 곧바로 생성
  if (pendingWrite) {
    const pending = pendingWrite;
    pendingWrite = null;
    const inp = $('#pInput');
    if (inp) inp.value = pending.text;
    if (pending.autoRun) runAction(currentAction);
  }
}

/* ---- 본업 마케팅: 내 업체 정보(이 기기에만 저장) ---- */
function bizProfileHtml(p) {
  const bp = state.bizProfile || {};
  const stored = String((bp.links || {})[p.id] || '');
  const target = bizManageTarget(p, stored);
  return `<div class="photobox biz-box">
    <div class="row" style="justify-content:space-between">
      <b class="tiny">🏢 내 업체 정보 <span class="muted">(이 기기 브라우저에만 저장)</span></b>
      <span class="tiny muted">${esc(p.name)}</span>
    </div>
    <div class="grid2 mt10" style="gap:8px">
      <div class="field" style="margin-bottom:6px"><label for="bizName">업체명</label><input type="text" id="bizName" value="${esc(bp.name || '')}" placeholder="예: 반짝반짝홈케어"></div>
      <div class="field" style="margin-bottom:6px"><label for="bizCat">업종·지역</label><input type="text" id="bizCat" value="${esc(bp.category || '')}" placeholder="예: 대전 에어컨청소"></div>
    </div>
    <div class="field" style="margin-bottom:6px">
      <label for="bizLink">${esc(bizLinkLabel(p))}</label>
      <input type="text" id="bizLink" value="${esc(stored)}" placeholder="${esc(bizLinkPlaceholder(p))}">
    </div>
    <div class="row tight">
      <a class="btn btn-sm btn-primary" id="bizOpen" href="${esc(target.url)}" target="_blank" rel="noopener">🔐 ${esc(target.label)} ↗</a>
      ${target.extra ? `<a class="btn btn-sm" href="${esc(target.extra.url)}" target="_blank" rel="noopener">${esc(target.extra.label)} ↗</a>` : ''}
    </div>
    <div class="tiny muted mt6" id="bizHint">${esc(target.hint)}</div>
  </div>`;
}

function bizLinkLabel(p) {
  if (p.id === 'bz-place') return '내 플레이스 ID 또는 링크';
  if (p.id === 'bz-danggn') return '당근 비즈프로필 ID 또는 링크';
  if (p.id === 'bz-home') return '내 홈페이지 주소';
  return '카카오채널·숨고 링크(선택)';
}

function bizLinkPlaceholder(p) {
  if (p.id === 'bz-place') return '예: 2047663721 또는 https://m.place.naver.com/place/…';
  if (p.id === 'bz-danggn') return '예: 3054118 또는 https://business.daangn.com/…';
  if (p.id === 'bz-home') return '예: https://내도메인.kr';
  return '예: https://pf.kakao.com/_xxxx 또는 숨고 프로필 링크';
}

/* 저장된 ID·링크에 맞는 관리·로그인 주소 */
function bizManageTarget(p, stored) {
  const s = String(stored || '').trim();
  const isUrl = /^https?:\/\//i.test(s);
  const base = (BIZ_LINKS[p.id] || [])[0];
  const manage = base ? base.url(p.name) : '';
  const label = base ? base.label : '관리페이지·로그인';
  if (p.id === 'bz-place') {
    if (isUrl) return { url: s, label: '내 플레이스 보기', hint: '입력한 링크로 바로 열립니다. 관리는 아래 [스마트플레이스 관리센터]에서 하세요.', extra: manage ? { url: manage, label: '스마트플레이스 관리센터' } : null };
    if (/^\d{6,}$/.test(s)) return { url: `https://m.place.naver.com/place/${s}`, label: '내 플레이스 보기', hint: `플레이스 ID ${s}로 공개 페이지를 엽니다. 새소식·리뷰 답글은 [스마트플레이스 관리센터]에서 로그인해 작성하세요.`, extra: manage ? { url: manage, label: '스마트플레이스 관리센터' } : null };
    return { url: manage, label: label, hint: '내 플레이스 ID(숫자)를 넣으면 공개 페이지도 바로 열 수 있습니다.' };
  }
  if (p.id === 'bz-home') {
    return { url: isUrl ? s : 'https://searchadvisor.naver.com/', label: isUrl ? '내 홈페이지 열기' : '서치어드바이저 열기', hint: '홈페이지 주소를 넣으면 바로 열립니다. 구글·빙 등록은 [현황·바로가기] 탭에서 열 수 있습니다.' };
  }
  return { url: isUrl ? s : manage, label: isUrl ? '내 페이지 열기' : label, hint: '로그인은 아래 관리페이지에서 합니다. 이 앱은 로그인 정보를 저장하지 않습니다.' };
}

function wireBizProfile(p) {
  const bp = state.bizProfile || (state.bizProfile = { name: '', category: '', links: {} });
  if (!bp.links) bp.links = {};
  const saveField = (el, key) => {
    if (!el) return;
    el.addEventListener('change', () => {
      if (key === 'link') bp.links[p.id] = el.value.trim().slice(0, 200);
      else bp[key] = el.value.trim().slice(0, 60);
      save();
      toast('업체 정보를 저장했습니다');
      if (key === 'link') renderPanel();
    });
  };
  saveField($('#bizName'), 'name');
  saveField($('#bizCat'), 'category');
  saveField($('#bizLink'), 'link');
}

/* ---- 네이버 블로그 사진 준비 ---- */
function photoBoxHtml(p) {
  return `<div class="photobox">
    <div class="row" style="justify-content:space-between">
      <b class="tiny">✍️ 글·사진 준비 <span class="muted">(사진은 기기 밖으로 전송되지 않습니다)</span></b>
      <label class="btn btn-sm" style="cursor:pointer">📷 사진 선택
        <input type="file" id="photoInput" accept="image/*" multiple class="hidden">
      </label>
    </div>
    <div class="field mt10" style="margin-bottom:6px">
      <label for="blogIdInput">네이버 블로그 ID <span class="muted">(글쓰기 바로 열기에 사용)</span></label>
      <input type="text" id="blogIdInput" placeholder="예: myblogid" value="${esc(p.channelId || '')}">
    </div>
    <div id="photoGrid" class="photo-grid"></div>
    <div id="photoHint" class="tiny muted">사진을 넣으면 본문에 [사진 1] 위치가 자동으로 배치됩니다. 순서는 ◀ ▶로 바꾸세요.</div>
  </div>`;
}

function wirePhotoBox() {
  renderPhotos();
  $('#photoInput')?.addEventListener('change', (e) => {
    const files = Array.from(e.target.files || []);
    files.forEach((f) => {
      if (!f.type.startsWith('image/')) return;
      photos.push({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, name: f.name, url: URL.createObjectURL(f) });
    });
    renderPhotos();
    toast(`${files.length}장 추가했습니다`);
  });
  $('#blogIdInput')?.addEventListener('change', (e) => {
    updatePlatform(view.field, view.pid, { channelId: e.target.value.trim() });
  });
}

function renderPhotos() {
  const grid = $('#photoGrid');
  const hint = $('#photoHint');
  if (!grid) return;
  if (!photos.length) {
    grid.innerHTML = '';
    if (hint) hint.textContent = '사진을 넣으면 본문에 [사진 1] 위치가 자동으로 배치됩니다. 순서는 ◀ ▶로 바꾸세요.';
    return;
  }
  grid.innerHTML = photos.map((ph, i) => `<figure class="ph" data-pid="${ph.id}">
      <img src="${ph.url}" alt="${esc(ph.name)}">
      <figcaption>[사진 ${i + 1}]</figcaption>
      <div class="ph-ctl">
        <button type="button" data-ph-left="${ph.id}" ${i === 0 ? 'disabled' : ''} aria-label="앞으로">◀</button>
        <button type="button" data-ph-right="${ph.id}" ${i === photos.length - 1 ? 'disabled' : ''} aria-label="뒤로">▶</button>
        <button type="button" data-ph-del="${ph.id}" aria-label="삭제">✕</button>
      </div>
    </figure>`).join('');
  if (hint) hint.textContent = `${photos.length}장 선택됨 · 본문의 [사진 N] 위치에 이 순서대로 넣으세요.`;
  $$('[data-ph-left]', grid).forEach((b) => b.addEventListener('click', () => movePhoto(b.dataset.phLeft, -1)));
  $$('[data-ph-right]', grid).forEach((b) => b.addEventListener('click', () => movePhoto(b.dataset.phRight, 1)));
  $$('[data-ph-del]', grid).forEach((b) => b.addEventListener('click', () => {
    photos = photos.filter((x) => x.id !== b.dataset.phDel);
    renderPhotos();
  }));
}

function movePhoto(id, dir) {
  const i = photos.findIndex((p) => p.id === id);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= photos.length) return;
  [photos[i], photos[j]] = [photos[j], photos[i]];
  renderPhotos();
}

/* ---- 네이버 블로그 이웃소통 ---- */
function neighborPanelHtml() {
  return `<div class="panel-title">💬 이웃소통 · 답글 도우미</div>
    <div class="panel-desc">이웃 글 내용이나 내 블로그에 달린 댓글을 붙여넣으면, 진정성 있는 댓글/답글을 만들어 드립니다. 여러 글을 한 번에 붙여넣으면 글마다 따로 만들어 드립니다.</div>
    <div class="notice" style="margin-bottom:10px"><span>🔒</span><span class="tiny"><b>웹앱 보안상 네이버 로그인 · 이웃글 자동 수집(크롤링) · 자동 전송은 지원하지 않습니다.</b><br>이웃 새글 열기 → 글 복사 → 여기 붙여넣기 → 맞춤 댓글 생성 → [복사]해서 네이버에 붙여넣기 순서로 진행해 주세요.</span></div>
    <div class="seg" id="neighborKind" style="margin-bottom:10px">
      <button type="button" data-kind="comment" aria-pressed="true">이웃 글에 댓글</button>
      <button type="button" data-kind="reply" aria-pressed="false">내 글 댓글에 답글</button>
    </div>
    <div class="field">
      <label for="neighborText">글/댓글 붙여넣기 <span class="muted">(여러 글은 --- 또는 빈 줄 두 번으로 구분)</span></label>
      <textarea id="neighborText" rows="6" placeholder="이웃 글 내용을 그대로 붙여넣으세요.&#10;여러 글을 넣으면 【글 1】【글 2】로 나뉘어 각각 댓글이 나옵니다."></textarea>
    </div>
    <div class="row">
      <button class="btn btn-primary" id="neighborRun" type="button">✍️ 맞춤 댓글 만들기</button>
    </div>
    <div class="loader" id="nLoader"><span class="spin"></span><span>문장을 다듬는 중…</span></div>
    <div class="result" id="nResult"></div>
    <div class="hr"></div>
    <div class="row tight">
      <a class="btn btn-sm" href="https://section.blog.naver.com/" target="_blank" rel="noopener">이웃 새글 열기 ↗</a>
      <a class="btn btn-sm" href="https://blog.naver.com/MyBlog.naver" target="_blank" rel="noopener">내 블로그 ↗</a>
    </div>
    <div class="tiny muted mt6">댓글 도배로 보이지 않게 하루 5~10개 이내로, 글을 실제로 읽고 남기세요.</div>`;
}

/* 여러 글 붙여넣기 → 글 단위로 나누기 (---, ===, [글 N], 빈 줄 두 번) */
function splitNeighborPosts(text) {
  const raw = String(text || '').trim().slice(0, 4000);
  if (!raw) return [];
  const clean = (arr) => arr.map((s) => s.trim()).filter((s) => s.length > 1).slice(0, 5);
  let parts = raw.split(/\n\s*(?:-{3,}|={3,}|\[\s*글\s*\d+\s*\])\s*\n/);
  if (parts.length < 2) parts = raw.split(/\n{3,}/);
  const list = clean(parts);
  return list.length ? list : [raw];
}

function neighborResultHtml(data, mode, count) {
  const tag = `<span class="tag ${mode === 'live' ? 'badge-live' : 'badge-demo'}">${mode === 'live' ? 'AI 실시간' : '데모'}</span>`;
  const items = Array.isArray(data.items) && data.items.length
    ? data.items
    : [{ label: '', point: data.point || '', replies: Array.isArray(data.replies) ? data.replies : [] }];
  const blocks = items.map((it, i) => {
    const replies = (it.replies || []).slice(0, 4);
    const head = items.length > 1 ? `글 ${i + 1}${it.label ? ` · ${esc(it.label)}` : ''}` : '댓글';
    return `<div class="blk">
      <div class="bh"><b>${head}</b><div class="right"><span class="tiny muted">${replies.length}안</span></div></div>
      <div class="bb">
        ${it.point ? `<div class="tiny muted" style="margin-bottom:6px">포인트: ${esc(it.point)}</div>` : ''}
        ${replies.map((r, j) => `<div class="neighbor-reply">
          <div class="md"><p>${esc(r)}</p></div>
          <button class="btn btn-sm btn-ghost" data-copy-text="${esc(r)}" data-copy-label="${items.length > 1 ? `글 ${i + 1} ` : ''}${j + 1}안 복사" type="button">복사</button>
        </div>`).join('')}
      </div>
    </div>`;
  }).join('');
  return `<div class="result-head"><h4>💬 ${items.length > 1 ? `글 ${items.length}개 · ` : ''}맞춤 댓글</h4><div class="right">${tag}</div></div>
    ${blocks}
    ${data.guide ? `<div class="notice"><span>💡</span><span>${esc(data.guide)}</span></div>` : ''}
    ${data.caution ? `<div class="tiny muted mt6">${esc(data.caution)}</div>` : ''}`;
}

function wireNeighbor() {
  let kind = 'comment';
  $$('#neighborKind button').forEach((b) => b.addEventListener('click', () => {
    kind = b.dataset.kind;
    $$('#neighborKind button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  }));
  $('#neighborRun').addEventListener('click', async () => {
    const text = $('#neighborText').value.trim();
    if (!text) { toast('글 내용을 붙여넣어 주세요'); return; }
    const chunks = splitNeighborPosts(text);
    if (!chunks.length) { toast('글 내용을 붙여넣어 주세요'); return; }
    const multi = chunks.length > 1;
    const perPost = multi ? 2 : 3;
    $('#neighborRun').disabled = true;
    $('#nLoader').classList.add('show');
    $('#nResult').classList.remove('show');
    try {
      const prompt = `[종류] ${kind === 'reply' ? '내 블로그 글에 달린 댓글에 답글' : '이웃 블로그 글에 남길 댓글'}
[원문] ${multi ? `서로 다른 글 ${chunks.length}개가 [글 N] 표시로 나뉘어 있다. 글마다 따로 댓글을 만들어라.` : ''}
${multi ? chunks.map((c, i) => `[글 ${i + 1}] ${c}`).join('\n\n') : text}
[요청] ${multi ? '각 글마다' : ''} 진정성 있는 한국어 댓글 ${perPost}안. 각 2~3문장. 그 글에만 나온 구체적인 내용 한 가지를 꼭 언급. 상투적 인사·아부·이모지 남발 금지. 홍보·링크 금지. ${multi ? '글끼리 문장을 돌려쓰지 말 것.' : ''}
[스키마] ${multi
    ? `{"items":[{"label":"그 글 요약(10자 내외)","point":"언급한 구체적 포인트","replies":["1안","2안"]}],"guide":"잘 쓰는 팁 1문장","caution":"주의 1문장"}`
    : `{"replies":["1안","2안","3안"],"point":"이 글에서 잡은 구체적 포인트","guide":"잘 쓰는 팁 1문장","caution":"주의 1문장"}`}`;
      const demo = () => (multi
        ? {
          items: chunks.map((c, i) => {
            const d = demoNeighbor({ text: c, kind });
            return { label: (c.replace(/\s+/g, ' ').slice(0, 10) || `글 ${i + 1}`), point: '', replies: d.replies.slice(0, 2) };
          }),
          guide: '상대 글에서 구체적인 한 가지를 언급하면 진정성 있게 읽힙니다.',
          caution: '댓글 도배로 보이지 않게 하루 5~10개 이내로, 글을 실제로 읽고 남기세요.'
        }
        : demoNeighbor({ text, kind }));
      const { data, mode } = await askJson({ system: '너는 네이버 블로그 이웃소통을 잘하는 작가다. 과장·아부 없이 진솔한 한국어 존댓말을 쓴다.', prompt, demo });
      $('#nResult').innerHTML = neighborResultHtml(data, mode, chunks.length);
      $('#nResult').classList.add('show');
      const firstReplies = Array.isArray(data.items)
        ? (data.items.flatMap((it) => it.replies || []))
        : (Array.isArray(data.replies) ? data.replies : []);
      addLog({ field: view.field, pid: view.pid, platformName: findPlatform(view.field, view.pid)?.name || '', action: kind === 'reply' ? '댓글 답글' : '이웃 댓글', title: `${multi ? `${chunks.length}개 글 · ` : ''}${firstReplies[0]?.slice(0, 50) || '댓글'}`, text: firstReplies.join('\n\n') });
    } catch (e) {
      $('#nResult').innerHTML = errorNotice(e.message);
      $('#nResult').classList.add('show');
    } finally {
      $('#neighborRun').disabled = false;
      $('#nLoader').classList.remove('show');
    }
  });
}

function panelDesc() {
  const f = view.field;
  const p = findPlatform(f, view.pid);
  if (currentAction === 'topic') {
    if (f === 'giveaway') {
      return '지금 실제로 응모할 수 있는 체험단·경품·협찬 공고를 찾아 <b>제품 · 응모 방법 · 마감일</b>까지 카드로 정리합니다. 마음에 드는 건 [📌 응모 장부에 담기]로 현황판 D-Day에 넣으세요.';
    }
    if (f === 'biz') {
      return `${p.name}에 이번 주 바로 올릴 <b>소재·키워드 5개</b>를 뽑습니다. 지역명(대전·세종·유성구 등)과 서비스명을 조합해 검색 유입을 노리고, 각 카드에서 바로 글·답글 쓰기로 넘어갑니다.`;
    }
    return `${p.name}에서 오늘 바로 만들 수 있는 주제 5개를 뽑습니다. 비워두면 플랫폼 성격에 맞춰 제안합니다.`;
  }
  if (currentAction === 'write') {
    const map = {
      biz: '새소식·공지 · 리뷰 답글 · 견적/상담 문안 · 홈페이지 SEO 본문까지, 이 채널 문체와 길이에 맞춰 씁니다.',
      youtube: isMusicPlatform(p) ? 'Suno 스타일 프롬프트(영문) · 가사/무드 · 1시간 트랙리스트 · 배경 프롬프트 · 유튜브 제목·설명·태그까지.' : '후킹 3안 · 컷별 장면표 · 대본 · 제목 · #태그 15개 · 고정댓글까지 한 번에.',
      shop: '후킹 포인트 3 · 단점 1가지 · 짧은/긴 전환 카피 · 해시태그.',
      giveaway: '지원 한마디 + 후기 초안(공정위 문구 포함).',
      sns: p.id === 'sn-threads' ? '스레드용 짧은 연속글 3~4개 + 댓글 유도.'
        : p.id === 'sn-instagram' ? '릴스 캡션 · 해시태그 20개 · 저장 유도 CTA.'
        : p.id === 'sn-tistory' ? 'SEO 제목 · 메타 디스크립션 · H2 구조 본문 · 태그 10개.'
        : '제목 3안 · 본문(소제목) · 사진 배치 · #태그 15개.'
    };
    return map[f] || '플랫폼 문체에 맞춰 바로 올릴 수 있는 원고를 만듭니다.';
  }
  return currentAction === 'bench'
    ? (f === 'biz'
      ? `지금 ${p.name}에서 상위노출·반응 좋은 업체들의 공통 공식(제목 구조 · 키워드 배치 · 사진 · 후기 답글)을 뽑아 우리가 바로 베낄 포인트로 정리합니다.`
      : `지금 ${p.name}에서 반응 좋은 계정·콘텐츠의 공통 패턴과 벤치마킹 포인트를 뽑습니다.${view.field === 'youtube' && ytReady() ? ' 실제 유튜브 데이터도 함께 조회합니다.' : ''}`)
    : '';
}

function inputLabel() {
  if (currentAction === 'bench') return '주제 (선택 — 비우면 플랫폼 이름으로 분석)';
  if (currentAction === 'topic' && view.field === 'giveaway') return '찾고 싶은 품목·지역 (선택)';
  return '주제 · 키워드 (선택)';
}
function inputPlaceholder() {
  const f = view.field;
  if (currentAction === 'bench') return '예: 겨울 가전 관리, 자취 살림';
  if (currentAction === 'topic' && f === 'giveaway') return '예: 가습기, 캡슐세제, 대전 맛집 (비우면 전체 카테고리)';
  return f === 'youtube' ? '예: 겨울에 에어컨 안 켜도 곰팡이 생기는 이유'
    : f === 'biz' ? '예: 유성구 원룸 에어컨청소, 4way 냄새'
    : f === 'sns' ? '예: 원룸 곰팡이 제거 후기'
    : f === 'shop' ? '예: 무선 미니 가습기'
    : '예: 캡슐세제 체험단';
}
function runLabel() {
  if (currentAction === 'topic') return view.field === 'giveaway' ? '🎯 응모 공고 찾기' : view.field === 'biz' ? '🔎 소재·키워드 찾기' : '🔎 소재 5개 뽑기';
  if (currentAction === 'write') {
    const p = findPlatform(view.field, view.pid);
    if (view.field === 'youtube' && isMusicPlatform(p)) return '🎵 곡·플레이리스트 만들기';
    if (view.field === 'youtube') return '✍️ 대본·장면표 만들기';
    return '✍️ 원고 생성';
  }
  return view.field === 'biz' ? '🔥 상위노출 분석' : '🔥 레퍼런스 분석';
}

function extraFields() {
  if (view.field !== 'youtube' || currentAction !== 'write') return '';
  if (isMusicPlatform(findPlatform(view.field, view.pid))) return '';
  return `<div class="field"><label for="pLen">길이</label>
    <select id="pLen">
      <option value="50">쇼츠 45~55초 (저작권 안전)</option>
      <option value="60">쇼츠 60초</option>
      <option value="90">숏폼 90초</option>
      <option value="long">롱폼 8~12분</option>
    </select></div>`;
}

/* ---------------- 실행 ---------------- */
async function withDemo(fn) {
  const prev = state.settings.mode;
  state.settings.mode = 'demo';
  try { return await fn(); } finally { state.settings.mode = prev; }
}

function showPanelError(err) {
  const isNoKey = err?.name === 'NoKeyError';
  const html = isNoKey
    ? `<div class="notice warn"><span>🔑</span><span><b>실전 모드인데 API 키가 없습니다.</b><br>설정실에서 무료 Gemini 키를 넣으면 100% 실제 AI로 돌아갑니다. 지금은 데모로 미리 볼 수 있습니다.</span></div>
       <div class="row"><button class="btn btn-sm btn-primary" data-fallback type="button">데모로 보기</button><button class="btn btn-sm btn-ghost" data-goto-settings type="button">키 넣으러 가기</button></div>`
    : `${errorNotice(err?.message || '요청에 실패했습니다.', '<span class="tiny">잠시 후 다시 시도하거나, 설정실에서 다른 제공자 키를 넣어 보세요.</span>')}
       <div class="row"><button class="btn btn-sm" data-fallback type="button">데모 결과로 보기</button><button class="btn btn-sm btn-ghost" data-goto-settings type="button">설정실</button></div>`;
  const res = $('#pResult');
  res.innerHTML = html;
  res.classList.add('show');
  $$('[data-fallback]', res).forEach((b) => b.addEventListener('click', () => withDemo(() => runAction(currentAction))));
  $$('[data-goto-settings]', res).forEach((b) => b.addEventListener('click', () => { location.hash = '#settings'; }));
}

async function runAction(kind) {
  const p = findPlatform(view.field, view.pid);
  if (!p) return;
  const input = inputValue();
  const loader = $('#pLoader');
  const res = $('#pResult');
  const btn = $('#pRun');
  if (btn) btn.disabled = true;
  if (loader) { loader.classList.add('show'); const t = $('#pLoaderText'); if (t) t.textContent = kind === 'topic' ? (view.field === 'giveaway' ? '응모 공고를 검색하는 중…' : '소재를 고르는 중…') : kind === 'write' ? '원고를 쓰는 중…' : '레퍼런스를 비교하는 중…'; }
  if (res) { res.classList.remove('show'); res.innerHTML = ''; }

  try {
    let html = '';
    if (kind === 'topic') html = view.field === 'giveaway' ? await runGiveaway(p, input) : await runTopic(p, input);
    else if (kind === 'write') html = await runWrite(p, input);
    else html = await runBench(p, input);

    setCache(html);
    if (res) { res.innerHTML = html; res.classList.add('show'); }
    wireResultExtras();
  } catch (err) {
    console.warn(err);
    showPanelError(err);
  } finally {
    if (btn) btn.disabled = false;
    if (loader) loader.classList.remove('show');
  }
}

/* --- 1. 소재 찾기 --- */
async function runTopic(p, input) {
  const field = view.field;
  const bp = state.bizProfile || {};
  const bizHint = field === 'biz' && (bp.name || bp.category)
    ? `\n[업체 정보] ${bp.name || ''}${bp.category ? ` · ${bp.category}` : ''} — 업체명·지역을 제목과 첫 문장에 자연스럽게 반영하라.`
    : '';
  const prompt = `[지시] ${p.name}에서 오늘 바로 만들 수 있는 소재 5개를 뽑아라.${bizHint}
[조건] 서로 각도와 형식이 겹치지 않게. 최근 한국 사용자 반응 기준. 실험적이기보다 바로 실행 가능한 것.
${input ? `[사용자 키워드] ${input}` : `[플랫폼 설명] ${p.desc || ''}`}
[스키마] {"summary":"한 줄 진단(2문장 이내)","topics":[{"title":"제목 또는 주제","angle":"접근 각도","why":"왜 지금 먹히는지","format":"형식·길이","hook":"첫 문장 또는 첫 컷"}]}`;
  const { data, mode } = await askJson({ system: systemFor(field, p), prompt, demo: () => demoTopics({ platform: p, field, input: input || SAMPLES[field] }) });

  const topics = Array.isArray(data.topics) ? data.topics.slice(0, 6) : [];
  const writeLabel = field === 'youtube' ? '✍️ 대본·장면표 바로 만들기' : '✍️ 이 소재로 쓰기';
  const blocks = topics.map((t, i) => `
    <div class="blk">
      <div class="bh"><b>소재 ${i + 1}</b><div class="right">
        <button class="btn btn-sm btn-ghost" data-copy-text="${esc(copyTextOfTopic(t))}" data-copy-label="소재 ${i + 1} 복사">복사</button>
      </div></div>
      <div class="bb">
        <div style="font-weight:800;font-size:14px;margin-bottom:3px">${esc(t.title || '')}</div>
        <div class="tiny muted" style="margin-bottom:7px">${esc(t.format || '')}${t.angle ? ` · ${esc(t.angle)}` : ''}</div>
        ${t.hook ? `<div class="md"><p><strong>첫 문장</strong> ${esc(t.hook)}</p></div>` : ''}
        ${t.why ? `<div class="md small"><p class="muted">${esc(t.why)}</p></div>` : ''}
        <button class="btn btn-sm btn-primary btn-block" style="margin-top:9px" type="button" data-write-from="${esc(writeTextOfTopic(t))}" data-write-label="소재 ${i + 1}">${writeLabel}</button>
      </div>
    </div>`).join('');

  const text = topics.map((t, i) => `${i + 1}. ${t.title}\n   - 각도: ${t.angle}\n   - 왜: ${t.why}\n   - 형식: ${t.format}\n   - 첫 문장: ${t.hook}`).join('\n\n');
  logEntry('소재 찾기', topics[0]?.title || '소재', text);
  return resultShell('🔍 오늘의 소재 5개', data.summary, blocks, text, mode);
}

/* 소재 카드 → 글·대본 쓰기 주제칸에 넣을 한 줄 재료 */
function writeTextOfTopic(t) {
  // 데모는 문장을 그대로 복사해 쓰므로 제목만, 실전은 맥락까지 넘긴다
  if (resolveMode() === 'demo') return String(t.title || '').slice(0, 120);
  return [t.title, t.hook ? `첫 문장: ${t.hook}` : '', t.angle ? `각도: ${t.angle}` : '', t.format ? `형식: ${t.format}` : '']
    .filter(Boolean).join(' / ').slice(0, 300);
}

function copyTextOfTopic(t) {
  return `${t.title}\n- 각도: ${t.angle || ''}\n- 왜: ${t.why || ''}\n- 형식: ${t.format || ''}\n- 첫 문장: ${t.hook || ''}`;
}

/* --- 1-2. 응모·협찬: 실제 공고·경품 찾기 (구글 검색 그라운딩) --- */
async function runGiveaway(p, input) {
  const kw = String(input || '').trim();
  const kindText = p.id === 'gw-free' ? '무료 체험단(제품·매장 방문형)' : p.id === 'gw-prize' ? '경품 응모 이벤트' : '브랜드·제품 협찬 모집';
  const prompt = `[오늘] ${dateKey()} (한국 기준)
[지시] ${kindText} — 지금 실제로 응모할 수 있는 공고를 구글 검색으로 찾아 정리하라.
[조건] 마감이 지난 공고는 반드시 제외. 마감일이 명확한 것 우선. ${kw ? `가능하면 "${kw}" 관련으로.` : '카테고리를 넓게 섞어서.'} 5~6개, 서로 다른 주최.
[항목] 각 공고마다: 어떤 제품·경품인지 / 어디서 응모하는지(사이트·플랫폼명) / 어떻게 응모하는지(조건·방법·필요한 계정) / 마감일 / 발표일(모르면 빈문자) / 공고 URL(확인된 것만, 모르면 빈문자)
[주의] 확인되지 않은 공고를 지어내지 말 것. 상시 모집은 deadline을 "상시"로.
[스키마] {"summary":"한 줄 진단","events":[{"product":"제품·경품명","brand":"브랜드·주최","type":"체험단|경품|협찬","where":"응모 사이트·경로","how":"응모 조건·방법","deadline":"YYYY-MM-DD 또는 상시","announce":"발표일 또는 빈칸","url":"공고 URL 또는 빈칸","searchQuery":"검색어"}],"note":"주의 한 줄"}`;

  const { data, mode, grounded, sources } = await askJson({
    system: systemFor('giveaway', p),
    prompt,
    maxTokens: 2600,
    useSearch: true,
    demo: () => demoGiveawayEvents({ kind: p.id, input: kw })
  });

  const events = Array.isArray(data.events) ? data.events.slice(0, 8) : [];
  const blocks = events.map((ev, i) => {
    const sq = String(ev.searchQuery || `${ev.brand || ''} ${ev.product || ''} ${p.id === 'gw-prize' ? '경품 이벤트' : p.id === 'gw-brand' ? '협찬 모집' : '체험단 모집'} 응모`).trim();
    const link = /^https?:\/\//i.test(String(ev.url || '')) ? String(ev.url) : `https://search.naver.com/search.naver?query=${encodeURIComponent(sq)}`;
    const dl = normIsoDate(ev.deadline);
    const dd = dl ? dday(dl) : null;
    const saveTitle = `${ev.type ? `[${ev.type}] ` : ''}${ev.product || '공고'}${ev.deadline ? ` (마감 ${ev.deadline})` : ''}`.slice(0, 110);
    const writeText = [`[${ev.type || '응모'}] ${ev.product || ''}`, ev.brand ? `주최: ${ev.brand}` : '', ev.where ? `응모처: ${ev.where}` : '', ev.how ? `응모: ${ev.how}` : '', ev.deadline ? `마감: ${ev.deadline}` : ''].filter(Boolean).join(' / ').slice(0, 300);
    return `<div class="blk">
      <div class="bh"><b>${esc(ev.type || '응모')} ${i + 1}</b><div class="right">${dd ? `<span class="dday ${dd.cls}">${dd.label}</span>` : '<span class="tiny muted">마감 확인</span>'}</div></div>
      <div class="bb">
        <div class="ref-ch-name">${esc(ev.product || '제품·경품 미확인')}</div>
        <div class="tiny muted">${esc(ev.brand || '')}${ev.where ? ` · ${esc(ev.where)}` : ''}</div>
        <dl class="ev-dl">
          <dt>응모 방법</dt><dd>${esc(ev.how || '공고에서 확인 필요')}</dd>
          <dt>마감</dt><dd>${esc(ev.deadline || '공고 확인 필요')}${ev.announce ? ` · 발표 ${esc(ev.announce)}` : ''}</dd>
        </dl>
        <div class="row tight" style="margin-top:10px">
          <a class="btn btn-sm" href="${esc(link)}" target="_blank" rel="noopener">🔗 응모 페이지/검색 열기 ↗</a>
          <button class="btn btn-sm btn-ghost" type="button" data-gw-save data-gw-title="${esc(saveTitle)}" data-gw-date="${esc(dl)}" data-gw-link="${esc(link)}">📌 응모 장부에 담기</button>
          <button class="btn btn-sm btn-primary" type="button" data-write-from="${esc(writeText)}">✍️ 지원 멘트 쓰기</button>
        </div>
      </div>
    </div>`;
  }).join('');

  const plain = events.map((ev, i) => `${i + 1}. [${ev.type || '응모'}] ${ev.product || ''} (${ev.brand || ''})\n - 응모: ${ev.where || ''} / ${ev.how || ''}\n - 마감: ${ev.deadline || ''}${ev.announce ? ` / 발표: ${ev.announce}` : ''}`).join('\n\n');
  logEntry('공고·경품 찾기', events[0]?.product || '응모 공고', plain);

  const srcNote = (sources && sources.length)
    ? `<div class="notice mt10"><span>🔗</span><span class="tiny">검색 출처: ${sources.slice(0, 5).map((u, i) => `<a href="${esc(u)}" target="_blank" rel="noopener">[${i + 1}]</a>`).join(' ')} · Gemini 구글 검색 그라운딩 결과</span></div>`
    : '';
  const fallbackNote = !grounded && mode === 'live'
    ? `<div class="tiny muted mt6">이번 답변은 실시간 검색 없이 만들었습니다. 공고 링크로 마감일·조건을 꼭 확인하세요.</div>`
    : '';

  const ev0 = events[0];
  const ctx0 = ev0 ? {
    applyUrl: /^https?:\/\//i.test(String(ev0.url || '')) ? String(ev0.url) : `https://search.naver.com/search.naver?query=${encodeURIComponent(String(ev0.searchQuery || `${ev0.brand || ''} ${ev0.product || ''}`).trim())}`,
    gwTitle: `[${ev0.type || '응모'}] ${ev0.product || '공고'}${ev0.deadline ? ` (마감 ${ev0.deadline})` : ''}`.slice(0, 110),
    gwDate: normIsoDate(ev0.deadline)
  } : {};
  return resultShell('🎯 지금 응모 가능한 공고', data.summary, `<div class="ref-channels" style="display:block">${blocks || '<div class="empty">공고를 찾지 못했습니다. 품목을 바꿔 다시 시도해 보세요.</div>'}</div>${srcNote}${fallbackNote}`, plain, mode, data.note, ctx0);
}

/* --- 2. 글·대본 --- */
async function runWrite(p, input) {
  const field = view.field;
  const demoInput = input || SAMPLES[field] || p.name;
  let schema;
  let demoFn;
  if (field === 'youtube' && isMusicPlatform(p)) {
    schema = `{"titles":["플레이리스트 제목 3안"],"mood":"분위기·계기 설명(한국어 2줄)","sunoStyle":"Suno 스타일 프롬프트 한 줄(영문, 장르·악기·템포·분위기·instrumental)","sunoTags":["장르 추천 태그 5개"],"lyrics":"가사(잔잔한 1절~후렴구, 연주곡이면 빈 문자열)","tracks":[{"no":1,"name":"트랙명","length":"3:00","vibe":"분위기"}],"imagePrompt":"배경 이미지 프롬프트(영문, 16:9)","videoPrompt":"배경 영상 프롬프트(영문, 클링용 짧은 문장)","youtube":{"title":"유튜브 제목","description":"유튜브 설명(트랙리스트 포함)","tags":["#태그 15개"]},"note":"저작권 주의 1가지"}`;
    demoFn = () => demoMusicWrite({ topic: demoInput, platform: p });
  } else if (field === 'youtube') {
    schema = `{"hook":{"lines":["0~2초 대사 3안"],"visual":"첫 프레임 지시"},"scenes":[{"cut":1,"time":"0:00-0:02","visual":"화면","narration":"나레이션·자막","sound":"사운드"}],"script":"전체 대본(줄바꿈 포함)","titles":["제목 3개"],"tags":["#태그 15개"],"pinnedComment":"고정댓글 질문","meta":{"length":"총 길이","cta":"유도 문장","note":"제작 주의 1가지"}}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput, preset: $('#pLen')?.value || '50' });
  } else if (field === 'shop') {
    schema = `{"product":"정리된 상품명","hooks":[{"point":"후킹 포인트","line":"한 줄 카피"}],"weakness":{"point":"단점 1가지","handle":"단점을 다루는 방법"},"copyShort":"릴스·스토리용 2~3문장","copyLong":"블로그·상세 5~6문장","hashtags":["#태그"],"cta":"구매 유도 문장"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (field === 'giveaway') {
    schema = `{"intro":"지원 자기소개 3~4문장","reasons":["지원 동기 3개"],"plan":"콘텐츠 계획 3단계","closing":"마무리 한 줄","reviewDraft":{"title":"후기 제목","body":"후기 초안(공정위 문구 포함)"}}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (p.id === 'sn-threads') {
    schema = `{"posts":[{"text":"짧은 글 3~4개(줄바꿈 포함)"}],"tags":["#태그 1~2개"],"replyBait":"댓글 유도 문장","note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (p.id === 'sn-instagram') {
    schema = `{"hook":"첫 줄 후킹","caption":"캡션 전체(줄바꿈 포함)","hashtags":["#해시태그 20개"],"altText":"이미지 대체 텍스트","cta":"저장 유도 문장","note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (p.id === 'sn-tistory') {
    schema = `{"title":"제목","seoTitle":"SEO 제목","metaDescription":"메타 디스크립션(80~150자)","intro":"도입 3줄 요약","body":"본문 마크다운(## 소제목, 표 포함)","tags":["#태그 10개"],"faq":[{"q":"질문","a":"답변"}],"note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (p.id === 'sn-blog') {
    const n = Math.max(photos.length, 6);
    schema = `{"titles":["제목 3개"],"meta":{"keyword":"핵심 키워드","length":"예상 글자수","photos":${n}},"body":"본문 마크다운(## 소제목 5개, 경험담 포함). 문단 사이에 [사진 1]부터 [사진 ${n}]까지 마커를 정확히 넣어라","photoPlan":[{"after":"넣을 위치","shot":"사진 설명","caption":"캡션"}],"tags":["#태그 15개"],"note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  } else if (field === 'biz') {
    schema = `{"titles":["공지·글 제목 3개"],"body":"본문 마크다운(플레이스 새소식이면 300~500자 짧은 글, 블로그·홈페이지면 ## 소제목 4개로 긴 글)","tags":["#키워드·태그 10개"],"cta":"예약·문의 유도 한 줄","note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  }

  if (!schema) {
    schema = `{"titles":["제목 3개"],"body":"본문 마크다운(## 소제목 4~5개)","tags":["#태그 10개"],"note":"주의 1가지"}`;
    demoFn = () => demoWrite({ platform: p, field, input: demoInput });
  }

  const lenHint = field === 'youtube' ? `\n[길이] ${$('#pLen')?.selectedOptions?.[0]?.textContent || '쇼츠 50초'}` : '';
  const musicHint = field === 'youtube' && isMusicPlatform(p)
    ? '\n[음악 채널] 대본 대신 Suno에 그대로 붙여넣을 영문 스타일 프롬프트, 분위기 설명, 1시간 분량 트랙리스트(12~15곱), 배경 이미지·영상 프롬프트, 유튜브 제목·설명·태그를 만들어라. 기존 곡을 복제하지 말고 분위기만 묘사하라(저작권 안전).'
    : '';
  const photoHint = p.id === 'sn-blog' && photos.length ? `\n[사진] ${photos.length}장이 준비되어 있습니다. 본문에 [사진 1]~[사진 ${photos.length}] 위치를 표시하세요. 사진 설명은 파일명을 참고하세요: ${photos.map((x, i) => `[사진 ${i + 1}] ${x.name}`).join(', ')}` : '';
  const prompt = `[지시] ${p.name}에 바로 올릴 결과물을 만들어라.${musicHint}${field === 'youtube' && isMusicPlatform(p) ? '' : lenHint}${photoHint}
[주제] ${input || p.desc || p.name}
[조건] 실제로 올릴 수 있는 완성도. 광고 문구가 아니라 사람이 쓴 것처럼. 한국어.
[스키마] ${schema}`;
  const { data, mode } = await askJson({ system: systemFor(field, p), prompt, maxTokens: 3000, demo: demoFn });
  const html = renderWrite(p, field, data, mode);
  const plain = writePlain(p, field, data);
  logEntry('글·대본', writeTitle(data, field), plain);
  return html;
}

function writeTitle(d, field) {
  if (field === 'youtube') return d.titles?.[0] || '영상 패키지';
  if (field === 'shop') return d.product || '상품 카피';
  if (field === 'giveaway') return d.reviewDraft?.title || '지원 문구';
  return d.title || d.titles?.[0] || d.hook || '원고';
}

function writePlain(p, field, d) {
  const L = [];
  const add = (k, v) => { if (v) L.push(`[${k}]\n${v}`); };
  if (field === 'youtube' && isMusicPlatform(p)) {
    add('제목', (d.titles || []).join(' / '));
    add('분위기', d.mood);
    add('Suno 프롬프트', d.sunoStyle);
    add('Suno 태그', (d.sunoTags || []).join(', '));
    add('가사', d.lyrics);
    add('트랙리스트', (d.tracks || []).map((t) => `${t.no}. ${t.name} (${t.length}) — ${t.vibe || ''}`).join('\n'));
    add('배경 이미지 프롬프트', d.imagePrompt);
    add('배경 영상 프롬프트', d.videoPrompt);
    add('유튜브', [d.youtube?.title, d.youtube?.description, (d.youtube?.tags || []).join(' ')].filter(Boolean).join('\n'));
    return L.join('\n\n');
  }
  if (field === 'youtube') {
    add('후킹', (d.hook?.lines || []).map((x, i) => `${i + 1}) ${x}`).join('\n'));
    add('첫 프레임', d.hook?.visual);
    add('장면표', (d.scenes || []).map((s) => `${s.cut}. ${s.time} | ${s.visual} | ${s.narration} | ${s.sound}`).join('\n'));
    add('대본', d.script);
    add('제목', (d.titles || []).join(' / '));
    add('태그', (d.tags || []).join(' '));
    add('고정댓글', d.pinnedComment);
    return L.join('\n\n');
  }
  if (field === 'shop') {
    add('상품', d.product);
    add('후킹 포인트', (d.hooks || []).map((h) => `- ${h.point}: ${h.line}`).join('\n'));
    add('단점', `${d.weakness?.point || ''}\n대응: ${d.weakness?.handle || ''}`);
    add('짧은 카피', d.copyShort);
    add('긴 카피', d.copyLong);
    add('해시태그', (d.hashtags || []).join(' '));
    add('CTA', d.cta);
    return L.join('\n\n');
  }
  if (field === 'giveaway') {
    add('지원 자기소개', d.intro);
    add('지원 동기', (d.reasons || []).map((r) => `- ${r}`).join('\n'));
    add('콘텐츠 계획', d.plan);
    add('마무리', d.closing);
    if (d.reviewDraft) add('후기 초안', `${d.reviewDraft.title}\n\n${d.reviewDraft.body}`);
    return L.join('\n\n');
  }
  if (p.id === 'sn-threads') {
    add('스레드 글', (d.posts || []).map((x, i) => `(${i + 1}/${(d.posts || []).length})\n${x.text}`).join('\n\n'));
    add('태그', (d.tags || []).join(' '));
    add('댓글 유도', d.replyBait);
    return L.join('\n\n');
  }
  if (p.id === 'sn-instagram') {
    add('캡션', d.caption);
    add('해시태그', (d.hashtags || []).join(' '));
    add('대체 텍스트', d.altText);
    return L.join('\n\n');
  }
  if (p.id === 'sn-tistory') {
    add('제목', d.title); add('SEO 제목', d.seoTitle); add('메타', d.metaDescription);
    add('도입', d.intro); add('본문', d.body); add('태그', (d.tags || []).join(' '));
    add('FAQ', (d.faq || []).map((f) => `Q. ${f.q}\nA. ${f.a}`).join('\n'));
    return L.join('\n\n');
  }
  if (field === 'biz') {
    add('제목', (d.titles || []).join(' / '));
    add('본문', d.body);
    add('키워드·태그', (d.tags || []).join(' '));
    add('예약·문의 유도', d.cta);
    return L.join('\n\n');
  }
  add('제목', (d.titles || []).join(' / '));
  add('본문', d.body);
  add('사진 배치', (d.photoPlan || []).map((x) => `- ${x.after}: ${x.shot} (${x.caption})`).join('\n'));
  add('태그', (d.tags || []).join(' '));
  return L.join('\n\n');
}

function blk(label, inner, copyValue) {
  return `<div class="blk">
    <div class="bh"><b>${esc(label)}</b><div class="right">
      ${copyValue ? `<button class="btn btn-sm btn-ghost" data-copy-text="${esc(copyValue)}" data-copy-label="${esc(label)} 복사">복사</button>` : ''}
    </div></div>
    <div class="bb">${inner}</div>
  </div>`;
}

function renderWrite(p, field, d, mode) {
  const parts = [];
  const ctx = {};
  if (field === 'youtube' && isMusicPlatform(p)) {
    const tracks = d.tracks || [];
    parts.push(blk('플레이리스트 제목 3안', `<div class="md">${(d.titles || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.titles || []).join('\n')));
    if (d.mood) parts.push(blk('분위기·계기', `<div class="md"><p>${esc(d.mood)}</p></div>`, d.mood));
    parts.push(blk('🎧 Suno 스타일 프롬프트 (영문)', `<div class="md"><p style="font-family:ui-monospace,monospace;font-size:12.5px">${esc(d.sunoStyle || '')}</p>${(d.sunoTags || []).length ? `<div class="pill-list mt6">${(d.sunoTags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>` : ''}</div>`, d.sunoStyle || ''));
    if (d.lyrics) parts.push(blk('가사', `<div class="md">${esc(d.lyrics).replace(/\n/g, '<br>')}</div>`, d.lyrics));
    if (tracks.length) {
      parts.push(blk(`1시간 트랙리스트 (${tracks.length}곡)`, `<div class="table-wrap"><table><thead><tr><th>#</th><th>트랙</th><th>길이</th><th>분위기</th></tr></thead><tbody>${tracks.map((t) => `<tr><td class="num">${esc(t.no)}</td><td>${esc(t.name || '')}</td><td class="num">${esc(t.length || '')}</td><td class="tiny muted">${esc(t.vibe || '')}</td></tr>`).join('')}</tbody></table></div>`, tracks.map((t) => `${t.no}. ${t.name} (${t.length}) — ${t.vibe || ''}`).join('\n')));
    }
    parts.push(blk('🎨 배경 이미지 프롬프트 (영문)', `<div class="md"><p style="font-family:ui-monospace,monospace;font-size:12.5px">${esc(d.imagePrompt || '')}</p>${d.videoPrompt ? `<p class="tiny muted" style="margin-top:7px">영상: ${esc(d.videoPrompt)}</p>` : ''}</div>`, [d.imagePrompt, d.videoPrompt].filter(Boolean).join('\n\n')));
    const yt = d.youtube || {};
    parts.push(blk('유튜브 제목·설명·태그', `<div class="md"><p style="font-weight:800">${esc(yt.title || '')}</p><p class="small">${esc(yt.description || '').replace(/\n/g, '<br>')}</p><div class="pill-list mt6">${(yt.tags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div></div>`, [yt.title, yt.description, (yt.tags || []).join(' ')].filter(Boolean).join('\n\n')));
    ctx.suno = d.sunoStyle;
    ctx.image = d.imagePrompt;
  } else if (field === 'youtube') {
    parts.push(blk('0~2초 후킹 (3안)', `<div class="md">${(d.hook?.lines || []).map((l, i) => `<p><strong>${i + 1}안</strong> ${esc(l)}</p>`).join('')}${d.hook?.visual ? `<p class="tiny muted">첫 프레임: ${esc(d.hook.visual)}</p>` : ''}</div>`, (d.hook?.lines || []).map((l, i) => `${i + 1}) ${l}`).join('\n')));
    const scenes = d.scenes || [];
    parts.push(blk(`컷별 장면표 (${scenes.length}컷)`, `<div class="table-wrap"><table>
      <thead><tr><th>컷</th><th>시간</th><th>화면</th><th>나레이션·자막</th><th>사운드</th></tr></thead>
      <tbody>${scenes.map((s) => `<tr><td class="num">${esc(s.cut)}</td><td class="num">${esc(s.time)}</td><td>${esc(s.visual)}</td><td>${esc(s.narration)}</td><td class="tiny muted">${esc(s.sound || '')}</td></tr>`).join('')}</tbody>
    </table></div>`, scenes.map((s) => `${s.cut}. ${s.time} | ${s.visual} | ${s.narration} | ${s.sound}`).join('\n')));
    parts.push(blk('대본', `<div class="md">${mdToHtml(d.script || '')}</div>`, d.script || ''));
    parts.push(blk('제목 3안', `<div class="md">${(d.titles || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.titles || []).join('\n')));
    const tags = d.tags || [];
    parts.push(blk(`#태그 ${tags.length}개`, `<div class="pill-list">${tags.map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, tags.join(' ')));
    parts.push(blk('고정댓글', `<div class="md"><p>${esc(d.pinnedComment || '')}</p></div>`, d.pinnedComment || ''));
    if (d.meta?.note) parts.push(blk('제작 메모', `<div class="md small"><p>${esc(d.meta.note)}</p>${d.meta.cta ? `<p class="muted">CTA: ${esc(d.meta.cta)}</p>` : ''}</div>`, ''));

    /* 소재 → 대본 → 실제 영상 제작 툴까지 한 화면에서 이어지는 실행 박스 */
    const narration = d.script || (d.scenes || []).map((s) => s.narration || '').filter(Boolean).join('\n');
    const scenePrompts = (d.scenes || []).map((s) => `${s.cut}. ${s.time} — ${s.visual || ''}${s.narration ? ` (자막: ${s.narration})` : ''}`).join('\n');
    ctx.narration = narration;
    ctx.scene = scenePrompts;
  } else if (field === 'shop') {
    parts.push(blk('상품', `<div class="md"><p style="font-size:15px;font-weight:800">${esc(d.product || '')}</p></div>`, d.product || ''));
    parts.push(blk('후킹 포인트 3', `<div class="md">${(d.hooks || []).map((h) => `<p><strong>${esc(h.point)}</strong><br>${esc(h.line)}</p>`).join('')}</div>`, (d.hooks || []).map((h) => `- ${h.point}\n  ${h.line}`).join('\n')));
    parts.push(blk('단점 1가지 (먼저 말하기)', `<div class="md"><p><strong>${esc(d.weakness?.point || '')}</strong></p><p class="muted">${esc(d.weakness?.handle || '')}</p></div>`, `${d.weakness?.point || ''}\n${d.weakness?.handle || ''}`));
    parts.push(blk('짧은 카피 (릴스·스토리)', `<div class="md">${mdToHtml(d.copyShort || '')}</div>`, d.copyShort || ''));
    parts.push(blk('긴 카피 (블로그·상세)', `<div class="md">${mdToHtml(d.copyLong || '')}</div>`, d.copyLong || ''));
    parts.push(blk('해시태그', `<div class="pill-list">${(d.hashtags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, (d.hashtags || []).join(' ')));
    if (d.cta) parts.push(blk('구매 유도', `<div class="md"><p>${esc(d.cta)}</p></div>`, d.cta));
    ctx.product = d.product;
  } else if (field === 'giveaway') {
    parts.push(blk('지원 한마디', `<div class="md">${(d.intro || '').split('\n').map((x) => `<p>${esc(x)}</p>`).join('')}</div>`, d.intro || ''));
    parts.push(blk('지원 동기', `<div class="md"><ul>${(d.reasons || []).map((r) => `<li>${esc(r)}</li>`).join('')}</ul></div>`, (d.reasons || []).map((r) => `- ${r}`).join('\n')));
    parts.push(blk('콘텐츠 계획', `<div class="md">${mdToHtml(d.plan || '')}</div>`, d.plan || ''));
    if (d.reviewDraft) parts.push(blk('후기 초안', `<div class="md"><p><strong>${esc(d.reviewDraft.title || '')}</strong></p>${mdToHtml(d.reviewDraft.body || '')}</div>`, `${d.reviewDraft.title || ''}\n\n${d.reviewDraft.body || ''}`));
    const all = writePlain(p, field, d);
    parts.push(blk('전체 복사용', `<div class="md small"><p class="muted">지원서에 붙여넣기 좋은 형태로 정리했습니다.</p></div>`, all));
  } else if (p.id === 'sn-tistory') {
    parts.push(blk('제목', `<div class="md"><p style="font-size:15px;font-weight:800">${esc(d.title || '')}</p>${d.seoTitle ? `<p class="tiny muted">SEO: ${esc(d.seoTitle)}</p>` : ''}</div>`, d.title || ''));
    if (d.metaDescription) parts.push(blk('메타 디스크립션', `<div class="md small"><p>${esc(d.metaDescription)}</p></div>`, d.metaDescription));
    parts.push(blk('본문', `<div class="md">${mdToHtml(`${d.intro ? d.intro + '\n\n' : ''}${d.body || ''}`)}</div>`, `${d.intro ? d.intro + '\n\n' : ''}${d.body || ''}`));
    parts.push(blk(`#태그 ${(d.tags || []).length}개`, `<div class="pill-list">${(d.tags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, (d.tags || []).join(' ')));
    if (d.faq?.length) parts.push(blk('FAQ', `<div class="md">${d.faq.map((f) => `<p><strong>Q. ${esc(f.q)}</strong><br>A. ${esc(f.a)}</p>`).join('')}</div>`, d.faq.map((f) => `Q. ${f.q}\nA. ${f.a}`).join('\n\n')));
  } else if (p.id === 'sn-blog') {
    if (photos.length) {
      parts.push(blk(`선택한 사진 순서 (${photos.length}장)`, `<div class="photo-grid">${photos.map((ph, i) => `<figure class="ph"><img src="${ph.url}" alt="${esc(ph.name)}"><figcaption>[사진 ${i + 1}]</figcaption></figure>`).join('')}</div>`, ''));
    }
    const titles = d.titles || [];
    parts.push(blk('제목 3안', `<div class="md">${titles.map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, titles.join('\n')));
    parts.push(blk('본문 (사진 위치 포함)', `<div class="md">${blogMarkerHtml(d.body || '')}</div>`, d.body || ''));
    const tags = d.tags || [];
    parts.push(blk(`#태그 ${tags.length}개`, `<div class="pill-list">${tags.map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, tags.join(' ')));
    parts.push(`<div class="blk">
      <div class="bh"><b>📤 네이버 블로그로 가져가기</b><div class="right"><span class="tag">원클릭</span></div></div>
      <div class="bb">
        <div class="row tight">
          <button class="btn btn-sm" data-copy-text="${esc(titles[0] || '')}" data-copy-label="제목 복사" type="button">제목 복사</button>
          <button class="btn btn-sm" data-copy-text="${esc(d.body || '')}" data-copy-label="본문 복사" type="button">본문 복사</button>
          <button class="btn btn-sm" data-copy-text="${esc(tags.join(' '))}" data-copy-label="태그 복사" type="button">태그 복사</button>
          <a class="btn btn-sm btn-primary" href="${blogWriteUrl(p)}" target="_blank" rel="noopener">네이버 글쓰기 열기 ↗</a>
        </div>
        <div class="tiny muted mt6">네이버는 블로그 글쓰기 공식 API를 제공하지 않아 앱에서 직접 발행할 수 없습니다. 제목·본문을 붙여넣고 사진만 순서대로 넣으면 됩니다.</div>
      </div>
    </div>`);
  } else if (field === 'biz') {
    parts.push(blk('공지·글 제목 3안', `<div class="md">${(d.titles || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.titles || []).join('\n')));
    parts.push(blk('본문', `<div class="md">${mdToHtml(d.body || '')}</div>`, d.body || ''));
    const tags = d.tags || [];
    if (tags.length) parts.push(blk(`#키워드 ${tags.length}개`, `<div class="pill-list">${tags.map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, tags.join(' ')));
    if (d.cta) parts.push(blk('예약·문의 유도', `<div class="md"><p>${esc(d.cta)}</p></div>`, d.cta));
    const firstLink = (BIZ_LINKS[p.id] || [])[0];
    ctx.bizLink = firstLink ? firstLink.url(p.name) : '';
    ctx.bizLinkLabel = firstLink ? firstLink.label : '';
  } else {
    parts.push(blk('제목 3안', `<div class="md">${(d.titles || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.titles || []).join('\n')));
    parts.push(blk('본문', `<div class="md">${mdToHtml(d.body || '')}</div>`, d.body || ''));
    parts.push(blk('사진 배치', `<div class="md"><ul>${(d.photoPlan || []).map((x) => `<li><strong>${esc(x.after)}</strong> — ${esc(x.shot)} <span class="muted">(${esc(x.caption || '')})</span></li>`).join('')}</ul></div>`, (d.photoPlan || []).map((x) => `- ${x.after}: ${x.shot} (${x.caption || ''})`).join('\n')));
    parts.push(blk(`#태그 ${(d.tags || []).length}개`, `<div class="pill-list">${(d.tags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`, (d.tags || []).join(' ')));
  }
  if (d.note) parts.push(blk('메모', `<div class="md small"><p class="muted">${esc(d.note)}</p></div>`, ''));
  if (d.meta?.note && field !== 'youtube') parts.push(blk('메모', `<div class="md small"><p class="muted">${esc(d.meta.note)}</p></div>`, ''));

  const isMusic = field === 'youtube' && isMusicPlatform(p);
  return resultShell(isMusic ? '🎵 곡·플레이리스트 패키지' : '✍️ 완성 원고', `${p.name}에 맞춰 만들었습니다. 블록별 [복사]로 하나씩 가져가세요.`, parts.join(''), writePlain(p, field, d), mode, '', ctx);
}

/* --- 3. 레퍼런스 --- */
async function runBench(p, input) {
  const field = view.field;
  const q = input || p.desc || p.name;
  let realHtml = '';
  let realText = '';
  let realNote = '';
  let channelDigest = '';

  /* 1) 유튜브 + API 키: 실제 고조회 영상·채널을 먼저 조회 (search.list order=viewCount, 최근 90일, KR) */
  if (field === 'youtube' && ytReady()) {
    try {
      const videos = await searchTrending(input || p.desc || p.name, { days: 90, max: 8 });
      if (videos.length) {
        const shown = videos.slice(0, 6);
        realHtml = `<div class="blk"><div class="bh"><b>📡 실제 유튜브 고조회 영상 ${shown.length}개 (최근 90일·한국)</b><div class="right"><span class="tag badge-live">LIVE</span></div></div>
          <div class="bb"><div class="ref-videos">${shown.map((v) => `
            <a class="ref-video" href="${videoUrl(v.id)}" target="_blank" rel="noopener">
              ${v.thumb ? `<img src="${esc(v.thumb)}" alt="" loading="lazy">` : '<span class="ref-noimg">▶</span>'}
              <span class="ref-meta">
                <b>${esc(v.title)}</b>
                <span class="tiny muted">${esc(v.channel)} · 조회 ${compact(v.views)} · ${relDate(v.publishedAt)}${v.duration ? ` · ${durationText(v.duration)}` : ''}</span>
              </span>
            </a>`).join('')}</div></div></div>`;

        /* 채널별로 묶어 "어떤 채널이 어떤 제목으로 잘 되는지" 근거를 만든다 */
        const byCh = new Map();
        videos.forEach((v) => {
          const k = v.channel || '이름 미확인 채널';
          if (!byCh.has(k)) byCh.set(k, []);
          byCh.get(k).push(v);
        });
        channelDigest = [...byCh.entries()].map(([name, list]) =>
          `- ${name}: ${list.map((v) => `"${v.title}" (${fmtNum(v.views)}회${v.duration ? `, ${durationText(v.duration)}` : ''})`).join(' / ')}`
        ).join('\n');
        realText = channelDigest;
        realNote = `실제 YouTube Data API로 최근 90일 한국 고조회 영상 ${videos.length}개를 조회해 그 목록을 분석 근거로 넘겼습니다.`;
      } else {
        realNote = '이 주제로 최근 90일 안에 조회된 영상이 없어, AI 지식으로 분석했습니다. 키워드를 바꿔 다시 시도해 보세요.';
      }
    } catch (e) {
      realNote = `실제 데이터 조회 실패: ${e.message}`;
    }
  }

  /* 2) 프롬프트: 채널/계정을 실명으로 짚고 "어떤 방식으로 잘 되는지"까지 */
  const prompt = field === 'youtube'
    ? `[지시] (위에 실제 데이터가 있으면 그것을 근거로, 없으면 널리 알려진 사실 기준으로) 어떤 채널이 어떤 방식으로 잘 되는지 분석하라.
[주제] ${q}
${realText ? `[실제 데이터 — 최근 90일 한국 고조회, 채널별 묶기]\n${realText}` : ''}
[요청] 잘 되는 채널 3~5곳을 골라 각각 → ① 실제 채널명 그대로 ② 왜 통하는지(이 주제에서의 포지션) ③ 제목 구조 공식(그 채널 제목들의 실제 패턴을 뽑아서) ④ 0~2초 후킹·첫 문장 방식 ⑤ 썸네일·길이·구성 포맷 ⑥ 우리 채널이 바로 베낄 포인트 1가지.
[조건] 데이터에 있는 채널명만 쓸 것 — 없는 채널을 지어내지 말 것. "성실히 하세요" 같은 일반론 금지. 숫자·문장 예시 필수.
[스키마] {"summary":"2문장 진단","channels":[{"name":"채널명","why":"왜 통하는지","titleFormula":"제목 구조 공식 + 실제 예시 1~2개","hook":"0~2초 후킹·첫 문장 방식","format":"썸네일·길이·구성","copy":"우리가 베낄 포인트"}],"formulas":[{"label":"공식 이름","example":"예시 문장"}],"dos":["따라할 것"],"donts":["피할 것"],"note":"근거 한 줄"}`
    : `[지시] ${p.name}에서 지금 잘 되는 "실제 계정·블로그 유형"을 분석해라.
[주제] ${q}
[요청] 잘 되는 유형 3가지. 각각 → ① 어떤 계정·블로그인지(유형+규모, 예: "대전 지역 살림 블로그 상위 3곳") ② 왜 통하는지 ③ 실제 제목 예시 2개 ④ 첫 문장·첫 줄 예시 ⑤ 구성 방식(길이·사진 수·소제목·말투) ⑥ 우리가 바로 베낄 포인트.
[조건] 추상어 금지. "꾸준히 하세요" 같은 말 대신 실제 문장 예시와 구성 수치로만.
[스키마] {"summary":"2문장 진단","channels":[{"name":"계정/블로그 유형","why":"왜 통하는지","titleFormula":"실제 제목 예시 2개","hook":"첫 문장·첫 줄 예시","format":"길이·사진 수·소제목·말투","copy":"우리가 베낄 포인트"}],"formulas":[{"label":"공식 이름","example":"예시 문장"}],"dos":["따라할 것"],"donts":["피할 것"],"note":"근거 한 줄"}`;

  const { data, mode } = await askJson({ system: systemFor(field, p), prompt, demo: () => demoBench({ platform: p, field }) });

  const parts = [realHtml];
  // 새 스키마(channels) 우선, 옛 스키마(accounts)도 그대로 렌더
  const channels = Array.isArray(data.channels) && data.channels.length ? data.channels : (Array.isArray(data.accounts) ? data.accounts : []);
  if (channels.length) {
    const rows = channels.map((c) => {
      const dl = [
        c.why ? ['왜 통함', c.why] : null,
        c.titleFormula ? ['제목 공식', c.titleFormula] : null,
        c.hook ? ['첫 문장', c.hook] : null,
        c.format ? ['구성·포맷', c.format || c.pattern] : null,
        c.copy ? ['베낄 점', c.copy] : null
      ].filter(Boolean).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
      const plainRows = [c.why, c.titleFormula || c.pattern, c.hook, c.format, c.copy].filter(Boolean).join('\n  ');
      return {
        html: `<div class="ref-ch"><div class="ref-ch-name">${esc(c.name || '이름 미확인')}</div><dl>${dl}</dl></div>`,
        text: `${c.name || ''}\n  ${plainRows}`
      };
    });
    parts.push(blk(
      field === 'youtube' ? `잘 되는 채널 ${channels.length}곳 — 어떤 방식으로` : `잘 되는 계정 유형 ${channels.length}가지 — 어떤 방식으로`,
      `<div class="ref-channels">${rows.map((r) => r.html).join('')}</div>`,
      rows.map((r) => r.text).join('\n\n')
    ));
  }
  if (Array.isArray(data.formulas)) {
    parts.push(blk('제목·첫줄 공식', `<div class="md">${data.formulas.map((f) => `<p><strong>${esc(f.label)}</strong> → ${esc(f.example)}</p>`).join('')}</div>`, data.formulas.map((f) => `${f.label}: ${f.example}`).join('\n')));
  }
  if (Array.isArray(data.dos) || Array.isArray(data.donts)) {
    parts.push(blk('따라할 것 / 피할 것', `<div class="md"><p><strong>따라하기</strong></p><ul>${(data.dos || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul><p><strong>피하기</strong></p><ul>${(data.donts || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`, `${(data.dos || []).map((x) => `+ ${x}`).join('\n')}\n${(data.donts || []).map((x) => `- ${x}`).join('\n')}`));
  }

  const plain = [data.summary, ...channels.map((a) => `${a.name}\n${a.why || ''}\n${a.titleFormula || a.pattern || ''}\n${a.hook || ''}\n${a.copy || ''}`), ...(data.formulas || []).map((f) => `${f.label}: ${f.example}`)].join('\n\n');
  logEntry('레퍼런스', data.summary || '레퍼런스 분석', plain);

  // 분석한 공식을 그대로 글·대본 쓰기 재료로 넘기는 원클릭 버튼
  const formulaText = [
    data.summary || '',
    ...channels.slice(0, 3).map((c) => `${c.name || ''}${c.titleFormula ? ` 제목: ${c.titleFormula}` : ''}${c.copy ? ` / 베낼 점: ${c.copy}` : ''}`),
    ...(data.formulas || []).map((f) => `${f.label}: ${f.example}`),
    ...(data.dos || []).slice(0, 2).map((d) => `따라할 것: ${d}`)
  ].filter(Boolean).join(' / ').slice(0, 380);
  if (formulaText) {
    parts.push(`<button class="btn btn-sm btn-primary btn-block" style="margin:2px 0 10px" type="button" data-write-from="${esc(formulaText)}" data-write-label="레퍼런스 공식">✍️ 이 공식으로 바로 쓰기</button>`);
  }
  const html = resultShell('🔥 레퍼런스 — 잘 되는 곳은 이렇게 합니다', data.summary, parts.join(''), plain, mode, realNote || data.note);
  return html;
}

/* 플랫폼별 글쓰기·관리창 주소 */
function platformWriteUrl(p) {
  const map = {
    'sn-blog': 'https://blog.naver.com/MyBlog.naver',
    'sn-tistory': 'https://www.tistory.com/manage/newpost',
    'sn-threads': 'https://www.threads.net/',
    'sn-instagram': 'https://www.instagram.com/'
  };
  if (map[p.id]) return map[p.id];
  const biz = BIZ_LINKS[p.id];
  if (biz && biz[0]) return biz[0].url(p.name);
  return '';
}

/* 모든 결과 화면 아래에 붙는 공통 실행 바 — 찾기 → 쓰기 → 만들기/실행 */
function makeBar(p, ctx = {}, copyAll = '') {
  if (!p) return '';
  const f = view.field;
  const copyBtn = (label, text, primary) => (text
    ? `<button class="btn btn-sm${primary ? ' btn-primary' : ''}" type="button" data-copy-text="${esc(String(text).slice(0, 4000))}" data-copy-label="${esc(label.replace(/^[^ ]+ /, ''))} 완료 ✅">${esc(label)}</button>`
    : '');
  const linkBtn = (label, url, primary) => (url
    ? `<a class="btn btn-sm${primary ? ' btn-primary' : ''}" href="${esc(url)}" target="_blank" rel="noopener">${esc(label)} ↗</a>`
    : '');
  const items = [];
  const isVid = f === 'youtube';

  if (isVid && isMusicPlatform(p)) {
    items.push(copyBtn(ctx.suno ? '📝 Suno 프롬프트 복사' : '📋 결과 전체 복사', ctx.suno || copyAll));
    items.push(linkBtn('🎵 수노 BGM', 'https://suno.com/create', true));
    items.push(linkBtn('🎥 클링 영상', 'https://app.klingai.com/'));
    items.push(linkBtn('✂️ 브루/캡컷 편집', 'https://vrew.ai/'));
    items.push(linkBtn('📺 유튜브 스튜디오 업로드', 'https://studio.youtube.com/'));
  } else if (isVid) {
    items.push(copyBtn(ctx.narration ? '📝 나레이션 대본 복사' : '📋 결과 전체 복사', ctx.narration || copyAll));
    items.push(linkBtn('🎙️ 타입캐스트 음성', 'https://typecast.ai/', true));
    items.push(copyBtn('🖼️ 장면 프롬프트 복사', ctx.scene || ''));
    items.push(linkBtn('🎥 클링 영상', 'https://app.klingai.com/'));
    items.push(linkBtn('🎵 수노 BGM', 'https://suno.com/'));
    items.push(linkBtn('✂️ 브루/캡컷 편집', 'https://www.capcut.com/ko-kr/'));
    items.push(linkBtn('📺 유튜브 스튜디오 업로드', 'https://studio.youtube.com/'));
  } else if (f === 'shop') {
    items.push(linkBtn('🛍️ 제휴 센터 열기', 'https://partners.coupang.com/', true));
    items.push(copyBtn('📝 상품명 복사', ctx.product || ''));
    items.push(`<button class="btn btn-sm" type="button" data-open="youtube:yt-shorts-review">🎬 쇼핑 쇼츠 만들기로 넘기기</button>`);
  } else if (f === 'giveaway') {
    items.push(linkBtn('🔗 응모 페이지 열기', ctx.applyUrl || '', true));
    items.push(`<button class="btn btn-sm" type="button" data-gw-save data-gw-title="${esc(ctx.gwTitle || '')}" data-gw-date="${esc(ctx.gwDate || '')}" data-gw-link="${esc(ctx.applyUrl || '')}">📌 장부에 저장</button>`);
  } else {
    // SNS · 본업: 원고 복사 + 해당 플랫폼 글쓰기/관리창
    items.push(copyBtn('📋 원고 전체 복사', copyAll, true));
    const u = ctx.bizLink || platformWriteUrl(p);
    const label = ctx.bizLinkLabel || (p.id === 'sn-blog' ? '네이버 글쓰기 열기' : '글쓰기·관리창 열기');
    items.push(linkBtn(`🚀 ${label}`, u));
  }
  items.push(copyBtn('📋 전체 복사', copyAll));

  return `<div class="blk prod-box" style="margin-top:12px">
    <div class="bh"><b>🚀 바로 만들기 / 실행하기</b><div class="right"><span class="tag">원클릭</span></div></div>
    <div class="bb"><div class="row tight">${items.filter(Boolean).join('')}</div>
      <div class="tiny muted mt6">${f === 'youtube' ? '음성 → 영상 → BGM → 편집·업로드 순서로 붙여넣으면 끝납니다.' : f === 'shop' ? '상품명을 제휴 센터에서 검색해 링크를 만들고, 링크는 본문이 아니라 고정댓글·프로필에 두세요.' : f === 'giveaway' ? '카드별 [📌 응모 장부에 담기]로 원하는 공고만 골라 담을 수 있습니다.' : '복사한 원고를 플랫폼에 붙여넣고, 마지막에 AI 사용 여부를 확인하세요.'}</div>
    </div>
  </div>`;
}

function resultShell(title, summary, body, copyAll, mode, note, ctx = {}) {
  return `<div class="result-head">
      <h4>${esc(title)}</h4>
      <div class="right">
        <span class="tag ${mode === 'live' ? 'badge-live' : 'badge-demo'}">${mode === 'live' ? 'AI 실시간' : '데모'}</span>
        <button class="btn btn-sm" data-copy-text="${esc(copyAll || '')}" data-copy-label="전체 복사했습니다">전체 복사</button>
      </div>
    </div>
    ${summary ? `<div class="md" style="margin-bottom:10px"><p>${esc(summary)}</p></div>` : ''}
    ${body}
    ${note ? `<div class="tiny muted mt10">${esc(note)}</div>` : ''}
    ${makeBar(findPlatform(view.field, view.pid), ctx, copyAll)}`;
}

function wireResultExtras() { /* 복사는 전역 위임 처리 */ }

/* --- 4. 현황·메모 --- */
function statusPanelHtml() {
  const p = findPlatform(view.field, view.pid);
  const meta = platformMeta(p.id);
  const today = dateKey();
  const done = !!meta.done[today];
  const week = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(); d.setDate(d.getDate() - i);
    const k = dateKey(d);
    week.push({ k, on: !!meta.done[k], label: '일월화수목금토'[d.getDay()], day: d.getDate() });
  }
  const logs = logsOf(p.id, 8);
  const linkRow = view.field === 'shop' ? shopLinksHtml(p) : view.field === 'giveaway' ? giveawayLinksHtml() : view.field === 'biz' ? bizLinksHtml(p) : '';

  return `
    <div class="panel-title">📋 현황 · 메모</div>
    <div class="panel-desc">오늘 이 플랫폼 작업을 끝냈는지 체크하고, 다음에 이어 쓸 메모를 남기세요.</div>

    <label class="check" style="border:1px solid var(--line);border-radius:12px;padding:12px;background:var(--surface-2)">
      <input type="checkbox" id="stDone" ${done ? 'checked' : ''}>
      <span class="tx"><b>오늘(${todayKo()}) ${esc(p.name)} 작업 완료</b><br><span class="tiny muted">체크하면 실행실 목록에 ✓ 표시가 남습니다.</span></span>
    </label>

    <div class="weekstrip">
      ${week.map((w) => `<div class="weekday"><div class="wd">${w.label}</div><div class="dot ${w.on ? 'on' : ''}" title="${w.k}"></div><div class="tiny muted" style="margin-top:3px">${w.day}</div></div>`).join('')}
    </div>

    ${view.field === 'youtube' ? `
      <div class="hr"></div>
      <div class="field">
        <label for="stChannel">연동 채널 (@핸들 또는 UC… ID)</label>
        <div class="row" style="flex-wrap:nowrap">
          <input type="text" id="stChannel" value="${esc(p.channelId || '')}" placeholder="@mychannel">
          <button class="btn btn-sm" id="stChannelBtn" type="button">연동·조회</button>
        </div>
      </div>
      <div id="stChannelBox"></div>` : ''}

    ${linkRow ? `<div class="hr"></div>${linkRow}` : ''}

    <div class="hr"></div>
    <div class="field">
      <label for="stMemo">메모</label>
      <textarea id="stMemo" placeholder="예: 다음엔 겨울 편 2개 연속 올리기 / 썸네일 A안이 반응 좋았음">${esc(meta.memo || '')}</textarea>
      <div class="hint" id="stMemoState">자동 저장됩니다.</div>
    </div>

    <div class="hr"></div>
    <div class="row" style="justify-content:space-between">
      <b style="font-size:13px">최근 생성 기록</b>
      <button class="btn btn-sm btn-ghost" id="stGoDash" type="button">현황판에서 전체 보기</button>
    </div>
    <div class="mt10" id="stLogs">
      ${logs.length ? logs.map((l) => `
        <div class="logitem">
          <div class="lt"><b>${esc(l.title || l.action)}</b><small>${esc(l.action)} · ${relDate(l.ts)}</small></div>
          <div class="acts">
            <button class="btn btn-sm btn-ghost" data-copy-text="${esc(l.text || '')}" data-copy-label="기록 복사">복사</button>
          </div>
        </div>`).join('') : '<div class="empty"><span class="big">🗂️</span>아직 기록이 없습니다.<br>소재·원고를 만들면 여기에 쌓입니다.</div>'}
    </div>`;
}

function shopLinksHtml(p) {
  const q = p.name || '';
  const links = [...(SHOP_LINKS[p.id] || []), { label: '쿠팡파트너스', url: () => 'https://partners.coupang.com/' }];
  const uniq = [];
  links.forEach((l) => { if (!uniq.some((x) => x.label === l.label)) uniq.push(l); });
  return `<div class="tiny muted mb10">제휴·검색 바로가기 (키워드를 넣으면 검색어로 연결)</div>
    <div class="row tight" id="shopLinkRow">
      <input type="text" id="shopLinkQ" value="${esc(q)}" style="max-width:190px" aria-label="검색어">
      ${uniq.map((l, i) => `<a class="btn btn-sm" href="${esc(l.url(q))}" target="_blank" rel="noopener" data-shoplink="${i}">${esc(l.label)} ↗</a>`).join('')}
    </div>`;
}

function bizLinksHtml(p) {
  const links = BIZ_LINKS[p.id] || [{ label: '네이버 검색으로 관리창 찾기', url: (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q + ' 관리')}` }];
  const q = p.name || '';
  return `<div class="tiny muted mb10">관리·상위노출 점검 바로가기</div>
    <div class="row tight">
      ${links.map((l) => `<a class="btn btn-sm" href="${esc(l.url(q))}" target="_blank" rel="noopener">${esc(l.label)} ↗</a>`).join('')}
    </div>
    <div class="tiny muted mt6">올릴 글은 [✍️ 소식·글·답글 쓰기], 잘 되는 업체 공식은 [🔥 상위노출 레퍼런스]에서 바로 나옵니다.</div>`;
}

function giveawayLinksHtml() {
  return `<div class="tiny muted mb10">체험단 플랫폼 바로가기</div>
    <div class="row tight">${GIVEAWAY_LINKS.map((l) => `<a class="btn btn-sm" href="${l.url}" target="_blank" rel="noopener">${esc(l.label)} ↗</a>`).join('')}</div>
    <div class="tiny muted mt6">발표일·D-Day는 [현황판] 탭의 ‘체험단 · 수익화 D-Day’에서 관리됩니다.</div>`;
}

function wireStatusPanel() {
  const p = findPlatform(view.field, view.pid);
  const meta = platformMeta(p.id);

  $('#stDone')?.addEventListener('change', (e) => {
    const k = dateKey();
    if (e.target.checked) meta.done[k] = true; else delete meta.done[k];
    meta.updatedAt = new Date().toISOString();
    save();
    toast(e.target.checked ? '오늘 완료로 표시했습니다' : '완료 표시를 해제했습니다');
    if (!e.target.checked) {
      // 주간 스트립 갱신
      const strip = document.querySelector('.weekstrip');
      if (strip) strip.outerHTML = statusWeekStripHtml();
    }
  });

  const memo = $('#stMemo');
  if (memo) {
    let t;
    memo.addEventListener('input', () => {
      clearTimeout(t);
      const st = $('#stMemoState');
      if (st) st.textContent = '저장 중…';
      t = setTimeout(() => {
        meta.memo = memo.value;
        meta.updatedAt = new Date().toISOString();
        save();
        if (st) st.textContent = '저장됨 · ' + new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });
      }, 450);
    });
  }

  $('#stChannelBtn')?.addEventListener('click', async () => {
    const input = $('#stChannel').value.trim();
    const box = $('#stChannelBox');
    if (!input) { toast('채널 @핸들 또는 ID를 입력해 주세요'); return; }
    if (!ytReady()) {
      box.innerHTML = `<div class="notice warn"><span>▶️</span><span>YouTube Data API 키가 없습니다. 설정실에서 키를 넣으면 실제 조회수·댓글이 여기에 뜹니다.</span></div>`;
      return;
    }
    box.innerHTML = '<div class="loader show"><span class="spin"></span><span>채널과 댓글을 가져오는 중…</span></div>';
    try {
      const ch = await getChannel(input);
      const recent = await getRecentVideos(ch.uploads, 5);
      updatePlatform(view.field, view.pid, { channelId: input });
      ytStatus = { pid: p.id, ch, recent, activeVideo: recent[0]?.id || '', comments: [], commentErr: '' };
      if (recent[0]) {
        try { ytStatus.comments = await getComments(recent[0].id, 10); }
        catch (e) { ytStatus.commentErr = e.message; }
      }
      box.innerHTML = channelStatusHtml(p);
      wireChannelStatus(p);
    } catch (e) {
      box.innerHTML = errorNotice(e.message);
    }
  });

  if (view.field === 'youtube' && ytStatus && ytStatus.pid === p.id) {
    const box = $('#stChannelBox');
    if (box) { box.innerHTML = channelStatusHtml(p); wireChannelStatus(p); }
  }

  const q = $('#shopLinkQ');
  if (q) {
    q.addEventListener('input', () => {
      const p2 = findPlatform(view.field, view.pid);
      const links = SHOP_LINKS[p2.id] || [];
      $$('[data-shoplink]', document).forEach((a) => {
        const i = Number(a.dataset.shoplink);
        const l = links[i];
        if (l) a.href = l.url(q.value.trim() || p2.name);
      });
    });
  }

  $('#stGoDash')?.addEventListener('click', () => { location.hash = '#dash'; });
}

function statusWeekStripHtml() {
  const p = findPlatform(view.field, view.pid);
  const meta = platformMeta(p.id);
  const week = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(); d.setDate(d.getDate() - i);
    const k = dateKey(d);
    week.push({ k, on: !!meta.done[k], label: '일월화수목금토'[d.getDay()], day: d.getDate() });
  }
  return `<div class="weekstrip">${week.map((w) => `<div class="weekday"><div class="wd">${w.label}</div><div class="dot ${w.on ? 'on' : ''}" title="${w.k}"></div><div class="tiny muted" style="margin-top:3px">${w.day}</div></div>`).join('')}</div>`;
}

/* ---------------- 유튜브 채널 현황 (실제 API + AI 답글) ---------------- */
function channelStatusHtml(p) {
  const s = ytStatus;
  if (!s) return '';
  const { ch, recent } = s;
  const avg = recent.length ? Math.round(recent.reduce((a, b) => a + b.views, 0) / recent.length) : 0;
  const best = recent.length ? recent.reduce((a, b) => (b.views > a.views ? b : a)) : null;
  return `<div class="chhead mt14">
      ${ch.thumbnail ? `<img src="${esc(ch.thumbnail)}" alt="" class="chava">` : '<div class="chava chava-ph">▶</div>'}
      <div style="min-width:0;flex:1">
        <b style="font-size:14px">${esc(ch.title)}</b>
        <div class="tiny muted">${esc(ch.handle || '')} · 영상 ${fmtNum(ch.videoCount)}개 · ${relDate(ch.fetchedAt)} 기준</div>
      </div>
      <span class="tag badge-live">LIVE</span>
    </div>
    <div class="stat-grid mt10">
      <div class="stat"><div class="k">구독자</div><div class="v">${ch.hiddenSubs ? '비공개' : compact(ch.subs)}</div><div class="s">${ch.hiddenSubs ? '채널에서 비공개' : `${fmtNum(ch.subs)}명`}</div></div>
      <div class="stat"><div class="k">총 조회수</div><div class="v">${compact(ch.views)}</div><div class="s">${fmtNum(ch.views)}회</div></div>
      <div class="stat"><div class="k">최근 5개 평균</div><div class="v">${compact(avg)}</div><div class="s">최고 ${best ? compact(best.views) : '-'}</div></div>
      <div class="stat"><div class="k">영상 수</div><div class="v">${compact(ch.videoCount)}</div><div class="s">${esc(ch.handle || '')}</div></div>
    </div>
    <div class="notice mt10"><span>ℹ️</span><span class="tiny">시청시간(Analytics)과 <b>댓글 직접 등록</b>은 API 키만으로는 불가합니다. AI 답글 초안을 복사해 <b>유튜브 스튜디오</b>에서 붙여넣어 주세요.</span></div>
    <div class="mt14"><b class="tiny">최근 업로드 5개 <span class="muted">— 행을 누르면 그 영상 댓글을 불러옵니다</span></b></div>
    <div class="table-wrap mt6"><table>
      <thead><tr><th>영상</th><th>조회수</th><th>좋아요</th><th>댓글</th></tr></thead><tbody>
      ${recent.map((v) => `<tr data-vid="${v.id}" class="vrow ${s.activeVideo === v.id ? 'on' : ''}">
        <td><span class="ti">${esc(v.title)}</span><div class="tiny muted">${relDate(v.publishedAt)} · ${esc(durationText(v.duration))}</div></td>
        <td class="num">${compact(v.views)}</td><td class="num">${compact(v.likes)}</td><td class="num">${compact(v.comments)}</td></tr>`).join('')}
      </tbody></table></div>
    <div id="cmtBox">${commentsHtml()}</div>`;
}

function commentsHtml() {
  const s = ytStatus;
  if (!s) return '';
  const vid = s.recent.find((v) => v.id === s.activeVideo);
  const head = `<div class="row mt14" style="justify-content:space-between;align-items:flex-end">
      <div style="min-width:0"><b class="tiny">💬 이 영상 댓글</b><div class="tiny muted nowrap" style="max-width:62vw;overflow:hidden;text-overflow:ellipsis">${esc(vid?.title || '')}</div></div>
      <a class="btn btn-sm btn-ghost" href="${studioVideoUrl(s.activeVideo)}" target="_blank" rel="noopener">스튜디오 ↗</a>
    </div>`;
  if (s.commentErr) return `${head}<div class="notice bad mt6"><span>⚠️</span><span class="tiny">${esc(s.commentErr)}<br>댓글 사용이 중지된 영상이거나 조회 할당량이 부족할 수 있습니다.</span></div>`;
  if (!s.comments || !s.comments.length) return `${head}<div class="empty"><span class="big">💬</span>이 영상에는 불러올 댓글이 없습니다.</div>`;
  return `${head}<div class="cmt-list mt6">${s.comments.map((c) => `<div class="cmt">
      <div class="cmt-head"><b>${esc(c.author)}</b><span class="tiny muted">${relDate(c.publishedAt)} · 좋아요 ${c.likes}</span></div>
      <div class="cmt-body">${esc(c.text).replace(/\n/g, '<br>')}</div>
      <div class="row tight mt6">
        <button class="btn btn-sm" data-reply="${esc(c.id)}" type="button">🤖 AI 답글 쓰기</button>
        <a class="btn btn-sm btn-ghost" href="${videoUrl(s.activeVideo)}" target="_blank" rel="noopener">영상 ↗</a>
      </div>
      <div class="reply-box" id="rep-${esc(c.id)}"></div>
    </div>`).join('')}</div>`;
}

function wireChannelStatus(p) {
  $$('[data-vid]').forEach((tr) => tr.addEventListener('click', async () => {
    const id = tr.dataset.vid;
    if (!ytStatus || !id || ytStatus.activeVideo === id) return;
    ytStatus.activeVideo = id;
    ytStatus.comments = [];
    ytStatus.commentErr = '';
    const box = $('#cmtBox');
    if (box) box.innerHTML = '<div class="loader show"><span class="spin"></span><span>댓글을 가져오는 중…</span></div>';
    try {
      ytStatus.comments = await getComments(id, 10);
    } catch (e) {
      ytStatus.commentErr = e.message;
    }
    if (box) { box.innerHTML = commentsHtml(); wireCommentButtons(); }
    $$('[data-vid]').forEach((x) => x.classList.toggle('on', x.dataset.vid === id));
  }));
  wireCommentButtons();
}

function wireCommentButtons() {
  $$('[data-reply]').forEach((btn) => btn.addEventListener('click', async () => {
    const cid = btn.dataset.reply;
    const c = ytStatus?.comments.find((x) => x.id === cid);
    if (!c) return;
    const box = document.getElementById(`rep-${cid}`);
    if (!box) return;
    btn.disabled = true;
    box.innerHTML = '<div class="loader show" style="padding:6px 0"><span class="spin"></span><span>답글을 쓰는 중…</span></div>';
    const vidTitle = ytStatus.recent.find((v) => v.id === ytStatus.activeVideo)?.title || '';
    try {
      const { text, mode } = await askText({
        system: '너는 유튜브 채널 운영자다. 시청자 댓글에 정중하고 짧게 답한다. 2~3문장, 과한 이모지·홍보 금지, 한국어 존댓말.',
        prompt: `[영상] ${vidTitle}\n[시청자] ${c.author}\n[댓글] ${c.text}\n[요청] 이 댓글에 대한 답글 초안을 하나 써 주세요.`,
        maxTokens: 400,
        demo: () => demoCommentReply({ comment: c.text, videoTitle: vidTitle })
      });
      box.innerHTML = `<div class="reply-draft">
        <div class="md"><p>${esc(text)}</p></div>
        <div class="row tight mt6">
          <button class="btn btn-sm" data-copy-text="${esc(text)}" data-copy-label="답글 복사했습니다" type="button">복사</button>
          <a class="btn btn-sm btn-ghost" href="${studioVideoUrl(ytStatus.activeVideo)}" target="_blank" rel="noopener">스튜디오에서 답글 ↗</a>
          <span class="tag ${mode === 'live' ? 'badge-live' : 'badge-demo'}">${mode === 'live' ? 'AI' : '데모'}</span>
        </div></div>`;
    } catch (e) {
      box.innerHTML = errorNotice(e.message);
    } finally {
      btn.disabled = false;
    }
  }));
}

/* ---------------- 네이버 블로그 ---------------- */
function blogWriteUrl(p) {
  const id = String(p.channelId || '').trim().replace(/^@/, '');
  return id
    ? `https://blog.naver.com/${encodeURIComponent(id)}?Redirect=Write&`
    : 'https://blog.naver.com/MyBlog.naver';
}

function blogMarkerHtml(md) {
  return mdToHtml(md || '').replace(/\[사진\s*(\d+)\]/g, (_, n) => `<span class="photo-marker">📷 사진 ${n} 위치</span>`);
}

/* 외부에서 재렌더 요청 (테마/모드 변경 등) */
export function refreshHome() {
  if (view.field && view.pid) renderPanel(); else renderHub();
}
