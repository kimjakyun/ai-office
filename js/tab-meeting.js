/* AI 회의방 — 4명의 비서가 순차 발언 → 상호 피드백 → 총괄 팀장 요약 */
import { state, save, addLog } from './store.js';
import { $, $$, esc, toast, mdToHtml, relDate, dateKey, uid, errorNotice } from './ui.js';
import { askJson, askText, resolveMode } from './providers.js';
import { PERSONAS, demoSpeech, demoSummary } from './demo.js';

const SPEAKERS = PERSONAS.filter((p) => p.id !== 'leader');
let busy = false;

export function initMeeting() {
  renderPersonas();
  renderTeam();
  renderHistory();
  if (!state.meetings) state.meetings = [];

  $('#meetingClear')?.addEventListener('click', () => {
    if (busy) return;
    $('#chat').innerHTML = '';
    introMessage();
  });

  $('#teamAdd')?.addEventListener('click', () => {
    if (!Array.isArray(state.team)) state.team = [];
    const t = { id: `tm-${Date.now().toString(36)}`, name: '새 비서', role: '', status: 'wait' };
    state.team.push(t);
    save();
    renderTeam();
    const form = document.querySelector(`[data-team-form="${t.id}"]`);
    form?.classList.remove('hidden');
    form?.querySelector('[data-tf="name"]')?.focus();
    toast('새 비서를 추가했습니다 — 이름을 적어 주세요');
  });

  $$('[data-directive]').forEach((b) => b.addEventListener('click', () => {
    const inp = $('#directiveInput');
    inp.value = b.dataset.directive;
    inp.focus();
  }));

  $('#directiveSend')?.addEventListener('click', send);
  $('#directiveInput')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) send();
  });

  // 라운드2 토글
  const t = $('#round2Toggle');
  if (t) {
    t.setAttribute('aria-pressed', String(state.settings.round2 !== false));
    t.addEventListener('click', () => {
      state.settings.round2 = !(state.settings.round2 !== false);
      t.setAttribute('aria-pressed', String(state.settings.round2));
      save();
    });
  }
  introMessage();
}

function renderPersonas() {
  const el = $('#meetingPersonas');
  if (!el) return;
  el.innerHTML = PERSONAS.map((p) => `<span class="chip" style="cursor:default">
      <span>${p.emoji}</span><b style="font-size:12px">${p.name}</b>
      <span class="tiny muted">${p.role}</span>
    </span>`).join('');
}

/* ================= AI 비서 팀원 보드 ================= */
const TEAM_STATUS = [
  { id: 'wait', label: '대기' },
  { id: 'doing', label: '진행' },
  { id: 'done', label: '완료' }
];

function renderTeam() {
  const box = $('#teamBoard');
  if (!box) return;
  if (!Array.isArray(state.team)) state.team = [];
  const owner = state.team.find((t) => t.badge === '👑');
  const lead = state.team.find((t) => t.badge === '🧠');
  const staff = state.team.filter((t) => t.badge !== '👑' && t.badge !== '🧠');
  box.innerHTML = `<div class="team-org">
      <span class="org-node">👑 ${esc(owner?.name || '사장님')}<small>결제·최종 결정</small></span>
      <span class="org-arrow">→</span>
      <span class="org-node">🧠 ${esc(lead?.name || '메인 피클')}<small>총괄·검수·업로드</small></span>
      <span class="org-arrow">→</span>
      <span class="org-node">👥 실무 ${staff.length}명<small>각자 담당 업무</small></span>
    </div>
    <div class="team-grid">${state.team.map(teamCard).join('')}</div>`;
  wireTeam(box);
}

