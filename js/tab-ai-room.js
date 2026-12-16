/* 🏢 AI 방 탭 (폰) — 집 노트북 pc-worker 의 AI 방을 폰에서 보고 지시합니다.
   ─ 노트북 API: GET /api/ai-room/state · POST /api/ai-room/task · POST /api/ai-room/task/status
                 POST /api/ai-room/member · POST /api/ai-room/member/delete
   ─ 피클 7인 + 노트북 pc-worker + AI 비서(뮤즈·키링·부어) + AI 도구가 한 방에 모입니다.
   ─ 이 화면은 방을 그대로 보여 주고, 사장님이 누를 때만 지시를 남깁니다(스스로 아무것도 보내지 않음). */
import { $, esc, toast, copyText, fmtNum } from './ui.js';
import { hasCfg, call, WorkerError } from './worker.js';

const TICK = 15000;        // 방 상태 새로고침 간격(15초)

const view = {
  mounted: false,
  standalone: false,
  isActive: null,
  data: null,
  error: '',
  lastAt: '',
  timer: null,
  target: '',
  sending: false,
  editor: '',            // '' | 'new' | 외부 AI id
  showAll: false,
  sig: ''
};

const STATUS_CLS = { pending: 'pending', working: 'working', done: 'done', cancelled: 'cancelled' };

/* ---------------- 바깥에서 부르는 함수 ---------------- */
export function initAiRoom({ standalone = false, isActive = null } = {}) {
  if (view.mounted) return;
  view.standalone = standalone;
  view.isActive = typeof isActive === 'function' ? isActive : () => true;
  mount();
  bind();
  view.mounted = true;
  // 앱을 열 때 한 번은 무조건 받아 둡니다(탭 배지에 대기·작업중 숫자를 먼저 보여 주려고).
  if (hasCfg()) refresh({ quiet: !active() });
  else renderAll();
  schedule();
}

export function showAiRoom() {
  if (!view.mounted) return;
  renderAll();
  if (hasCfg()) refresh({ quiet: true });
  schedule();
}

export function hideAiRoom() {
  clearTimeout(view.timer);
}

function active() {
  if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return false;
  try { return !!view.isActive(); } catch (e) { return true; }
}

