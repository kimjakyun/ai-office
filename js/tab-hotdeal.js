/* 🔥 핫딜·오픈방 + 💬 AI 작업 채팅 탭 (폰) — 집 노트북 pc-worker 를 폰에서.
   ─ 노트북 API:
       GET  /api/hotdeal/state           방·상품 목록
       POST /api/hotdeal/item            상품 저장(문안 미리보기 포함)
       POST /api/hotdeal/copies          상품 문안(스레드 글 + 고정댓글 + 오픈방 카드)
       POST /api/hotdeal/threads/post    스레드에 게시(job)
       POST /api/ai-chat/send            글만 쓰면 노트북 AI 가 할 일을 골라 실행
       POST /api/ai-chat/run             확인 필요 계획 실행
       GET  /api/ai-chat/state           대화·대기 계획
   ─ 이 화면은 노트북 상태를 보여 주고, 사장님이 누를 때만 실행합니다(스스로 아무것도 보내지 않음). */
import { $, esc, toast, copyText } from './ui.js';
import { hasCfg, call, waitJob, WorkerError } from './worker.js';

const TICK = 20000;
const view = {
  mounted: false, standalone: false, isActive: null,
  data: null, chat: null, error: '', busy: '', timer: null,
  copies: null, selItem: '', sig: '', chatSig: '', tpl: [], tplLabel: ''
};

export function initHotdealTab({ standalone = false, isActive = null } = {}) {
  if (view.mounted) return;
  view.standalone = standalone;
  view.isActive = typeof isActive === 'function' ? isActive : () => true;
  mount();
  bind();
  view.mounted = true;
  if (hasCfg()) refresh({ quiet: true });
  else renderAll();
  schedule();
}

export function showHotdeal() {
  if (!view.mounted) return;
  renderAll();
  if (hasCfg()) refresh({ quiet: true });
  schedule();
}

export function hideHotdeal() { clearTimeout(view.timer); }

function isActive() {
  if (view.standalone) {
    try { return !!view.isActive(); } catch (e) { return true; }
  }
  return /^#pc(\/|$)/.test(location.hash || '') || !!view.isActive?.();
}

function schedule(delay = null) {
  clearTimeout(view.timer);
  const wait = delay == null ? TICK : delay;
  view.timer = setTimeout(async () => {
    if (document.visibilityState === 'visible' && isActive() && hasCfg()) await refresh({ quiet: true });
    schedule();
  }, wait);
}