function teamCard(t) {
  const st = TEAM_STATUS.find((s) => s.id === t.status) || TEAM_STATUS[0];
  return `<div class="team-card" data-team="${esc(t.id)}">
    <div class="team-head">
      <span class="team-ava">${esc(t.badge || '🤖')}</span>
      <div class="team-id"><b>${esc(t.name || '이름 없음')}</b><small>${esc(t.role || '맡은 일을 적어두세요')}</small></div>
      <button class="mini-ic" type="button" data-team-edit="${esc(t.id)}" title="이름·업무 수정">✏️</button>
      <button class="mini-ic" type="button" data-team-del="${esc(t.id)}" title="삭제">🗑</button>
    </div>
    <div class="seg team-status" data-team-seg="${esc(t.id)}">
      ${TEAM_STATUS.map((s) => `<button type="button" data-team-status="${s.id}" aria-pressed="${s.id === st.id}">${s.label}</button>`).join('')}
    </div>
    <div class="ai-edit hidden" data-team-form="${esc(t.id)}">
      <div class="field"><label>이름</label><input type="text" data-tf="name" value="${esc(t.name || '')}" placeholder="예: 유나, 완, 아버지"></div>
      <div class="field"><label>맡은 일</label><input type="text" data-tf="role" value="${esc(t.role || '')}" placeholder="예: 유튜브 업로드·블로그 글"></div>
      <div class="row"><button class="btn btn-sm btn-primary" type="button" data-team-save="${esc(t.id)}">저장</button><button class="btn btn-sm btn-ghost" type="button" data-team-cancel="${esc(t.id)}">취소</button></div>
    </div>
    <button class="btn btn-sm btn-primary btn-block mt10" type="button" data-team-task="${esc(t.id)}">📋 새 일 시키기</button>
    <div class="team-form hidden" data-team-work="${esc(t.id)}">
      <div class="field"><label>${esc(t.name || '')}에게 시킬 일</label>
        <textarea data-tf="work" placeholder="예: 이번 주 플레이스 새소식 2개 써서 올려줘"></textarea>
      </div>
      <div class="row tight">
        <button class="btn btn-sm" type="button" data-team-assign="${esc(t.id)}">✅ 오늘 할 일에 추가</button>
        <button class="btn btn-sm" type="button" data-team-copy="${esc(t.id)}">📋 지시 문안 복사</button>
        <button class="btn btn-sm btn-primary" type="button" data-team-send="${esc(t.id)}">🗣️ 회의방 지시로</button>
      </div>
      <div class="team-out" data-team-out="${esc(t.id)}"></div>
    </div>
  </div>`;
}