/* ---------------- 뼈대 ---------------- */
function mount() {
  const root = $('#aiRoomRoot');
  if (!root || root.dataset.mounted === '1') return;
  root.dataset.mounted = '1';
  root.innerHTML = `
  <div class="ar-hero">
    <div class="ar-hero-top">
      <span class="led" id="arLed"></span>
      <div class="ar-hero-txt">
        <b id="arConn">AI 방 확인 중…</b>
        <small id="arSub">노트북 PC 작업실의 AI 방에 연결합니다</small>
      </div>
      <button class="btn btn-sm btn-ghost" id="arRefresh" type="button">새로고침</button>
    </div>
    <div class="ar-counts">
      <div class="ar-c"><b id="arCPending">-</b><span>대기</span></div>
      <div class="ar-c"><b id="arCWorking">-</b><span>작업중</span></div>
      <div class="ar-c"><b id="arCDone">-</b><span>완료</span></div>
      <div class="ar-c"><b id="arCMembers">-</b><span>방 인원</span></div>
    </div>
    <div class="pc-flags" id="arFlags"></div>
  </div>

  <div class="notice" id="arHelp" hidden></div>

  <div class="card">
    <div class="card-head">
      <div class="ic">📨</div>
      <div>
        <h3>방에서 일 시키기</h3>
        <div class="desc">대상을 골라 지시를 남기면 방에 기록됩니다 · 피클 지시는 피클 큐에도 함께</div>
      </div>
    </div>
    <div class="field">
      <label for="arTarget">대상</label>
      <select id="arTarget"></select>
      <div class="hint" id="arTargetHint">방 상태를 불러오면 대상 목록이 채워집니다.</div>
    </div>
    <div class="field" style="margin-bottom:8px">
      <textarea id="arText" rows="3" placeholder="예) 유자몽만물 118번 원고 오늘 18시까지 올려줘 / 1분컷 20화 조립 부탁해"></textarea>
    </div>
    <div class="row">
      <button class="btn btn-primary" id="arSend" type="button">지시 보내기</button>
      <button class="btn btn-ghost" id="arOpen" type="button" hidden>화면 열기</button>
      <button class="btn btn-ghost btn-sm" id="arCopy" type="button" hidden>지시문 복사</button>
    </div>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="ic">🗂️</div>
      <div>
        <h3>방 안 지시</h3>
        <div class="desc" id="arTaskCnt">대기 → 진행중 → 완료 · 누르면 바로 상태가 바뀝니다</div>
      </div>
    </div>
    <div id="arTasks"><div class="tiny muted">불러오는 중…</div></div>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="ic">👥</div>
      <div>
        <h3>방 식구</h3>
        <div class="desc">피클 7인 + 노트북 pc-worker · 지금 하는 일과 정기 시각</div>
      </div>
    </div>
    <div id="arMembers" class="ar-people"><div class="tiny muted">불러오는 중…</div></div>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="ic">🤖</div>
      <div>
        <h3>AI 비서</h3>
        <div class="desc">뮤즈 · 키링 · 부어 — 사장님 AI 비서</div>
      </div>
    </div>
    <div id="arAssistants" class="ar-people"></div>
    <div class="hr"></div>
    <div class="card-head">
      <div class="ic">🧰</div>
      <div>
        <h3>AI 도구</h3>
        <div class="desc">클링 · 수노 · 타입캐스트 · 챗GPT · 제미나이 · 클로드</div>
      </div>
      <button class="btn btn-sm right" id="arInvite" type="button">+ 초대</button>
    </div>
    <div id="arTools" class="ar-people"></div>
    <div id="arEditor"></div>
  </div>

  <p class="tiny muted" style="text-align:center;margin:14px 0 6px">
    AI 방 · 지시는 노트북에만 저장 · 화면 v1.6.0<span id="arAppVer"></span>
  </p>`;
}

/* ---------------- 이벤트 ---------------- */
function bind() {
  const root = $('#aiRoomRoot');
  if (!root || root.dataset.bound === '1') return;
  root.dataset.bound = '1';

  root.addEventListener('click', async (e) => {
    const pick = e.target.closest('[data-pick]');
    if (pick) { pickTarget(pick.dataset.pick); return; }
    const st = e.target.closest('[data-task]');
    if (st) { await setStatus(st.dataset.task, st.dataset.status, st); return; }
    const open = e.target.closest('[data-openurl]');
    if (open) { openUrl(open.dataset.openurl); return; }
    const edit = e.target.closest('[data-edit]');
    if (edit) { view.editor = edit.dataset.edit; renderEditor(); return; }
    const del = e.target.closest('[data-del]');
    if (del) { await deleteMember(del.dataset.del); return; }

    if (e.target.closest('#arRefresh')) { await refresh({ quiet: false }); return; }
    if (e.target.closest('#arSend')) { await sendTask(e.target.closest('#arSend')); return; }
    if (e.target.closest('#arOpen')) { openTarget(); return; }
    if (e.target.closest('#arCopy')) { copyPrompt(); return; }
    if (e.target.closest('#arTaskMore')) { view.showAll = !view.showAll; renderTasks(); return; }
    if (e.target.closest('#arInvite')) { view.editor = 'new'; renderEditor(); return; }
    if (e.target.closest('#arEditSave')) { await saveMember(e.target.closest('#arEditSave')); return; }
    if (e.target.closest('#arEditCancel')) { view.editor = ''; renderEditor(); return; }
    const quick = e.target.closest('[data-quick]');
    if (quick) { const t = $('#arText'); if (t) { t.value = quick.dataset.quick; t.focus(); } return; }
  });

  root.addEventListener('change', (e) => {
    if (e.target.id === 'arTarget') { view.target = e.target.value; renderTargetHint(); }
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && active() && hasCfg()) refresh({ quiet: true });
  });
}

/* ---------------- 새로고침 ---------------- */
function schedule() {
  clearTimeout(view.timer);
  view.timer = setTimeout(async () => {
    if (active() && hasCfg() && view.mounted) await refresh({ quiet: true });
    if (view.mounted) schedule();
  }, TICK);
}

