/* 현황판 — 유튜브 채널 현황 / 오늘 할 일 / 체험단·수익화 D-Day */
import { state, save, getKey } from './store.js';
import {
  $, $$, esc, toast, compact, fmtNum, dday, dateKey, todayKo, relDate, setLoading, errorNotice, uid
} from './ui.js';
import { getChannel, getRecentVideos, ytReady, durationText } from './youtube.js';
import { channels, findChannel, updateChannel } from './channels.js';

let loading = false;

export function initStatus() {
  renderAll();
  bindChannel();
  bindTasks();
  bindMilestones();
  bindMatrix();
}

export function refreshStatus() {
  renderAll();
  if (ytReady() && state.channel?.input && !state.channel?.ch) loadChannel(state.channel.input, true);
}

export function refreshMatrix() { renderMatrix(); }

function renderAll() {
  renderKeyState();
  renderChannel();
  renderTasks();
  renderMilestones();
  renderMatrix();
}

/* ---------------- 전 채널 현황판 (상황실) ---------------- */
let matrixBusy = false;

function renderMatrix() {
  const box = $('#matrixBox');
  if (!box) return;
  const list = channels();
  const stats = state.channelStats || {};
  const withHandle = list.filter((c) => c.handle).length;
  const notice = $('#matrixNotice');
  if (notice) {
    notice.innerHTML = !ytReady()
      ? '<span>▶️</span><span><b>YouTube API 키가 없습니다.</b> <a href="#keys">AI 연결실</a>에서 키를 넣으면 실제 구독자·조회수·댓글 수를 읽어옵니다. 지금은 채널 목록과 마지막 저장값만 보입니다.</span>'
      : `<span>📡</span><span>핸들 등록 <b>${withHandle}</b> / ${list.length}개 · <b>🔄 전체 새로고침</b>을 누르면 등록된 채널을 차례로 조회합니다. (채널 1개당 약 3 units, 검색보다 저렴)</span>`;
  }
  box.innerHTML = list.map((c) => {
    const s = stats[c.id];
    const last = s?.lastTitle
      ? `<span class="mat-last" title="${esc(s.lastTitle)}">${esc(s.lastTitle)}</span>`
      : '<span class="tiny muted">최근 영상 미조회</span>';
    return `<div class="mat-row" data-mat="${esc(c.id)}">
      <div class="mat-head">
        <span class="ch-em sm" style="background:color-mix(in srgb, ${esc(c.color || '#6b7cff')} 26%, transparent)">${c.emoji || '📺'}</span>
        <div class="mat-main">
          <b>${esc(c.name)}</b>
          <small>${c.handle ? esc(c.handle) : '핸들 미등록 · ✏️로 추가'}</small>
        </div>
        <button class="mini-ic" type="button" data-mat-edit="${esc(c.id)}" title="핸들 수정">✏️</button>
      </div>
      <div class="mat-nums">
        <span><i>구독자</i><b>${s ? (s.hiddenSubs ? '비공개' : compact(s.subs)) : '-'}</b></span>
        <span><i>총 조회수</i><b>${s ? compact(s.views) : '-'}</b></span>
        <span><i>최근 조회</i><b>${s?.lastViews != null ? compact(s.lastViews) : '-'}</b></span>
        <span><i>최근 댓글</i><b>${s?.lastComments != null ? compact(s.lastComments) : '-'}</b></span>
        <span><i>시청시간</i><a href="https://studio.youtube.com/${s?.channelId ? `channel/${encodeURIComponent(s.channelId)}/analytics/tab-overview` : ''}" target="_blank" rel="noopener">스튜디오 ↗</a></span>
      </div>
      <div class="mat-foot">${last}${s?.fetchedAt ? `<span class="tiny muted"> · ${relDate(s.fetchedAt)} 조회</span>` : ''}</div>
      <div class="mat-edit hidden">
        <input type="text" data-mat-input value="${esc(c.handle || '')}" placeholder="@핸들 또는 UC…">
        <button class="btn btn-sm btn-primary" type="button" data-mat-save="${esc(c.id)}">저장</button>
        <button class="btn btn-sm btn-ghost" type="button" data-mat-cancel="${esc(c.id)}">닫기</button>
      </div>
    </div>`;
  }).join('') || '<div class="empty"><span class="big">📺</span>채널이 없습니다.</div>';

  $$('[data-mat-edit]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-mat="${b.dataset.matEdit}"] .mat-edit`)?.classList.toggle('hidden');
  }));
  $$('[data-mat-cancel]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-mat="${b.dataset.matCancel}"] .mat-edit`)?.classList.add('hidden');
  }));
  $$('[data-mat-save]', box).forEach((b) => b.addEventListener('click', () => {
    const row = box.querySelector(`[data-mat="${b.dataset.matSave}"]`);
    const input = row?.querySelector('[data-mat-input]');
    const v = String(input?.value || '').trim();
    if (!v) { toast('@핸들 또는 채널 ID를 입력해 주세요'); return; }
    updateChannel(b.dataset.matSave, { handle: /^UC|^https?:/i.test(v) ? v : (v.startsWith('@') ? v : `@${v}`) });
    toast('핸들을 저장했습니다 — 전체 새로고침으로 조회하세요');
    renderMatrix();
  }));
}