function wireTeam(box) {
  const byId = (id) => state.team.find((t) => t.id === id);

  $$('[data-team-task]', box).forEach((b) => b.addEventListener('click', () => {
    const form = box.querySelector(`[data-team-work="${b.dataset.teamTask}"]`);
    form?.classList.toggle('hidden');
    if (form && !form.classList.contains('hidden')) form.querySelector('[data-tf="work"]')?.focus();
  }));
  $$('[data-team-edit]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-team-form="${b.dataset.teamEdit}"]`)?.classList.toggle('hidden');
  }));
  $$('[data-team-cancel]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-team-form="${b.dataset.teamCancel}"]`)?.classList.add('hidden');
  }));
  $$('[data-team-save]', box).forEach((b) => b.addEventListener('click', () => {
    const t = byId(b.dataset.teamSave);
    const form = box.querySelector(`[data-team-form="${b.dataset.teamSave}"]`);
    if (!t || !form) return;
    const name = form.querySelector('[data-tf="name"]')?.value.trim();
    if (!name) { toast('이름을 적어 주세요'); return; }
    t.name = name.slice(0, 20);
    t.role = (form.querySelector('[data-tf="role"]')?.value || '').trim().slice(0, 80);
    save();
    renderTeam();
    toast('저장했습니다');
  }));
  $$('[data-team-del]', box).forEach((b) => b.addEventListener('click', () => {
    const t = byId(b.dataset.teamDel);
    if (!t) return;
    if (!confirm(`"${t.name}"을(를) 팀에서 뺈까요?`)) return;
    state.team = state.team.filter((x) => x.id !== t.id);
    save();
    renderTeam();
  }));
  $$('[data-team-status]', box).forEach((b) => b.addEventListener('click', () => {
    const wrap = b.closest('[data-team-seg]');
    if (!wrap) return;
    const t = byId(wrap.dataset.teamSeg);
    if (!t) return;
    t.status = b.dataset.teamStatus;
    save();
    $$('button', wrap).forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    toast(`${t.name} · ${TEAM_STATUS.find((s) => s.id === t.status)?.label}`);
  }));

  const workOf = (id) => box.querySelector(`[data-team-work="${id}"] [data-tf="work"]`)?.value.trim() || '';

  $$('[data-team-assign]', box).forEach((b) => b.addEventListener('click', () => {
    const t = byId(b.dataset.teamAssign);
    const text = workOf(b.dataset.teamAssign);
    if (!t) return;
    if (!text) { toast('시킬 일을 먼저 적어 주세요'); return; }
    assignTask(t, text);
  }));

  $$('[data-team-copy]', box).forEach((b) => b.addEventListener('click', () => {
    const t = byId(b.dataset.teamCopy);
    const text = workOf(b.dataset.teamCopy);
    if (!t) return;
    if (!text) { toast('시킬 일을 먼저 적어 주세요'); return; }
    const doc = teamBrief(t, text);
    const out = box.querySelector(`[data-team-out="${b.dataset.teamCopy}"]`);
    if (out) {
      out.innerHTML = `<div class="blk"><div class="bh"><b>📋 붙여넣기용 지시 문안</b><div class="right"><button class="btn btn-sm" type="button" data-copy-text="${esc(doc)}" data-copy-label="지시 문안 복사했습니다 ✅">복사</button></div></div><div class="bb"><div class="md small"><p>${esc(doc).replace(/\n/g, '<br>')}</p></div></div></div>`;
    }
    navigator.clipboard?.writeText(doc).catch(() => {});
    toast('지시 문안을 만들었습니다 (복사 버튼으로 복사)');
  }));

  $$('[data-team-send]', box).forEach((b) => b.addEventListener('click', () => {
    const t = byId(b.dataset.teamSend);
    const text = workOf(b.dataset.teamSend);
    if (!t) return;
    if (!text) { toast('시킬 일을 먼저 적어 주세요'); return; }
    const inp = $('#directiveInput');
    if (inp) {
      inp.value = `[${t.name} · ${t.role || '업무'}] ${text}`;
      inp.focus();
      document.querySelector('#view-meeting .card:nth-of-type(2)')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    toast('아래 지시창에 넣었습니다 — 전송을 누르면 회의가 시작됩니다');
  }));
}

function assignTask(t, text) {
  const k = dateKey();
  if (!state.tasks) state.tasks = {};
  if (!state.tasks[k]) state.tasks[k] = [];
  const label = `${t.name}: ${text}`;
  if (state.tasks[k].some((x) => x.text === label)) { toast('이미 오늘 할 일에 있어요'); return; }
  state.tasks[k].push({ id: uid(), text: label, done: false, from: 'team' });
  t.status = 'doing';
  save();
  document.dispatchEvent(new CustomEvent('tasks:changed'));
  renderTeam();
  toast(`✅ 오늘 할 일에 추가했습니다 — ${t.name}`);
}

function teamBrief(t, text) {
  return `안녕, ${t.name}. 오늘 네가 맡을 일이야.\n\n[너의 업무] ${t.role || '지시한 업무'}\n[이번 지시] ${text}\n[사업 맥락] 반짝반짝홈케어 — 대전·세종 에어컨·냉난방기 분해세척 출장 (대표 010-3430-6000)\n[진행 방식] 1) 먼저 이해한 내용을 한 줄로 확인 2) 초안 작성 3) 완성본과 올릴 링크까지\n[마무리] 끝나면 결과 요약과 내가 확인할 링크를 같이 보내줘.`;
}