async function refresh({ quiet = true } = {}) {
  if (!hasCfg()) { view.data = null; view.error = ''; renderAll(); return; }
  if (!quiet) setConn('wait', 'AI 방에 물어보는 중…', '');
  try {
    const data = await call('/api/ai-room/state', { timeout: 15000 });
    view.data = data;
    view.error = '';
    view.lastAt = new Date().toISOString();
    renderAll();
  } catch (err) {
    view.error = errText(err);
    view.data = null;
    renderAll();
    if (!quiet) toast(view.error, 3200);
  }
}

function errText(err) {
  if (!(err instanceof WorkerError)) return '알 수 없는 오류가 났습니다.';
  if (err.kind === 'noconfig') return '노트북 주소와 열쇠를 먼저 넣어 주세요.';
  if (err.kind === 'token') return '열쇠(TOKEN)가 맞지 않습니다.';
  if (err.kind === 'offline') return '노트북에 닿지 못했습니다. 노트북 전원·[시작하기.bat]·바뀐 터널 주소를 확인해 주세요.';
  if (err.kind === 'oldver') return '노트북 프로그램이 예전 판입니다(AI 방 API 없음). 업데이트 후 [시작하기.bat]을 다시 실행해 주세요.';
  if (err.kind === 'timeout') return '노트북이 늦게 답합니다. 잠시 뒤 다시 눌러 주세요.';
  return err.message || '노트북이 오류를 돌려줬습니다.';
}

/* ---------------- 그리기 ---------------- */
function renderAll() {
  if (!view.mounted) return;
  renderConn();
  renderCounts();
  renderFlags();
  renderTargets();
  renderTasks();
  renderPeople();
  renderEditor();
  const ver = $('#arAppVer');
  if (ver) ver.textContent = view.data?.version ? ` · 노트북 v${view.data.version}` : '';
}

function setConn(kind, text, sub) {
  const led = $('#arLed');
  if (led) led.className = `led ${kind}`;
  const t = $('#arConn');
  if (t) t.textContent = text;
  if (sub !== undefined) { const s = $('#arSub'); if (s) s.textContent = sub; }
}

function renderConn() {
  const help = $('#arHelp');
  if (!hasCfg()) {
    setConn('off', '노트북 연결 전', '아래 [작업실] 탭에서 주소·열쇠를 먼저 넣어 주세요');
    if (help) {
      help.hidden = false; help.className = 'notice warn';
      help.innerHTML = '<span>🔌</span><span><b>노트북을 먼저 연결해 주세요.</b><br>위 <b>🖥️ 작업실</b> 탭 맨 아래 [노트북 연결 설정]에 터널 주소와 열쇠를 넣으면 AI 방도 같이 열립니다.</span>';
    }
    return;
  }
  if (!view.data) {
    setConn('off', 'AI 방에 닿지 않음', '노트북이 꺼져 있거나 터널 주소가 바뀌었는지 확인해 주세요');
    if (help) {
      help.hidden = false; help.className = 'notice bad';
      help.innerHTML = `<span>⚠️</span><span>${esc(view.error || 'AI 방 상태를 받지 못했습니다.')}</span>`;
    }
    return;
  }
  const d = view.data;
  const c = d.counts || {};
  const ext = d.externals || [];
  setConn((c.working || 0) > 0 ? 'busy' : 'on',
    `AI 방 연결됨${d.version ? ` · 노트북 v${d.version}` : ''}`,
    `입장 ${fmtNum((d.members || []).length)}명 · AI ${fmtNum(ext.length)} · 지금 ${String(d.now || '').slice(11, 16)}`);
  if (help) help.hidden = true;
}