/* ---------------- 뼈대 ---------------- */
function mount() {
  const hd = $('#hotdealRoot');
  if (hd && hd.dataset.mounted !== '1') {
    hd.dataset.mounted = '1';
    hd.innerHTML = `
  <div class="card">
    <div class="card-head">
      <div class="ic">🔥</div>
      <div><h3>핫딜 · 오픈채팅방</h3><div class="desc">오늘의 핫딜 · 오픈채팅방 유입 링크 · 1탭 문안 복사 · 노트북에서 스레드 게시</div></div>
      <div class="right"><button class="btn btn-sm btn-ghost" id="hdRefresh" type="button">새로고침</button></div>
    </div>
    <div class="pc-flags" id="hdFlags"></div>
    <div class="notice" id="hdHelp" hidden></div>
    <div id="hdCopiesOut"></div>
  </div>

  <div class="card" id="hdListCard">
    <div class="card-head">
      <div class="ic">🛍️</div>
      <div><h3>오늘의 핫딜</h3><div class="desc" id="hdListDesc">노트북에 저장된 핫딜 상품</div></div>
    </div>
    <div id="hdList"><div class="tiny muted">불러오는 중…</div></div>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="ic">💬</div>
      <div><h3>오픈채팅방 유입 링크</h3><div class="desc">스레드 고정댓글·오픈방 카드에 붙는 카카오 오픈채팅방</div></div>
    </div>
    <div id="hdRooms"><div class="tiny muted">불러오는 중…</div></div>
  </div>

  <div class="card" id="hdTplCard">
    <div class="card-head">
      <div class="ic">📣</div>
      <div><h3>기본 템플릿 · 오늘의 오픈방 카드</h3><div class="desc">스하리(품앗이) 부탁 글 · 오픈채팅방 홍보글 · 신규 오픈 인사글 · 매일 오픈방 카드(상품+제휴 링크)</div></div>
    </div>
    <div class="row" style="flex-wrap:wrap;gap:8px;margin-top:6px">
      <select id="hdTplRoom" style="max-width:200px"></select>
      <button class="btn btn-sm btn-primary" type="button" data-hdtpl="sahari">🤝 스하리 품앗이 글</button>
      <button class="btn btn-sm" type="button" data-hdtpl="openchat_promo">📣 오픈방 홍보글</button>
      <button class="btn btn-sm" type="button" data-hdtpl="openchat_new">👋 신규 오픈 인사글</button>
      <button class="btn btn-sm" type="button" id="hdDailyBtn">📅 오늘의 오픈방 카드</button>
    </div>
    <div id="hdTplOut"></div>
    <div class="hr" style="margin:12px 0 8px"></div>
    <h4 style="margin:0 0 6px">🤝 스하리·반하리 자동 품앗이 <span class="tiny muted">스하리한 사람 글에 하트·리포·반하리 답글 (홍보 링크 없음)</span></h4>
    <div class="row" style="flex-wrap:wrap;gap:8px">
      <select id="hdSeuHandle" style="max-width:210px">
        <option value="yujamong.mall">@yujamong.mall (유자몽만물)</option>
        <option value="youja087809">@youja087809 (명품실속상회)</option>
        <option value="jakyun_kim">@jakyun_kim (반짝반짝홈케어)</option>
      </select>
      <button class="btn btn-sm" type="button" id="hdSeuPreview">👀 미리보기</button>
      <button class="btn btn-sm btn-primary" type="button" id="hdSeuGo">🤝 자동으로 돌리기</button>
    </div>
    <div class="tiny muted mt6">스하리 글 검색·활동·내 글 반응에서 상대를 찾아 좋아요 + 리포스트 + 반하리 답글을 답니다. 건당 25초 간격 · 하루 20곳까지 · 같은 글 다시 안 함.</div>
    <div id="hdSeuOut"></div>
  </div>

  <details class="pc-sec" id="hdAddSec">
    <summary><span class="ic">➕</span>핫딜 상품 넣기 (노트북에 저장)</summary>
    <div class="pc-sec-body">
      <div class="field"><label for="hdAddRoom">방</label><select id="hdAddRoom"></select></div>
      <div class="field"><label for="hdAddName">상품명</label><input type="text" id="hdAddName" placeholder="예: 유자몽 120번 무선 미니 청소기" autocomplete="off"></div>
      <div class="row" style="flex-wrap:nowrap">
        <input type="text" id="hdAddList" placeholder="정가(원)" inputmode="numeric" autocomplete="off">
        <input type="text" id="hdAddPrice" placeholder="할인가(원)" inputmode="numeric" autocomplete="off">
      </div>
      <div class="row mt6" style="flex-wrap:nowrap">
        <input type="url" id="hdAddUrl" placeholder="상품 원본 URL" inputmode="url" autocomplete="off">
      </div>
      <div class="row mt6" style="flex-wrap:nowrap">
        <input type="url" id="hdAddLink" placeholder="제휴 링크(선택)" inputmode="url" autocomplete="off">
      </div>
      <div class="row mt6" style="flex-wrap:nowrap">
        <button class="btn btn-sm btn-primary" id="hdAddGo" type="button">저장하고 문안 만들기</button>
      </div>
      <div id="hdAddOut"></div>
    </div>
  </details>`;
  }
  const ac = $('#aichatRoot');
  if (ac && ac.dataset.mounted !== '1') {
    ac.dataset.mounted = '1';
    ac.innerHTML = `
  <div class="card">
    <div class="card-head">
      <div class="ic">💬</div>
      <div><h3>AI 작업 채팅</h3><div class="desc">글만 쓰면 노트북의 무료 AI가 할 일을 골라 실행합니다 — 핫딜·스레드·퍼블러·플레이스·현황</div></div>
      <div class="right"><button class="btn btn-sm btn-ghost" id="acRefresh" type="button">새로고침</button></div>
    </div>
    <div class="pc-flags" id="acFlags"></div>
    <div id="acLog" class="hd-chat"><div class="tiny muted">불러오는 중…</div></div>
    <div id="acPlan"></div>
    <div class="row mt10" style="flex-wrap:nowrap">
      <input type="text" id="acInput" placeholder="예: 유자몽 120번 핫딜 오픈방 글 만들어서 복사해줘" autocomplete="off">
      <button class="btn btn-sm btn-primary" id="acSend" type="button">보내기</button>
    </div>
    <div class="row mt6" id="acChips" style="flex-wrap:wrap"></div>
  </div>`;
  }
}