function introMessage() {
  const chat = $('#chat');
  if (!chat) return;
  chat.insertAdjacentHTML('beforeend', `<div class="msg brief">
    <div class="ava">📋</div>
    <div class="body"><div class="who"><b>AI 비서실</b><span>안내</span></div>
    <div class="bubble md"><p>지시를 <b>한 줄</b>로 내려주세요. 트렌드·쇼츠·수익화 비서가 의견을 내고, 총괄 팀장이 <b>실행 요약 카드</b>로 정리합니다.</p>
    <p class="tiny muted">키가 없으면 데모로 같은 흐름을 체험할 수 있습니다. (${resolveMode() === 'live' ? '지금은 실전 AI 모드' : '지금은 데모 모드'})</p></div></div>
  </div>`);
}

function persona(id) { return PERSONAS.find((p) => p.id === id); }

function addMsg({ personaId, name, emoji, role, html, cls = '' }) {
  const chat = $('#chat');
  const stamp = new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });
  const node = document.createElement('div');
  node.className = `msg ${personaId === 'leader' ? 'leader' : ''} ${cls}`;
  node.dataset.pid = personaId || '';
  node.innerHTML = `<div class="ava">${emoji}</div>
    <div class="body">
      <div class="who"><b>${esc(name)}</b><span>${esc(role || '')} · ${stamp}</span></div>
      <div class="bubble md">${html}</div>
    </div>`;
  chat.appendChild(node);
  node.scrollIntoView({ behavior: 'smooth', block: 'center' });
  return node;
}

function addTyping(p) {
  const chat = $('#chat');
  const node = document.createElement('div');
  node.className = `msg typing ${p.id === 'leader' ? 'leader' : ''}`;
  node.innerHTML = `<div class="ava">${p.emoji}</div>
    <div class="body">
      <div class="who"><b>${esc(p.name)}</b><span>입력 중…</span></div>
      <div class="bubble"><i></i><i></i><i></i></div>
    </div>`;
  chat.appendChild(node);
  node.scrollIntoView({ behavior: 'smooth', block: 'center' });
  return node;
}