function renderCounts() {
  const c = view.data?.counts || {};
  const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
  const has = !!view.data;
  set('#arCPending', has ? fmtNum(c.pending || 0) : '-');
  set('#arCWorking', has ? fmtNum(c.working || 0) : '-');
  set('#arCDone', has ? fmtNum(c.done || 0) : '-');
  set('#arCMembers', has ? fmtNum(((view.data.members || []).length + (view.data.externals || []).length)) : '-');
  // 탭 배지(대기·작업중)를 바깥 화면에 알려 줍니다.
  try {
    window.dispatchEvent(new CustomEvent('airoom:counts', {
      detail: { pending: has ? (c.pending || 0) : 0, working: has ? (c.working || 0) : 0 }
    }));
  } catch (e) { /* noop */ }
}

function renderFlags() {
  const box = $('#arFlags');
  if (!box) return;
  const d = view.data;
  if (!d) { box.innerHTML = ''; return; }
  const lg = d.login || {};
  const ext = d.externals || [];
  const assistants = ext.filter((x) => x.group === 'assistant');
  const tools = ext.filter((x) => x.group !== 'assistant');
  const chips = [];
  chips.push(`<span class="pc-chip ${lg.logged_in === true ? 'on' : lg.logged_in === false ? 'bad' : ''}">${lg.logged_in === true ? '🟢 네이버 로그인' : lg.logged_in === false ? '🔴 네이버 로그인 필요' : '⚪ 로그인 미확인'}</span>`);
  chips.push(`<span class="pc-chip">🤖 AI 비서 ${assistants.length}</span>`);
  chips.push(`<span class="pc-chip">🧰 AI 도구 ${tools.length}</span>`);
  if (d.now) chips.push(`<span class="pc-chip">🕒 노트북 ${esc(String(d.now).slice(5, 16))}</span>`);
  box.innerHTML = chips.join('');
}

/* ---- 대상 목록 ---- */
function targetOptions() {
  const d = view.data;
  if (!d) return [];               // 상태를 받기 전에는 목록을 만들지 않습니다(방 전체가 기본으로 잡히지 않게)
  const out = [];
  (d.members || []).forEach((m) => out.push({
    v: `pickle:${m.id}`,
    label: `${m.ico || '•'} ${m.name}${m.rel ? ` · ${m.rel}` : ''}`
  }));
  if (out.length) out.push({ v: 'all:all', label: '👥 방 전체 (피클 7인 + 노트북)' });
  (d.externals || []).forEach((m) => out.push({
    v: `external:${m.id}`,
    label: `${m.ico || '🤖'} ${m.name}${m.group === 'assistant' ? ' (AI 비서)' : (m.role ? ` · ${m.role}` : '')}`
  }));
  return out;
}

function renderTargets() {
  const sel = $('#arTarget');
  if (!sel) return;
  const opts = targetOptions();
  if (!opts.length) { sel.innerHTML = '<option value="">대상 없음</option>'; view.target = ''; return; }
  const cur = view.target || sel.value || '';
  // 사장님이 다른 칸에 입력 중이면 select 는 건드리지 않습니다(입력이 끊기지 않게).
  const focused = document.activeElement === sel;
  if (!focused) {
    sel.innerHTML = opts.map((o) => `<option value="${esc(o.v)}">${esc(o.label)}</option>`).join('');
    const fallback = opts.some((o) => o.v === 'pickle:main') ? 'pickle:main' : opts[0].v;
    if (cur && opts.some((o) => o.v === cur)) sel.value = cur;
    else { sel.value = fallback; }
    view.target = sel.value;
  }
  renderTargetHint();
}

function renderTargetHint() {
  const sel = $('#arTarget');
  const hint = $('#arTargetHint');
  if (!hint) return;
  const v = (sel && sel.value) || view.target || '';
  const [kind, id] = v.split(':');
  const d = view.data || {};
  let txt = '';
  if (kind === 'external') {
    const e = (d.externals || []).find((x) => x.id === id);
    txt = !e ? '' : e.url
      ? `보내면 지시문이 복사되고 ${e.name} 화면이 열립니다 — 붙여넣기만 하면 됩니다.`
      : `‘${e.name}’에 연결 주소가 없습니다. [설정]에서 넣어 주세요.`;
  } else if (kind === 'all') {
    txt = '방에 있는 피클 모두에게 같은 지시를 남깁니다 — 보내기 전에 확인해 주세요.';
  } else {
    const m = (d.members || []).find((x) => x.id === id);
    if (m) txt = `${m.status || '대기'} · ${(m.doing || m.role || '').slice(0, 70)}`;
  }
  hint.textContent = txt;
  const openBtn = $('#arOpen');
  const copyBtn = $('#arCopy');
  if (openBtn) openBtn.hidden = kind !== 'external';
  if (copyBtn) copyBtn.hidden = kind !== 'external';
}