/* ---------------- 이벤트 ---------------- */
function bind() {
  const hd = $('#hotdealRoot');
  if (hd && hd.dataset.bound !== '1') {
    hd.dataset.bound = '1';
    hd.addEventListener('click', async (e) => {
      if (e.target.closest('#hdRefresh')) { refresh({ quiet: false }); return; }
      const cp = e.target.closest('[data-hdcopy]');
      if (cp) { await copyText(cp.dataset.hdcopy || '', '복사했습니다 ✅'); return; }
      const pick = e.target.closest('[data-hdpick]');
      if (pick) { await pickItem(pick.dataset.hdpick, pick); return; }
      const post = e.target.closest('[data-hdpost]');
      if (post) { await postThreads(post.dataset.hdpost, post); return; }
      const cop = e.target.closest('[data-hdcopies]');
      if (cop) { await copiesForItem(cop.dataset.hdcopies, cop); return; }
      if (e.target.closest('#hdAddGo')) { await addItem(); return; }
      const tplBtn = e.target.closest('[data-hdtpl]');
      if (tplBtn) { await loadTemplate(tplBtn.dataset.hdtpl, tplBtn); return; }
      if (e.target.closest('#hdDailyBtn')) { await loadDailyCards(e.target.closest('#hdDailyBtn')); return; }
      const tp = e.target.closest('[data-tplcopy]');
      if (tp) { const b = view.tpl[Number(tp.dataset.tplcopy)]; if (b) await copyText(b.text || '', '복사했습니다 ✅'); return; }
      if (e.target.closest('#hdSeuPreview')) { await runSeuhari(false, e.target.closest('#hdSeuPreview')); return; }
      if (e.target.closest('#hdSeuGo')) { await runSeuhari(true, e.target.closest('#hdSeuGo')); return; }
    });
  }
  const ac = $('#aichatRoot');
  if (ac && ac.dataset.bound !== '1') {
    ac.dataset.bound = '1';
    ac.addEventListener('click', async (e) => {
      if (e.target.closest('#acRefresh')) { refresh({ quiet: false }); return; }
      if (e.target.closest('#acSend')) { await sendChat(); return; }
      const chip = e.target.closest('[data-acq]');
      if (chip) { const el = $('#acInput'); if (el) el.value = chip.dataset.acq; await sendChat(); return; }
      const run = e.target.closest('[data-acrun]');
      if (run) { await runPlan(run.dataset.acrun, run); return; }
      const can = e.target.closest('[data-accancel]');
      if (can) { await cancelPlan(can.dataset.accancel); return; }
    });
    ac.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && e.target.id === 'acInput') { e.preventDefault(); sendChat(); }
    });
  }
}

/* ---------------- 받아오기 ---------------- */
async function refresh({ quiet = true } = {}) {
  if (!hasCfg()) { view.data = null; view.chat = null; renderAll(); return; }
  try {
    const [hd, ac] = await Promise.all([
      call('/api/hotdeal/state', { timeout: 15000 }),
      call('/api/ai-chat/state?limit=30', { timeout: 15000 }).catch(() => null)
    ]);
    view.data = hd; view.chat = ac; view.error = '';
  } catch (err) {
    view.error = errText(err);
    if (!quiet) toast(view.error, 3200);
  }
  renderAll();
}

function errText(err) {
  if (!(err instanceof WorkerError)) return '알 수 없는 오류가 났습니다.';
  if (err.kind === 'offline') return '노트북에 닿지 못했습니다. 같은 와이파이면 [📡 같은 와이파이 PC 찾기]를 눌러 보세요.';
  if (err.kind === 'token') return '열쇠가 맞지 않습니다. QR·1줄 코드로 다시 연결해 주세요.';
  if (err.kind === 'timeout') return '노트북이 늦게 답합니다. 잠시 뒤 다시 눌러 주세요.';
  return err.message || '노트북이 오류를 돌려줬습니다.';
}

/* ---------------- 그리기 ---------------- */
function renderAll() {
  if (!view.mounted) return;
  renderFlags();
  renderList();
  renderRooms();
  renderCopies();
  renderTpl();
  renderChat();
}