function bindMatrix() {
  $('#matrixRefresh')?.addEventListener('click', refreshAllChannels);
}

async function refreshAllChannels() {
  if (matrixBusy) return;
  if (!ytReady()) {
    toast('AI 연결실에서 YouTube Data API 키를 먼저 넣어 주세요');
    return;
  }
  const targets = channels().filter((c) => c.handle);
  if (!targets.length) { toast('핸들이 등록된 채널이 없습니다. ✏️로 핸들을 넣어 주세요'); return; }
  matrixBusy = true;
  const btn = $('#matrixRefresh');
  const loader = $('#matrixLoader');
  const txt = $('#matrixLoaderText');
  if (btn) btn.disabled = true;
  if (loader) loader.classList.add('show');
  let done = 0;
  let failed = 0;
  state.channelStats = state.channelStats || {};
  for (const c of targets) {
    if (txt) txt.textContent = `${c.name} 조회 중… (${done + 1}/${targets.length})`;
    try {
      const ch = await getChannel(c.handle);
      const recent = await getRecentVideos(ch.uploads, 1);
      const v = recent[0];
      state.channelStats[c.id] = {
        channelId: ch.id,
        subs: ch.subs,
        hiddenSubs: ch.hiddenSubs,
        views: ch.views,
        videoCount: ch.videoCount,
        lastTitle: v?.title || '',
        lastViews: v?.views ?? null,
        lastComments: v?.comments ?? null,
        fetchedAt: new Date().toISOString()
      };
      done += 1;
    } catch (e) {
      failed += 1;
      console.warn(`${c.name} 조회 실패`, e);
    }
    save();
    renderMatrix();
  }
  matrixBusy = false;
  if (btn) btn.disabled = false;
  if (loader) loader.classList.remove('show');
  toast(failed ? `${done}개 조회 완료, ${failed}개 실패` : `${done}개 채널 현황을 불러왔습니다`);
}

/* ---------------- 유튜브 채널 현황 ---------------- */
function renderKeyState() {
  const el = $('#ytKeyState');
  if (!el) return;
  const ok = ytReady();
  el.dataset.s = ok ? 'ok' : 'wait';
  el.innerHTML = ok
    ? '<i></i><span>키 연결됨</span>'
    : '<i></i><span>키 확인 필요</span>';
  const notice = $('#dashNotice');
  if (notice && !state.channel?.ch) {
    notice.innerHTML = ok
      ? '키가 준비됐습니다. 채널 @핸들 또는 UC… ID를 넣고 <b>불러오기</b>를 누르면 실제 구독자·조회수·최근 영상 5개를 읽어옵니다.'
      : 'YouTube Data API 키가 없습니다. <a href="#keys">AI 연결실</a>에서 무료 키를 넣으면 실제 채널 지표가 이 화면에 뜹니다.';
  }
  const input = $('#dashChannel');
  if (input && !input.value && state.channel?.input) input.value = state.channel.input;
}