/* ---- 지시 목록 ---- */
function renderTasks() {
  const box = $('#arTasks');
  if (!box) return;
  const d = view.data;
  if (!d) { box.innerHTML = '<div class="tiny muted">AI 방 상태를 불러오면 지시가 보입니다.</div>'; return; }
  const labels = d.labels || {};
  const rows = d.tasks || [];
  const c = d.counts || {};
  const cnt = $('#arTaskCnt');
  if (cnt) cnt.textContent = `대기 ${c.pending || 0} · 작업중 ${c.working || 0} · 완료 ${c.done || 0} · 전체 ${c.total || rows.length}`;
  if (!rows.length) {
    box.innerHTML = '<div class="tiny muted">아직 지시가 없습니다. 위에서 첫 지시를 남겨 보세요.</div>';
    return;
  }
  const limit = view.showAll ? 40 : 8;
  const show = rows.slice(0, limit);
  box.innerHTML = show.map((t) => {
    const st = t.status || 'pending';
    const cls = STATUS_CLS[st] || '';
    const label = labels[st] || st;
    const canChange = st !== 'done' && st !== 'cancelled';
    const btns = canChange ? `
      <div class="ar-task-btns">
        ${st === 'pending' ? `<button class="btn btn-sm" type="button" data-task="${esc(t.id)}" data-status="working">진행중</button>` : ''}
        <button class="btn btn-sm btn-primary" type="button" data-task="${esc(t.id)}" data-status="done">완료</button>
        <button class="btn btn-sm btn-ghost" type="button" data-task="${esc(t.id)}" data-status="cancelled">취소</button>
      </div>` : '';
    return `<div class="ar-task ${cls}">
      <div class="ar-task-top">
        <span class="ar-st ${cls}">${esc(label)}</span>
        <b>${esc(t.target_name || '')}</b>
        <span class="tiny muted">${esc(String(t.created_at || '').slice(5, 16))}</span>
      </div>
      <div class="ar-task-text">${esc(t.text || '')}</div>
      ${t.note ? `<div class="tiny muted">${esc(t.note)}</div>` : ''}
      ${t.result ? `<div class="tiny muted">결과: ${esc(t.result)}</div>` : ''}
      ${btns}
    </div>`;
  }).join('') + (rows.length > limit
    ? `<button class="btn btn-sm btn-block mt10" type="button" id="arTaskMore">${rows.length - limit}건 더 보기</button>`
    : '')
   + (view.showAll && rows.length > 8
    ? '<button class="btn btn-sm btn-block mt10" type="button" id="arTaskMore">접기</button>'
    : '');
}

/* ---- 방 식구 ---- */
function renderPeople() {
  const d = view.data;
  const membersBox = $('#arMembers');
  const assistBox = $('#arAssistants');
  const toolBox = $('#arTools');
  if (!d) {
    [membersBox, assistBox, toolBox].forEach((b) => { if (b) b.innerHTML = '<div class="tiny muted">불러오는 중…</div>'; });
    return;
  }
  if (membersBox) membersBox.innerHTML = (d.members || []).map(memberCard).join('') || '<div class="tiny muted">방에 아무도 없습니다.</div>';
  const ext = d.externals || [];
  const assistants = ext.filter((x) => x.group === 'assistant');
  const tools = ext.filter((x) => x.group !== 'assistant');
  if (assistBox) assistBox.innerHTML = assistants.length
    ? assistants.map((m) => extCard(m, true)).join('')
    : '<div class="tiny muted">AI 비서가 없습니다. [+ 초대]로 추가해 주세요.</div>';
  if (toolBox) toolBox.innerHTML = tools.length
    ? tools.map((m) => extCard(m, false)).join('')
    : '<div class="tiny muted">AI 도구가 없습니다. [+ 초대]로 추가해 주세요.</div>';
}