function renderFlags() {
  const box = $('#hdFlags');
  if (box) {
    const d = view.data;
    if (!d) {
      box.innerHTML = `<span class="pc-chip ${hasCfg() ? '' : 'bad'}">${hasCfg() ? (view.error ? '🔴 노트북 연결 안 됨' : '연결 확인 중…') : '연결 전'}</span>`;
    } else {
      const c = d.counts || {};
      box.innerHTML =
        `<span class="pc-chip on">🔥 핫딜 ${c.items || 0}</span>` +
        `<span class="pc-chip">📣 오픈채팅방 ${c.openchat_rooms || 0}/${c.rooms || 0}</span>` +
        `<span class="pc-chip ${c.posted ? 'on' : ''}">🧵 게시 ${c.posted || 0}</span>` +
        `<span class="pc-chip">🕒 ${esc(String(d.now || '').slice(11, 16))}</span>`;
    }
    const help = $('#hdHelp');
    if (help) {
      if (view.error) { help.hidden = false; help.className = 'notice bad'; help.innerHTML = `<span>⚠️</span><span>${esc(view.error)}</span>`; }
      else help.hidden = true;
    }
  }
  const acBox = $('#acFlags');
  if (acBox) {
    const llm = view.chat?.llm;
    acBox.innerHTML =
      `<span class="pc-chip ${llm?.has_key ? 'on' : ''}">${llm?.has_key ? ('🤖 ' + esc(llm.model || 'AI')) : '🤖 AI 키 없음 — 규칙 라우터'}</span>` +
      `<span class="pc-chip">${(view.chat?.pending || []).length ? ('⏳ 확인 대기 ' + (view.chat?.pending || []).length) : '대기 없음'}</span>`;
  }
}

function priceHtml(it) {
  const p = (v) => Number(v || 0).toLocaleString('ko-KR');
  let s = '';
  if (it.list_price) s += `<span class="tiny muted" style="text-decoration:line-through">${p(it.list_price)}원</span> `;
  if (it.price) s += `<b>${p(it.price)}원</b>`;
  if (it.diff) s += `<span class="tiny muted"> · ${p(it.diff)}원 차이</span>`;
  return s || '<span class="tiny muted">가격 확인 필요</span>';
}

function renderList() {
  const box = $('#hdList');
  if (!box) return;
  const d = view.data;
  if (!d) { box.innerHTML = '<div class="tiny muted">노트북에 연결되면 핫딜 목록이 여기에 나옵니다.</div>'; return; }
  const items = d.items || [];
  const desc = $('#hdListDesc');
  if (desc) desc.textContent = `저장된 핫딜 ${items.length}개 — [문안]을 누르면 스레드 글·고정댓글·오픈방 카드가 만들어집니다`;
  if (!items.length) { box.innerHTML = '<div class="tiny muted">아직 저장된 핫딜 상품이 없습니다. 아래 [핫딜 상품 넣기]로 첫 상품을 넣어 보세요.</div>'; return; }
  const rooms = d.rooms || [];
  const rmap = {}; rooms.forEach((r) => { rmap[r.id] = r; });
  box.innerHTML = items.map((it) => {
    const r = rmap[it.room_id] || {};
    const st = it.status === 'posted' ? '<span class="pc-chip on">게시됨</span>' : '<span class="pc-chip">초안</span>';
    return `<div class="hd-item">
      <div class="hd-item-top"><b>${esc(it.name || '')}</b> ${st}</div>
      <div class="tiny">${priceHtml(it)} ${it.mall ? `· ${esc(it.mall)}` : ''} ${it.memo ? `· ${esc(it.memo)}` : ''}</div>
      <div class="tiny muted">${esc(r.short || r.name || it.room_id || '')} · ${r.threads_handle ? '@' + esc(r.threads_handle) : '스레드 계정 없음'}</div>
      <div class="row mt6" style="flex-wrap:wrap">
        <button class="btn btn-sm btn-primary" type="button" data-hdpick="${esc(it.id)}">문안</button>
        <button class="btn btn-sm" type="button" data-hdcopies="${esc(it.id)}">문안 복사(오픈방 카드)</button>
        <button class="btn btn-sm" type="button" data-hdpost="${esc(it.id)}">스레드 게시</button>
      </div>
    </div>`;
  }).join('');
}