function renderChannel() {
  const box = $('#dashChannelBox');
  if (!box) return;
  const c = state.channel;
  if (!c || !c.ch) { box.innerHTML = ''; return; }
  const { ch, recent = [] } = c;
  const avg = recent.length ? Math.round(recent.reduce((a, b) => a + b.views, 0) / recent.length) : 0;
  const best = recent.length ? recent.reduce((a, b) => (b.views > a.views ? b : a)) : null;
  box.innerHTML = `
    <div class="chhead mt14">
      ${ch.thumbnail ? `<img src="${esc(ch.thumbnail)}" alt="" class="chava">` : '<div class="chava chava-ph">▶</div>'}
      <div style="min-width:0;flex:1">
        <b style="font-size:14px">${esc(ch.title)}</b>
        <div class="tiny muted">${esc(ch.handle || '')} · 영상 ${fmtNum(ch.videoCount)}개 · ${relDate(c.fetchedAt)} 기준</div>
      </div>
      <span class="tag badge-live">LIVE</span>
    </div>
    <div class="stat-grid mt10">
      <div class="stat"><div class="k">구독자</div><div class="v">${ch.hiddenSubs ? '비공개' : compact(ch.subs)}</div><div class="s">${ch.hiddenSubs ? '채널에서 비공개' : `${fmtNum(ch.subs)}명`}</div></div>
      <div class="stat"><div class="k">총 조회수</div><div class="v">${compact(ch.views)}</div><div class="s">${fmtNum(ch.views)}회</div></div>
      <div class="stat"><div class="k">최근 5개 평균</div><div class="v">${compact(avg)}</div><div class="s">최고 ${best ? compact(best.views) : '-'}</div></div>
      <div class="stat"><div class="k">영상 수</div><div class="v">${compact(ch.videoCount)}</div><div class="s">${esc(ch.handle || '')}</div></div>
    </div>
    ${recent.length ? `<div class="mt14"><b class="tiny">최근 업로드 ${recent.length}개</b></div>
    <div class="table-wrap mt6"><table>
      <thead><tr><th>영상</th><th>조회수</th><th>좋아요</th><th>댓글</th></tr></thead><tbody>
      ${recent.map((v) => `<tr>
        <td><a href="https://youtu.be/${v.id}" target="_blank" rel="noopener" class="ti">${esc(v.title)}</a><div class="tiny muted">${relDate(v.publishedAt)} · ${esc(durationText(v.duration))}</div></td>
        <td class="num">${compact(v.views)}</td><td class="num">${compact(v.likes)}</td><td class="num">${compact(v.comments)}</td></tr>`).join('')}
      </tbody></table></div>` : '<div class="empty"><span class="big">🎬</span>아직 업로드된 영상이 없습니다.</div>'}
    <div class="row mt10">
      <button class="btn btn-sm" id="dashRefresh" type="button">🔄 새로고침</button>
      <a class="btn btn-sm btn-ghost" href="https://studio.youtube.com/channel/${encodeURIComponent(ch.id || '')}/analytics/tab-overview" target="_blank" rel="noopener">스튜디오(시청시간) ↗</a>
      <a class="btn btn-sm btn-ghost" href="#youtube">유튜브 채널에서 댓글·AI 답글 →</a>
    </div>
    <div class="tiny muted mt6">시청시간·평균 시청 지속시간은 YouTube Analytics 권한(OAuth 로그인)이 필요해 이 화면에서는 스튜디오로 연결합니다.</div>`;
  const notice = $('#dashNotice');
  if (notice) notice.innerHTML = `<span class="tag badge-live">LIVE</span> 실제 YouTube Data API로 읽은 값입니다. (${relDate(c.fetchedAt)} 갱신)`;
  $('#dashRefresh')?.addEventListener('click', () => loadChannel(c.input || ch.handle || ch.id));
}