function memberCard(m) {
  const st = m.status || '대기';
  const stCls = m.status_cls === 'working' || st === '작업중' ? 'working' : (st === '대기' ? 'pending' : '');
  const cnt = m.counts || {};
  const tasks = (view.data?.tasks || []).filter((t) =>
    (t.target_type === 'pickle' && t.target === m.id) || t.target_type === 'all');
  const duties = (m.duties || []).filter((x) => x && (x.s || x.t));
  const cls = m.kind === 'pc' ? 'pc' : (m.id === 'main' ? 'me' : '');
  return `<div class="ar-person ${cls}${st === '작업중' ? ' busy' : ''}">
    <div class="ar-person-top">
      <span class="ar-ico">${esc(m.ico || '•')}</span>
      <div class="ar-who">
        <b>${esc(m.name)}</b>
        <span class="ar-meta">${esc([m.rel, m.handle].filter(Boolean).join(' · ') || m.role || '')}</span>
      </div>
      <span class="ar-st ${stCls}">${esc(st)}</span>
    </div>
    <div class="ar-doing"><b>지금</b> ${esc((m.doing || m.role || '').slice(0, 160))}</div>
    <div class="ar-nums">
      ${m.next_time ? `<span>다음 ${esc(m.next_time)}</span>` : ''}
      <span>대기 ${fmtNum(cnt.pending || 0)}</span>
      <span>작업 ${fmtNum(cnt.working || 0)}</span>
      <span>완료 ${fmtNum(cnt.done || 0)}</span>
      ${tasks.length ? `<span>방 지시 ${fmtNum(tasks.length)}</span>` : ''}
    </div>
    ${duties.length ? `<details class="ar-sched">
      <summary>정기 일정 ${duties.length}개</summary>
      <ul>${duties.slice(0, 12).map((x) => `<li>${x.t ? `<em>${esc(x.t)}</em>` : ''}${esc(x.s || '')}${x.last_at ? ` <span class="ok">✓ ${esc(x.last_at)}</span>` : ''}</li>`).join('')}</ul>
    </details>` : ''}
    <div class="ar-btns">
      <button class="btn btn-sm btn-primary" type="button" data-pick="pickle:${esc(m.id)}">일 시키기</button>
    </div>
  </div>`;
}

function extCard(m, assistant) {
  const tasks = (view.data?.tasks || []).filter((t) => t.target_type === 'external' && t.target === m.id);
  const working = tasks.filter((t) => t.status === 'working').length;
  const pending = tasks.filter((t) => t.status === 'pending').length;
  const st = working ? '작업중' : '대기';
  return `<div class="ar-person ai${working ? ' busy' : ''}">
    <div class="ar-person-top">
      <span class="ar-ico">${esc(m.ico || '🤖')}</span>
      <div class="ar-who">
        <b>${esc(m.name)}</b>
        <span class="ar-meta">${esc(assistant ? 'AI 비서' : (m.role || 'AI 도구'))}${m.note ? ` · ${esc(m.note)}` : ''}</span>
      </div>
      <span class="ar-st ${working ? 'working' : 'pending'}">${esc(st)}</span>
    </div>
    <div class="ar-doing">${m.url ? `<span class="ar-url">${esc(m.url)}</span>` : '<span class="tiny muted">연결 주소 없음 — [설정]에서 넣어 주세요</span>'}</div>
    <div class="ar-nums"><span>보낸 지시 대기 ${pending}</span><span>작업중 ${working}</span></div>
    <div class="ar-btns">
      <button class="btn btn-sm btn-primary" type="button" data-pick="external:${esc(m.id)}">일 시키기</button>
      <button class="btn btn-sm" type="button" data-openurl="${esc(m.id)}">웹 열기</button>
      <button class="btn btn-sm btn-ghost" type="button" data-edit="${esc(m.id)}">설정</button>
      <button class="btn btn-sm btn-ghost" type="button" data-del="${esc(m.id)}">내보내기</button>
    </div>
  </div>`;
}