function renderRooms() {
  const box = $('#hdRooms');
  if (!box) return;
  const d = view.data;
  if (!d) { box.innerHTML = '<div class="tiny muted">—</div>'; return; }
  const rooms = d.rooms || [];
  box.innerHTML = rooms.map((r) => `
    <div class="hd-item">
      <div class="hd-item-top"><b>${esc(r.name || r.id)}</b> <span class="tiny muted">${r.threads_handle ? '@' + esc(r.threads_handle) : ''}</span></div>
      ${r.openchat_url
        ? `<div class="tiny">📣 ${esc(r.openchat_name || '오픈채팅방')}<br><span class="muted">${esc(r.openchat_url)}</span></div>
           <div class="row mt6" style="flex-wrap:wrap">
             <a class="btn btn-sm btn-primary" href="${esc(r.openchat_url)}" target="_blank" rel="noopener">오픈채팅방 열기</a>
             <button class="btn btn-sm" type="button" data-hdcopy="${esc(r.openchat_url)}">링크 복사</button>
           </div>`
        : '<div class="tiny muted">오픈채팅방 주소가 아직 없습니다 — 노트북 [🔥 핫딜·오픈방] 탭에서 넣어 주세요.</div>'}
    </div>`).join('') || '<div class="tiny muted">방이 없습니다.</div>';
  const sel = $('#hdAddRoom');
  if (sel) {
    const cur = sel.value;
    sel.innerHTML = rooms.map((r) => `<option value="${esc(r.id)}">${esc(r.name || r.id)}</option>`).join('');
    if (cur && rooms.some((r) => r.id === cur)) sel.value = cur;
  }
  const tsel = $('#hdTplRoom');
  if (tsel) {
    const cur = tsel.value;
    tsel.innerHTML = rooms.map((r) => `<option value="${esc(r.id)}">${esc(r.short || r.name || r.id)}</option>`).join('');
    if (cur && rooms.some((r) => r.id === cur)) tsel.value = cur;
  }
}

function renderTpl() {
  const box = $('#hdTplOut');
  if (!box) return;
  if (!view.tpl.length) { box.innerHTML = '<div class="tiny muted" style="margin-top:8px">템플릿 버튼을 누르면 여기에 나옵니다 — 복사해서 스레드·오픈채팅방에 붙여넣으세요.</div>'; return; }
  box.innerHTML = `<div class="small" style="margin-top:8px"><b>${esc(view.tplLabel)}</b></div>` + view.tpl.map((b, i) => `
    <div class="hd-copybox">
      <div class="row" style="justify-content:space-between"><b class="small">${esc(b.label)}</b>
        <button class="btn btn-sm" type="button" data-tplcopy="${i}">복사</button></div>
      <div class="hd-text">${esc(b.text)}</div>
      ${b.note ? `<div class="tiny muted mt6">${esc(b.note)}</div>` : ''}
    </div>`).join('');
}