function bindChannel() {
  const btn = $('#dashLoad');
  const input = $('#dashChannel');
  if (!btn || !input) return;
  btn.addEventListener('click', () => loadChannel(input.value.trim()));
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') loadChannel(input.value.trim()); });
}

async function loadChannel(raw, silent = false) {
  const value = String(raw || '').trim();
  if (!value) { toast('채널 @핸들 또는 UC… ID를 입력해 주세요'); return; }
  if (!ytReady()) {
    $('#dashNotice').innerHTML = '<span>▶️</span><span><b>YouTube Data API 키가 없습니다.</b> AI 연결실에서 키를 넣으면 실제 조회수·댓글을 읽어옵니다.</span>';
    $('#dashNotice').className = 'notice warn mt10';
    return;
  }
  if (loading) return;
  loading = true;
  const btn = $('#dashLoad');
  if (btn) btn.disabled = true;
  if (!silent) setLoading('dashLoader', true, '유튜브에서 채널 정보를 가져오는 중…');
  try {
    const ch = await getChannel(value);
    const recent = await getRecentVideos(ch.uploads, 5);
    state.channel = { input: value, ch, recent, fetchedAt: new Date().toISOString() };
    save();
    renderChannel();
    if (silent === false || true) toast('채널 현황을 불러왔습니다');
  } catch (e) {
    const box = $('#dashChannelBox');
    if (box) box.innerHTML = errorNotice(e.message, '<span class="tiny">@핸들 철자, 채널 ID, 키의 API 사용 설정을 확인해 주세요.</span>');
    toast('불러오지 못했습니다');
  } finally {
    loading = false;
    if (btn) btn.disabled = false;
    setLoading('dashLoader', false);
  }
}

/* ---------------- 오늘 할 일 ---------------- */
function tasksToday() {
  const k = dateKey();
  if (!Array.isArray(state.tasks[k])) state.tasks[k] = [];
  return state.tasks[k];
}

function renderTasks() {
  const list = $('#checkList');
  if (!list) return;
  const items = tasksToday();
  const done = items.filter((t) => t.done).length;
  const prog = $('#checkProgress');
  if (prog) prog.textContent = `${done} / ${items.length}`;
  const label = $('#checkDateLabel');
  if (label) label.textContent = `${todayKo()} · ${items.length ? `${done}개 완료` : '아직 비어 있음'}`;

  if (!items.length) {
    list.innerHTML = '<div class="empty"><span class="big">✅</span>오늘 할 일이 없습니다.<br>회의 보고서에서 실행 항목을 바로 가져올 수 있습니다.</div>';
    return;
  }
  list.innerHTML = items.map((t) => `
    <label class="check ${t.done ? 'done' : ''}" data-task="${t.id}">
      <input type="checkbox" data-toggle="${t.id}" ${t.done ? 'checked' : ''}>
      <span class="tx">${esc(t.text)}${t.from === 'meeting' ? ' <span class="tag badge-info">회의</span>' : ''}</span>
      <button class="del" data-del="${t.id}" type="button" aria-label="삭제">✕</button>
    </label>`).join('');

  $$('[data-toggle]', list).forEach((cb) => cb.addEventListener('change', () => {
    const t = tasksToday().find((x) => x.id === cb.dataset.toggle);
    if (!t) return;
    t.done = cb.checked;
    save();
    renderTasks();
  }));
  $$('[data-del]', list).forEach((b) => b.addEventListener('click', (e) => {
    e.preventDefault();
    const k = dateKey();
    state.tasks[k] = tasksToday().filter((x) => x.id !== b.dataset.del);
    save();
    renderTasks();
  }));
}