/* ---- 외부 AI 추가·수정 ---- */
function findExt(id) {
  return (view.data?.externals || []).find((x) => x.id === id) || null;
}

function renderEditor() {
  const box = $('#arEditor');
  if (!box) return;
  if (!view.editor) {
    box.dataset.ed = '';
    box.innerHTML = '';
    return;
  }
  // 같은 AI 편집창이 이미 열려 있으면 다시 그리지 않습니다(15초 새로고침에 입력 중인 값이 지워지지 않게).
  if (box.dataset.ed === view.editor && box.children.length) return;
  box.dataset.ed = view.editor;
  const cur = view.editor === 'new' ? null : findExt(view.editor);
  const group = (cur && cur.group) || 'tool';
  box.innerHTML = `<div class="ar-editor">
    <div class="row" style="justify-content:space-between">
      <b>${cur ? `✏️ ${esc(cur.name)} 설정` : '➕ 새 AI 초대'}</b>
      <span class="tiny muted">${group === 'assistant' ? 'AI 비서' : 'AI 도구'}로 들어갑니다</span>
    </div>
    <div class="field mt10"><label for="arEdName">이름</label>
      <input id="arEdName" type="text" value="${esc(cur ? cur.name : '')}" placeholder="예) 뮤즈" autocomplete="off"></div>
    <div class="row" style="gap:8px">
      <div class="field" style="flex:0 0 76px"><label for="arEdIco">아이콘</label>
        <input id="arEdIco" type="text" value="${esc(cur ? (cur.ico || '') : '🤖')}" placeholder="🪄" autocomplete="off"></div>
      <div class="field" style="flex:1;min-width:0"><label for="arEdRole">하는 일·역할</label>
        <input id="arEdRole" type="text" value="${esc(cur ? (cur.role || '') : '')}" placeholder="예) 일정 정리 · 문서 요약" autocomplete="off"></div>
    </div>
    <div class="field"><label for="arEdUrl">웹 주소(연결 URL)</label>
      <input id="arEdUrl" type="url" value="${esc(cur ? (cur.url || '') : '')}" placeholder="https://…" inputmode="url" autocomplete="off" spellcheck="false"></div>
    <div class="field"><label for="arEdNote">메모 (선택)</label>
      <input id="arEdNote" type="text" value="${esc(cur ? (cur.note || '') : '')}" placeholder="예) 새벽엔 꺼 둠 / 계정은 OO으로" autocomplete="off"></div>
    <div class="row">
      <button class="btn btn-primary btn-sm" id="arEditSave" type="button" data-id="${esc(cur ? cur.id : '')}" data-group="${esc(group)}">${cur ? '저장' : '초대하기'}</button>
      <button class="btn btn-sm btn-ghost" id="arEditCancel" type="button">취소</button>
    </div>
  </div>`;
}

/* ---------------- 동작 ---------------- */
function pickTarget(value) {
  view.target = value;
  const sel = $('#arTarget');
  if (sel) sel.value = value;
  renderTargetHint();
  const ta = $('#arText');
  const [kind] = value.split(':');
  if (ta) {
    ta.scrollIntoView({ block: 'center', behavior: 'smooth' });
    ta.focus();
  }
  if (kind === 'external') {
    const e = findExt(value.split(':')[1]);
    toast(e ? `${e.name}에게 지시할 내용을 적고 [지시 보내기]를 누르세요.` : '대상을 찾지 못했습니다.');
  }
}

async function sendTask(btn) {
  if (view.sending) return;
  const text = ($('#arText')?.value || '').trim();
  if (!text) { toast('지시 내용을 적어 주세요'); return; }
  if (!hasCfg()) { toast('먼저 노트북을 연결해 주세요'); return; }
  const sel = $('#arTarget');
  const [kind, id] = ((sel && sel.value) || view.target || 'all:all').split(':');
  view.sending = true;
  if (btn) { btn.disabled = true; btn.dataset.label = btn.textContent; btn.textContent = '보내는 중…'; }
  try {
    const r = await call('/api/ai-room/task', { method: 'POST', body: { target_type: kind, target: id, text } });
    const ta = $('#arText');
    if (ta) ta.value = '';
    if (kind === 'external') {
      if (r.prompt) await copyText(r.prompt, `${r.target_name} 지시문을 복사했습니다 — 그 AI 화면에 붙여넣으세요`);
      if (r.open_url) window.open(r.open_url, '_blank');
    } else {
      toast(`${r.target_name}에게 지시를 남겼습니다${r.queue_id ? ' · 피클 큐에도 들어갔습니다' : ''}`);
    }
    await refresh({ quiet: true });
  } catch (err) {
    toast(errText(err), 3200);
  } finally {
    view.sending = false;
    if (btn) { btn.disabled = false; if (btn.dataset.label) { btn.textContent = btn.dataset.label; delete btn.dataset.label; } }
  }
}