async function loadTemplate(kind, btn) {
  const room = $('#hdTplRoom')?.value || '';
  setBusy(btn, '생성');
  try {
    const r = await call('/api/hotdeal/template', { method: 'POST', body: { kind, room_id: room }, timeout: 15000 });
    view.tplLabel = `${r.label || kind} — ${(r.room || {}).channel || ''} @${(r.room || {}).threads_handle || '계정 없음'}`;
    view.tpl = [{ label: '본문', text: r.text || '' }, { label: '첫 댓글', text: r.first_comment || '' }];
    if (r.openchat_url) view.tpl.push({ label: '오픈채팅방 주소', text: r.openchat_url, note: r.warn || '' });
    renderTpl();
    await copyText(r.text || '', '템플릿 글을 복사했습니다 ✅');
    const box = $('#hdTplOut'); if (box) box.scrollIntoView({ behavior: 'smooth', block: 'center' });
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function loadDailyCards(btn) {
  setBusy(btn, '생성');
  try {
    const r = await call('/api/hotdeal/daily', { timeout: 15000 });
    const cards = r.cards || [];
    view.tplLabel = `📅 오늘의 오픈방 카드 ${cards.length}장 — ${r.note || ''}`;
    view.tpl = cards.map((c) => ({
      label: (c.openchat_name || c.room_name || '') + (c.openchat_url ? ' · ' + c.openchat_url : ''),
      text: c.text || '', note: c.warn || ''
    }));
    renderTpl();
    const box = $('#hdTplOut'); if (box) box.scrollIntoView({ behavior: 'smooth', block: 'center' });
    toast(cards.length ? '오픈방 카드를 만들었습니다 — [복사]로 붙여넣으세요' : '상품을 먼저 넣어 주세요');
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

function renderCopies() {
  const box = $('#hdCopiesOut');
  if (!box) return;
  const c = view.copies;
  if (!c) { box.innerHTML = ''; return; }
  const t = c.threads || {}, rc = c.room_card || {};
  box.innerHTML = `
    <div class="hd-copybox">
      <b class="small">✍️ ${esc((c.item || {}).name || '문안')}</b>
      <span class="tiny muted"> · ${esc((c.room || {}).name || '')} · @${esc((c.room || {}).threads_handle || '계정 없음')}</span>
      <div class="small" style="margin-top:8px"><b>① 스레드 글</b></div>
      <div class="hd-text" id="hdT1">${esc(t.text || '')}</div>
      <div class="row mt6"><button class="btn btn-sm" type="button" data-hdcopy="${esc(t.text || '')}">① 스레드 글 복사</button></div>
      <div class="small" style="margin-top:10px"><b>② 고정댓글(첫 댓글)</b> <span class="tiny muted">오픈채팅방 유입 링크</span></div>
      <div class="hd-text" id="hdT2">${esc(t.first_comment || '')}</div>
      <div class="row mt6"><button class="btn btn-sm" type="button" data-hdcopy="${esc(t.first_comment || '')}">② 고정댓글 복사</button></div>
      <div class="small" style="margin-top:10px"><b>③ 오픈채팅방 카드</b></div>
      <div class="hd-text" id="hdT3">${esc(rc.text || '')}</div>
      <div class="row mt6" style="flex-wrap:wrap">
        <button class="btn btn-sm" type="button" data-hdcopy="${esc(rc.text || '')}">③ 오픈방 카드 복사</button>
        ${c.openchat_url ? `<a class="btn btn-sm btn-primary" href="${esc(c.openchat_url)}" target="_blank" rel="noopener">오픈채팅방 열기</a>` : ''}
        <button class="btn btn-sm" type="button" data-hdpost="${esc((c.item || {}).id || '')}">스레드에 게시</button>
      </div>
      <div id="hdPostOut" class="tiny muted mt6">${esc(c.warn || '')}</div>
    </div>`;
}

function renderChat() {
  const box = $('#acLog');
  if (!box) return;
  const s = view.chat;
  if (!s) { box.innerHTML = `<div class="tiny muted">${hasCfg() ? '노트북에 연결되면 대화가 여기에 나옵니다.' : '노트북을 먼저 연결해 주세요.'}</div>`; return; }
  const rows = s.messages || [];
  const labels = s.labels || {};
  const sig = rows.map((m) => m.id).join(',') + '|' + (s.pending || []).map((p) => p.id).join(',');
  if (sig !== view.chatSig) {
    view.chatSig = sig;
    box.innerHTML = rows.length ? rows.map((m) => {
      const role = m.role === 'user' ? 'user' : (m.role === 'result' ? 'result' : 'ai');
      const who = role === 'user' ? '사장님' : (role === 'result' ? '결과' : 'AI');
      const bad = (role === 'result' && m.ok === false) ? ' bad' : '';
      const cmd = m.action ? ` <span class="tiny muted">${esc(labels[m.action] || m.action)}</span>` : '';
      return `<div class="hd-msg ${role}${bad}"><div class="who">${who} · ${esc(String(m.at || '').slice(11, 16))}${cmd}</div><div class="txt">${esc(m.text || '')}</div></div>`;
    }).join('') : '<div class="tiny muted">아직 대화가 없습니다. 아래에 “유자몽 120번 핫딜 오픈방 글 만들어서 복사해줘”처럼 적어 보세요.</div>';
    box.scrollTop = box.scrollHeight;
  }
  const plan = $('#acPlan');
  if (plan) {
    plan.innerHTML = (s.pending || []).map((p) => `
      <div class="hd-plan">
        <b>확인해 주세요</b> — ${esc(p.text || '')}
        <div class="tiny muted">${esc(p.label || p.action || '')}</div>
        <div class="row mt6"><button class="btn btn-sm btn-primary" type="button" data-acrun="${esc(p.id)}">실행</button>
        <button class="btn btn-sm btn-ghost" type="button" data-accancel="${esc(p.id)}">취소</button></div>
      </div>`).join('');
  }
  const chips = $('#acChips');
  if (chips && !chips.dataset.done && (s.suggestions || []).length) {
    chips.dataset.done = '1';
    chips.innerHTML = s.suggestions.map((x) => `<button class="btn btn-sm" type="button" data-acq="${esc(x)}">${esc(x)}</button>`).join('');
  }
}

/* ---------------- 동작 ---------------- */
async function copiesForItem(id, btn) {
  if (!id) { toast('상품을 먼저 고르세요'); return; }
  setBusy(btn);
  try {
    const c = await call('/api/hotdeal/copies', { method: 'POST', body: { item_id: id }, timeout: 20000 });
    view.copies = c;
    renderCopies();
    const box = $('#hdCopiesOut');
    if (box) box.scrollIntoView({ behavior: 'smooth', block: 'center' });
    await copyText((c.room_card || {}).text || '', '오픈방 카드를 복사했습니다 ✅');
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function pickItem(id, btn) {
  if (!id) return;
  setBusy(btn);
  try {
    const c = await call('/api/hotdeal/copies', { method: 'POST', body: { item_id: id }, timeout: 20000 });
    view.copies = c; view.selItem = id;
    renderCopies();
    const box = $('#hdCopiesOut');
    if (box) box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    toast('문안을 만들었습니다 — 아래에서 복사하세요');
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function postThreads(id, btn) {
  if (!id) { toast('상품을 먼저 고르세요'); return; }
  if (!view.postArmed || view.postArmed !== id) {
    view.postArmed = id;
    if (btn) btn.textContent = '한 번 더 누르면 실제 게시';
    toast('스레드에 실제로 게시합니다. 한 번 더 눌러 확인해 주세요.');
    setTimeout(() => { view.postArmed = ''; if (btn && btn.dataset.hdpost) btn.textContent = '스레드 게시'; }, 8000);
    return;
  }
  view.postArmed = '';
  setBusy(btn, '스레드 게시');
  const out = $('#hdPostOut');
  if (out) out.textContent = '게시 중… 스레드 브라우저가 열립니다';
  try {
    const r = await call('/api/hotdeal/threads/post', { method: 'POST', body: { item_id: id, confirm: true }, timeout: 20000 });
    if (r.copies && !view.copies) { view.copies = r.copies; renderCopies(); }
    const job = await waitJob(r.job_id, (j) => { if (out) out.textContent = '게시 중… (' + (j.status === 'queued' ? '대기' : '진행') + ')'; });
    const res = job?.result || {};
    if (res.posted) { toast('스레드에 게시했습니다 ✅'); if (out) out.textContent = '✅ @' + (res.handle || '') + ' 게시 완료'; }
    else { const m = res.message || job?.error || '게시하지 못했습니다'; toast(m, 3600); if (out) out.textContent = '⚠️ ' + m; }
    await refresh({ quiet: true });
  } catch (err) { toast(errText(err), 3200); if (out) out.textContent = '⚠️ ' + errText(err); }
  finally { setBusy(null); }
}

async function addItem() {
  const name = ($('#hdAddName')?.value || '').trim();
  if (!name) { toast('상품명을 넣어 주세요'); return; }
  const btn = $('#hdAddGo');
  setBusy(btn, '저장');
  try {
    const body = {
      room_id: $('#hdAddRoom')?.value || '',
      name,
      list_price: Number(String($('#hdAddList')?.value || '').replace(/[^0-9]/g, '') || 0),
      price: Number(String($('#hdAddPrice')?.value || '').replace(/[^0-9]/g, '') || 0),
      url: ($('#hdAddUrl')?.value || '').trim(),
      link: ($('#hdAddLink')?.value || '').trim()
    };
    const r = await call('/api/hotdeal/item', { method: 'POST', body, timeout: 20000 });
    view.copies = r.copies || null;
    for (const id of ['hdAddName', 'hdAddList', 'hdAddPrice', 'hdAddUrl', 'hdAddLink']) { const el = $('#' + id); if (el) el.value = ''; }
    toast('상품을 저장하고 문안을 만들었습니다');
    await refresh({ quiet: true });
    renderCopies();
    const box = $('#hdCopiesOut'); if (box) box.scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function sendChat() {
  const el = $('#acInput');
  const text = (el?.value || '').trim();
  if (!text) { toast('할 일을 한 줄로 적어 주세요'); return; }
  if (el) el.value = '';
  setBusy($('#acSend'), 'AI');
  try {
    const r = await call('/api/ai-chat/send', { method: 'POST', body: { text }, timeout: 45000 });
    await refresh({ quiet: true });
    if (r.needs_confirm) { toast('확인이 필요합니다 — 아래 [실행]을 눌러 주세요'); return; }
    if (r.job_id) {
      const job = await waitJob(r.job_id, () => {}, { interval: 2000, limit: 60 }).catch(() => null);
      if (job && job.status === 'error') toast('실행 오류: ' + (job.error || ''), 3200);
    }
    await refresh({ quiet: true });
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function runPlan(pid, btn) {
  setBusy(btn, '실행');
  try {
    const r = await call('/api/ai-chat/run', { method: 'POST', body: { plan_id: pid }, timeout: 20000 });
    if (r.job_id) {
      const job = await waitJob(r.job_id, () => {}, { interval: 2000, limit: 120 }).catch(() => null);
      if (job && job.status === 'error') toast('실행 오류: ' + (job.error || ''), 3200);
    }
    await refresh({ quiet: true });
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}

async function cancelPlan(pid) {
  try { await call('/api/ai-chat/cancel', { method: 'POST', body: { plan_id: pid }, timeout: 15000 }); await refresh({ quiet: true }); }
  catch (err) { toast(errText(err), 3200); }
}

function setBusy(btn, label) {
  if (btn && label) { btn.disabled = true; btn.dataset.oldLabel = btn.textContent; btn.textContent = '…'; }
  else if (btn === null) {
    document.querySelectorAll('#hotdealRoot button[disabled]').forEach((b) => {
      if (b.dataset.oldLabel) { b.textContent = b.dataset.oldLabel; delete b.dataset.oldLabel; }
      b.disabled = false;
    });
    document.querySelectorAll('#aichatRoot button[disabled]').forEach((b) => {
      if (b.dataset.oldLabel) { b.textContent = b.dataset.oldLabel; delete b.dataset.oldLabel; }
      b.disabled = false;
    });
  }
}


/* ---------- 🤝 스하리·반하리 자동 품앗이 ---------- */
async function runSeuhari(confirm, btn) {
  const handle = $('#hdSeuHandle')?.value || '';
  const box = $('#hdSeuOut');
  if (!handle) { toast('스레드 계정을 골라 주세요'); return; }
  if (confirm) {
    if (view.seuArmed !== handle) {
      view.seuArmed = handle;
      toast('상대 글에 실제로 좋아요·리포스트·반하리 답글을 답니다. 한 번 더 누르면 시작합니다.');
      if (btn) btn.textContent = '한 번 더 누르면 실제 실행';
      setTimeout(() => { view.seuArmed = ''; if (btn) btn.textContent = '🤝 자동으로 돌리기'; }, 6000);
      return;
    }
    view.seuArmed = '';
    if (btn) btn.textContent = '🤝 자동으로 돌리기';
  }
  setBusy(btn, '스하리');
  if (box) box.innerHTML = '<div class="tiny muted mt6">스레드에서 스하리 글을 찾는 중…</div>';
  try {
    const r = await call('/api/hotdeal/seuhari', { method: 'POST', body: { handle, confirm: !!confirm }, timeout: 15000 });
    const job = await waitJob(r.job_id, (j) => { if (box) box.innerHTML = `<div class="tiny muted mt6">진행 중… (${j.status === 'queued' ? '대기' : '진행'})</div>`; }, { interval: 2500, limit: 90 }).catch(() => null);
    const res = job?.result || {};
    const rows = res.done || res.targets || [];
    const head = res.preview ? `미리보기 — 찾은 글 ${res.found || 0} · 할 일 ${rows.length}곳 (오늘 이미 ${res.today_done || 0}곳)`
      : (res.error ? ('실패: ' + (res.message || res.error)) : (res.note || '끝났습니다.'));
    if (box) {
      box.innerHTML = `<div class="small mt6"><b>${esc(head)}</b></div>` + (rows.length ? rows.map((x) => `
        <div class="hd-item"><div class="tiny"><b>@${esc(x.author || '?')}</b> · ${esc(String(x.why || '글'))}</div>
        ${x.url ? `<div class="tiny muted">${esc(x.url)}</div>` : ''}
        <div class="tiny">${res.preview ? '예정' : ('좋아요 ' + esc(x.liked) + ' · 리포 ' + esc(x.reposted) + ' · 답글 ' + esc(x.replied))}</div></div>`).join('') : '');
    }
    toast(res.preview ? '미리보기를 만들었습니다' : (res.error ? ('실패 — ' + (res.message || res.error)) : '스하리·반하리 자동 품앗이 완료'), 3200);
  } catch (err) { toast(errText(err), 3200); }
  finally { setBusy(null); }
}