function userMsg(text) {
  const chat = $('#chat');
  const node = document.createElement('div');
  node.className = 'msg';
  node.style.justifyContent = 'flex-end';
  node.innerHTML = `<div class="body" style="flex:none;max-width:86%">
      <div class="who" style="justify-content:flex-end"><span>${new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })}</span><b>사장님</b></div>
      <div class="bubble" style="background:var(--accent);border-color:transparent;color:#fff;border-radius:14px 4px 14px 14px">${esc(text)}</div>
    </div>`;
  chat.appendChild(node);
  node.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

async function send() {
  if (busy) return;
  const inp = $('#directiveInput');
  const text = (inp?.value || '').trim();
  if (!text) { toast('지시를 한 줄 적어 주세요'); inp?.focus(); return; }
  busy = true;
  const bar = $('#directiveBar');
  bar?.classList.add('busy');
  $('#directiveSend').disabled = true;
  inp.value = '';

  userMsg(text);
  const speeches = [];

  try {
    // 팀장 오프닝
    const leader = persona('leader');
    addMsg({
      personaId: 'leader', name: leader.name, emoji: leader.emoji, role: '진행',
      html: `<p>"${esc(text)}" 확인했습니다. 각 비서 의견부터 듣겠습니다.</p>`
    });

    for (const p of SPEAKERS) {
      const typing = addTyping(p);
      const prevText = speeches.map((s) => `- ${s.name}: ${s.text}`).join('\n') || '(없음)';
      const prompt = `[회의 안건] ${text}
[앞선 발언]\n${prevText}
[당신의 역할] ${p.name} — ${p.role}
[요청] 위 안건에 대해 당신의 전문 영역만 4~6줄로 발언하세요. 앞선 비서가 있으면 이름을 부르며 동의하거나 한 군데 반박하세요. 마지막 줄에 바로 실행할 행동 1개를 제안하세요. 인사말·자기소개는 생략.`;
      let out;
      try {
        out = await askText({ system: speakerSystem(p), prompt, maxTokens: 900, demo: () => demoSpeech({ persona: p, directive: text, round: 1 }) });
      } catch (e) {
        typing.remove();
        addMsg({ personaId: p.id, name: p.name, emoji: p.emoji, role: p.role, html: errorNotice(e.message) });
        throw e;
      }
      typing.remove();
      addMsg({ personaId: p.id, name: p.name, emoji: p.emoji, role: p.role, html: mdToHtml(out.text) });
      speeches.push({ id: p.id, name: p.name, text: out.text });
    }

    // 2라운드 상호 피드백
    if (state.settings.round2 !== false) {
      for (const p of SPEAKERS) {
        const typing = addTyping(p);
        const prevText = speeches.map((s) => `- ${s.name}: ${s.text}`).join('\n');
        const prompt = `[회의 안건] ${text}
[지금까지 발언]\n${prevText}
[당신의 역할] ${p.name} — ${p.role}
[요청] 2라운드 피드백입니다. 다른 비서의 의견 중 하나를 구체적으로 지적하고, 실행 순서·일정을 조정하세요. 3~4줄.`;
        let out;
        try {
          out = await askText({ system: speakerSystem(p), prompt, maxTokens: 700, demo: () => demoSpeech({ persona: p, directive: text, round: 2 }) });
        } catch (e) {
          typing.remove();
          throw e;
        }
        typing.remove();
        addMsg({ personaId: p.id, name: p.name, emoji: p.emoji, role: p.role + ' · 2R', html: mdToHtml(out.text) });
        speeches.push({ id: p.id, name: p.name, text: out.text, round: 2 });
      }
    }

    // 총괄 팀장 요약
    const typing = addTyping(persona('leader'));
    const allText = speeches.map((s) => `- ${s.name}: ${s.text}`).join('\n');
    const prompt = `[회의 안건] ${text}
[비서 발언 전체]\n${allText}
[요청] 총괄 팀장으로서 최종 실행 요약 카드를 만드세요. 실행 항목은 2~4개, 담당·기한·확인 지표를 구체적으로.
[스키마] {"headline":"한 줄 결론","diagnosis":"현재 병목 1~2문장","actions":[{"task":"실행 항목","owner":"담당","when":"기한","kpi":"확인 지표"}],"risks":["위험 1~3개"],"nextStep":"사장님이 지금 결정할 것 1개"}`;
    let summary;
    try {
      const { data } = await askJson({ system: '당신은 회의를 정리하는 총괄 팀장입니다. 한국어 보고체로 간결하게.', prompt, maxTokens: 1400, demo: () => demoSummary({ directive: text }) });
      summary = data;
    } catch (e) {
      typing.remove();
      throw e;
    }
    typing.remove();

    const node = addMsg({
      personaId: 'leader', name: '총괄 팀장 · 실행 요약', emoji: '🧭', role: '최종 보고',
      html: summaryCardHtml(summary)
    });
    node.querySelector('[data-to-checklist]')?.addEventListener('click', () => pushToChecklist(summary));

    // 저장
    state.meetings.unshift({ id: uid(), ts: Date.now(), directive: text, summary, speeches });
    if (state.meetings.length > 20) state.meetings.length = 20;
    save();
    renderHistory();
  } catch (e) {
    console.warn(e);
    addMsg({ personaId: 'leader', name: 'AI 비서실', emoji: '⚠️', role: '오류', html: errorNotice(e.message + (e.name === 'NoKeyError' ? '' : ''), '<span class="tiny">설정실에서 키를 확인하거나 데모 모드로 바꿔 보세요.</span>') });
  } finally {
    busy = false;
    bar?.classList.remove('busy');
    $('#directiveSend').disabled = false;
    $('#directiveInput')?.focus();
  }
}

function speakerSystem(p) {
  return `당신은 한국의 1인 사업자를 돕는 AI 비서 "${p.name}"입니다. 역할: ${p.role}. 짧고 실무적인 한국어 존댓말로 보고합니다. 자기소개나 인사는 하지 않습니다.`;
}

function summaryCardHtml(s) {
  const actions = Array.isArray(s.actions) ? s.actions : [];
  return `<div class="summary-card">
    <h4>🧭 실행 요약 카드</h4>
    <div style="font-weight:800;font-size:14px;margin:4px 0 3px">${esc(s.headline || '')}</div>
    ${s.diagnosis ? `<div class="goal">${esc(s.diagnosis)}</div>` : ''}
    <div class="summary-list">
      ${actions.map((a, i) => `<div class="summary-item">
        <div class="n">${i + 1}</div>
        <div class="t"><b>${esc(a.task || '')}</b>
          <small>${esc(a.owner || '')}${a.when ? ` · ${esc(a.when)}` : ''}${a.kpi ? ` · ${esc(a.kpi)}` : ''}</small>
        </div>
      </div>`).join('')}
    </div>
    ${Array.isArray(s.risks) && s.risks.length ? `<div class="mt10 tiny muted"><b style="color:var(--text-2)">주의</b> ${s.risks.map((r) => esc(r)).join(' · ')}</div>` : ''}
    ${s.nextStep ? `<div class="notice mt10" style="margin-bottom:0"><span>👉</span><span>${esc(s.nextStep)}</span></div>` : ''}
    <div class="row mt10">
      <button class="btn btn-sm btn-primary" data-to-checklist type="button">✅ 오늘 체크리스트에 추가</button>
      <button class="btn btn-sm" data-copy-text="${esc(summaryToText(s))}" data-copy-label="요약 복사" type="button">요약 복사</button>
    </div>
  </div>`;
}

function summaryToText(s) {
  const actions = (s.actions || []).map((a, i) => `${i + 1}. ${a.task} (${a.owner}${a.when ? ` / ${a.when}` : ''}${a.kpi ? ` / ${a.kpi}` : ''})`).join('\n');
  return `${s.headline || ''}\n${s.diagnosis || ''}\n\n${actions}\n\n다음: ${s.nextStep || ''}`;
}

function pushToChecklist(s) {
  const k = dateKey();
  if (!state.tasks[k]) state.tasks[k] = [];
  const actions = Array.isArray(s.actions) ? s.actions : [];
  if (!actions.length) { toast('추가할 실행 항목이 없습니다'); return; }
  actions.forEach((a) => {
    const text = `${a.task}${a.owner ? ` (${a.owner})` : ''}`;
    if (!state.tasks[k].some((t) => t.text === text)) {
      state.tasks[k].push({ id: uid(), text, done: false, from: 'meeting' });
    }
  });
  save();
  document.dispatchEvent(new CustomEvent('tasks:changed'));
  toast(`${actions.length}개를 오늘 체크리스트에 추가했습니다`);
}

function renderHistory() {
  const el = $('#meetingHistory');
  if (!el) return;
  const list = (state.meetings || []).slice(0, 6);
  if (!list.length) {
    el.innerHTML = '<div class="empty"><span class="big">🗂️</span>아직 저장된 회의가 없습니다.</div>';
    return;
  }
  el.innerHTML = list.map((m) => `
    <details class="acc" style="margin-bottom:8px">
      <summary><span class="ic">🧭</span>
        <span style="min-width:0"><b style="display:block;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:60vw">${esc(m.summary?.headline || m.directive)}</b>
        <span class="tiny muted">${relDate(m.ts)} · ${esc(m.directive).slice(0, 40)}</span></span>
      </summary>
      <div class="acc-body md">
        ${m.summary?.diagnosis ? `<p class="muted">${esc(m.summary.diagnosis)}</p>` : ''}
        <ul>${(m.summary?.actions || []).map((a) => `<li><b>${esc(a.task)}</b> — ${esc(a.owner || '')} ${esc(a.when || '')}</li>`).join('')}</ul>
        <div class="row">
          <button class="btn btn-sm" data-hist-check="${m.id}" type="button">✅ 체크리스트로</button>
          <button class="btn btn-sm btn-ghost" data-copy-text="${esc(summaryToText(m.summary || {}))}" data-copy-label="요약 복사" type="button">복사</button>
        </div>
      </div>
    </details>`).join('');

  $$('[data-hist-check]', el).forEach((b) => b.addEventListener('click', () => {
    const m = state.meetings.find((x) => x.id === b.dataset.histCheck);
    if (m) pushToChecklist(m.summary || {});
  }));
}