async function setStatus(id, status, btn) {
  if (!id || !status) return;
  if (btn) { btn.disabled = true; btn.dataset.label = btn.textContent; btn.textContent = '…'; }
  try {
    await call('/api/ai-room/task/status', { method: 'POST', body: { id, status } });
    toast(`상태를 바꿨습니다: ${{ pending: '대기', working: '진행중', done: '완료', cancelled: '취소' }[status] || status}`);
    await refresh({ quiet: true });
  } catch (err) {
    toast(errText(err), 3200);
    if (btn) { btn.disabled = false; if (btn.dataset.label) { btn.textContent = btn.dataset.label; delete btn.dataset.label; } }
  }
}

function openUrl(id) {
  const e = findExt(id);
  if (!e) { toast('그 AI를 찾지 못했습니다.'); return; }
  if (!e.url) { toast(`‘${e.name}’에 아직 연결 주소가 없습니다. [설정]에서 넣어 주세요.`); view.editor = id; renderEditor(); return; }
  window.open(e.url, '_blank');
}

function openTarget() {
  const sel = $('#arTarget');
  const [kind, id] = ((sel && sel.value) || view.target || '').split(':');
  if (kind === 'external') { openUrl(id); return; }
  toast('피클·노트북은 [일 시키기]로 지시를 남겨 주세요.');
}

async function copyPrompt() {
  const sel = $('#arTarget');
  const [kind, id] = ((sel && sel.value) || view.target || '').split(':');
  if (kind !== 'external') return;
  const e = findExt(id);
  const text = ($('#arText')?.value || '').trim();
  if (!e) return;
  if (!text) { toast('복사할 지시 내용을 먼저 적어 주세요'); return; }
  await copyText(`[${e.name}] ${text}`, '지시문을 복사했습니다');
}

async function saveMember(btn) {
  const name = ($('#arEdName')?.value || '').trim();
  if (!name) { toast('AI 이름을 적어 주세요'); return; }
  const body = {
    id: btn?.dataset.id || '',
    group: btn?.dataset.group || 'tool',
    name,
    ico: ($('#arEdIco')?.value || '').trim() || '🤖',
    role: ($('#arEdRole')?.value || '').trim(),
    url: ($('#arEdUrl')?.value || '').trim(),
    note: ($('#arEdNote')?.value || '').trim()
  };
  if (btn) { btn.disabled = true; btn.dataset.label = btn.textContent; btn.textContent = '저장 중…'; }
  try {
    await call('/api/ai-room/member', { method: 'POST', body });
    toast(`${name} 설정을 저장했습니다`);
    view.editor = '';
    await refresh({ quiet: true });
  } catch (err) {
    toast(errText(err), 3200);
    if (btn) { btn.disabled = false; if (btn.dataset.label) { btn.textContent = btn.dataset.label; delete btn.dataset.label; } }
  }
}

async function deleteMember(id) {
  const e = findExt(id);
  if (!e) return;
  if (!window.confirm(`${e.name}을(를) 방에서 내보낼까요? (나중에 [+ 초대]로 다시 넣을 수 있습니다.)`)) return;
  try {
    await call('/api/ai-room/member/delete', { method: 'POST', body: { id } });
    toast(`${e.name}을(를) 내보냈습니다`);
    if (view.editor === id) view.editor = '';
    await refresh({ quiet: true });
  } catch (err) {
    toast(errText(err), 3200);
  }
}