function addTask(text) {
  const t = String(text || '').trim();
  if (!t) { toast('할 일을 입력해 주세요'); return; }
  tasksToday().push({ id: uid(), text: t.slice(0, 200), done: false, from: 'manual' });
  save();
  renderTasks();
}

function bindTasks() {
  const btn = $('#checkAdd');
  const input = $('#checkInput');
  if (btn) btn.addEventListener('click', () => { addTask(input?.value); if (input) input.value = ''; input?.focus(); });
  if (input) input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) { addTask(input.value); input.value = ''; }
  });

  $('#checkClearDone')?.addEventListener('click', () => {
    const k = dateKey();
    const before = tasksToday();
    const rest = before.filter((t) => !t.done);
    if (rest.length === before.length) { toast('완료한 항목이 없습니다'); return; }
    state.tasks[k] = rest;
    save();
    renderTasks();
    toast(`${before.length - rest.length}개를 정리했습니다`);
  });

  $('#checkFromMeeting')?.addEventListener('click', () => {
    const m = (state.meetings || [])[0];
    const actions = m?.summary?.actions || [];
    if (!actions.length) { toast('가져올 회의 보고서가 없습니다. 회의방에서 회의를 먼저 해 주세요.'); return; }
    let added = 0;
    actions.forEach((a) => {
      const text = `${a.task || ''}${a.owner ? ` (${a.owner})` : ''}`.trim();
      if (!text) return;
      if (tasksToday().some((t) => t.text === text)) return;
      tasksToday().push({ id: uid(), text, done: false, from: 'meeting' });
      added += 1;
    });
    save();
    renderTasks();
    toast(added ? `${added}개를 추가했습니다` : '이미 모두 추가되어 있습니다');
  });

  document.addEventListener('tasks:changed', renderTasks);
}

/* ---------------- 체험단 · 수익화 D-Day ---------------- */
function renderMilestones() {
  const box = $('#msList');
  if (!box) return;
  const list = [...(state.milestones || [])].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  if (!list.length) {
    box.innerHTML = '<div class="empty"><span class="big">⏳</span>등록된 일정이 없습니다.<br>예: 애드포스트 정산일, 체험단 발표일, 채널 목표일</div>';
    return;
  }
  box.innerHTML = list.map((m) => {
    const dd = dday(m.date);
    return `<div class="msrow ${dd.days !== null && dd.days < 0 ? 'past' : ''}">
      <span class="dday ${dd.cls}">${dd.label}</span>
      <span class="t">${esc(m.title)}</span>
      <span class="d">${esc(m.date)}</span>
      <button class="del" data-msdel="${m.id}" type="button" aria-label="삭제" style="border:0;background:transparent;color:var(--muted);cursor:pointer">✕</button>
    </div>`;
  }).join('');

  $$('[data-msdel]', box).forEach((b) => b.addEventListener('click', () => {
    state.milestones = (state.milestones || []).filter((m) => m.id !== b.dataset.msdel);
    save();
    renderMilestones();
  }));
}

function bindMilestones() {
  const btn = $('#msAdd');
  const title = $('#msTitle');
  const date = $('#msDate');
  if (!btn) return;
  btn.addEventListener('click', () => {
    const t = String(title?.value || '').trim();
    const d = String(date?.value || '').trim();
    if (!t) { toast('일정 이름을 입력해 주세요'); title?.focus(); return; }
    if (!d) { toast('날짜를 선택해 주세요'); date?.focus(); return; }
    state.milestones = state.milestones || [];
    state.milestones.push({ id: uid(), title: t.slice(0, 120), date: d });
    save();
    if (title) title.value = '';
    renderMilestones();
    toast('일정을 추가했습니다');
  });
}
