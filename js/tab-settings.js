/* 설정실 — API 키(BYOK) · 실행 모드 · 제작 툴 · 데이터 관리 */
import { state, save, getKey, setKey, exportJson, importJson, wipe } from './store.js';
import { $, $$, esc, toast, download, dateKey } from './ui.js';
import { testProvider, modeLabel, resolveMode, PROVIDER_LABEL } from './providers.js';

export const APP_VERSION = '1.4.0';

const PROVIDERS = [
  { id: 'gemini', label: 'Google Gemini' },
  { id: 'openai', label: 'OpenAI (GPT)' },
  { id: 'anthropic', label: 'Anthropic (Claude)' },
  { id: 'custom', label: '커스텀 AI' }
];

const TOOL_EMOJI = { '영상': '🎬', '음악': '🎵', '음성': '🎙️', '편집': '✂️', '디자인': '🖼️', '텍스트': '💬', '검색': '🔎' };

let testing = false;

export function initSettings() {
  fillInputs();
  bindKeys();
  bindMode();
  bindOauth();
  renderTools();
  bindCustom();
  bindData();
  refreshKeysSummary();
  const ver = $('#appVersion');
  if (ver) ver.textContent = APP_VERSION;
}

/* 연결 상태 요약 (AI 연결실 첫 카드) */
export function refreshKeysSummary() {
  const box = $('#keysSummary');
  if (!box) return;
  const keys = state.settings?.keys || {};
  const keyN = ['gemini', 'openai', 'anthropic'].filter((k) => String(keys[k] || '').trim()).length;
  const yt = !!String(keys.youtube || '').trim();
  const oauth = !!String(state.settings?.oauth?.googleClientId || '').trim();
  const tools = Array.isArray(state.aiTools) ? state.aiTools : [];
  const costN = tools.filter((t) => String(t.cost || '').trim()).length;
  const live = resolveMode() === 'live';
  box.innerHTML = `
    <div class="stat"><div class="k">AI 키</div><div class="v">${keyN} / 3</div><div class="s">${keyN ? '실전 AI 사용 가능' : '데모로 체험 중'}</div></div>
    <div class="stat"><div class="k">YouTube</div><div class="v">${yt ? '조회' : '없음'}</div><div class="s">${oauth ? '업로드 OAuth 연결' : '업로드 OAuth 미설정'}</div></div>
    <div class="stat"><div class="k">AI·제작 툴</div><div class="v">${tools.length}</div><div class="s">${costN ? `${costN}개 유료·비용 메모` : '비용 메모 없음'}</div></div>
    <div class="stat"><div class="k">실행 모드</div><div class="v">${live ? '실전' : '데모'}</div><div class="s">${live ? modeLabel().text : '키를 넣으면 자동 전환'}</div></div>`;
}

function bindOauth() {
  const cid = document.getElementById('oauthClientId');
  if (cid) {
    cid.addEventListener('change', () => {
      if (!state.settings.oauth) state.settings.oauth = { googleClientId: '' };
      state.settings.oauth.googleClientId = cid.value.trim();
      save();
      refreshKeysSummary();
      toast(state.settings.oauth.googleClientId ? 'OAuth 클라이언트 ID를 저장했습니다' : 'OAuth 클라이언트 ID를 비웠습니다');
    });
  }
  const up = document.getElementById('uploadPrivacy');
  if (up) {
    up.addEventListener('change', () => {
      state.settings.uploadPrivacy = up.value;
      save();
      toast(`업로드 공개 범위: ${up.selectedOptions?.[0]?.textContent || up.value}`);
    });
  }
  $('#keysGoStatus')?.addEventListener('click', () => { location.hash = '#status'; });
}

/* ---------------- 키·모델 ---------------- */
function fillInputs() {
  PROVIDERS.forEach((p) => {
    const keyEl = document.getElementById(`key-${p.id}`);
    if (keyEl) keyEl.value = getKey(p.id);
    const modelEl = document.querySelector(`[data-model="${p.id}"]`);
    if (modelEl) modelEl.value = state.settings.models[p.id] || '';
  });
  const yt = document.getElementById('key-youtube');
  if (yt) yt.value = getKey('youtube');
  const cb = document.getElementById('customBase');
  if (cb) cb.value = state.settings.custom?.baseUrl || '';
  const ck = document.getElementById('customKey');
  if (ck) ck.value = state.settings.custom?.key || '';
  const cm = document.getElementById('customModel');
  if (cm) cm.value = state.settings.custom?.model || '';
  const pref = $('#preferredProvider');
  if (pref) pref.value = state.settings.provider || 'auto';
  const oc = document.getElementById('oauthClientId');
  if (oc) oc.value = state.settings.oauth?.googleClientId || '';
  const up = document.getElementById('uploadPrivacy');
  if (up) up.value = state.settings.uploadPrivacy || 'private';
  $$('#modeSeg button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === state.settings.mode)));
  updateModeNotice();
}

function bindKeys() {
  $$('[data-key]').forEach((el) => {
    el.addEventListener('input', () => {
      setKey(el.dataset.key, el.value);
      markKey(el.dataset.key, 'wait', '미확인');
      updateModeNotice();
    });
    el.addEventListener('change', () => { setKey(el.dataset.key, el.value); save(); });
  });

  $$('[data-model]').forEach((el) => {
    el.addEventListener('change', () => {
      state.settings.models[el.dataset.model] = el.value.trim();
      save();
      toast('모델명을 저장했습니다');
    });
  });

  $$('[data-reveal]').forEach((btn) => btn.addEventListener('click', () => {
    const input = document.getElementById(btn.dataset.reveal);
    if (!input) return;
    const showing = input.type === 'text';
    input.type = showing ? 'password' : 'text';
    btn.textContent = showing ? '보기' : '숨기기';
  }));

  $$('[data-test]').forEach((btn) => btn.addEventListener('click', () => runTest(btn.dataset.test, btn)));
}

async function runTest(name, btn) {
  if (testing) return;
  const label = name === 'youtube' ? 'YouTube Data API' : PROVIDER_LABEL[name] || name;
  if (!getKey(name)) { toast(`${label} 키를 먼저 입력해 주세요`); return; }
  testing = true;
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = '확인 중…';
  markKey(name, 'wait', '확인 중');
  try {
    const r = await testProvider(name);
    if (r.ok) {
      markKey(name, 'ok', '연결됨');
      if (r.model) {
        const modelEl = document.querySelector(`[data-model="${name}"]`);
        if (modelEl) modelEl.value = r.model;
      }
      save();
      toast(`${label} 연결 성공`);
    } else {
      markKey(name, 'err', '실패');
      toast(`${label}: ${r.message}`);
    }
    const hint = document.getElementById(`hint-${name}`);
    if (hint) hint.textContent = r.message;
  } catch (e) {
    markKey(name, 'err', '실패');
    toast(e.message || '연결에 실패했습니다');
  } finally {
    testing = false;
    btn.disabled = false;
    btn.textContent = prev;
    updateModeNotice();
    document.dispatchEvent(new CustomEvent('mode:changed'));
  }
}

function markKey(name, s, text) {
  const el = document.getElementById(`st-${name}`);
  if (!el) return;
  el.dataset.s = s;
  el.innerHTML = `<i></i><span>${esc(text)}</span>`;
}

/* ---------------- 실행 모드 ---------------- */
function bindMode() {
  $$('#modeSeg button').forEach((b) => b.addEventListener('click', () => {
    state.settings.mode = b.dataset.mode;
    $$('#modeSeg button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    save();
    updateModeNotice();
    document.dispatchEvent(new CustomEvent('mode:changed'));
    toast(b.dataset.mode === 'demo' ? '데모 모드로 바꿨습니다' : b.dataset.mode === 'live' ? '실전 API 모드로 바꿨습니다' : '자동 모드로 바꿨습니다');
  }));

  $('#preferredProvider')?.addEventListener('change', (e) => {
    state.settings.provider = e.target.value;
    save();
    updateModeNotice();
    document.dispatchEvent(new CustomEvent('mode:changed'));
  });
}

function updateModeNotice() {
  const el = $('#modeNotice');
  if (!el) return;
  const m = resolveMode();
  const mode = state.settings.mode;
  el.className = 'notice mt10' + (m === 'live' ? ' good' : m === 'nokey' ? ' bad' : '');
  if (m === 'live') {
    el.innerHTML = `<span>🟢</span><span><b>실전 AI 모드</b> — ${esc(modeLabel().text.split(' · ')[1] || '')} 키로 실제 요청이 나갑니다. 사용료는 내 키 계정으로 결제되고, 이 앱은 중계 서버 없이 브라우저에서 각 사 API로 직접 호출합니다.</span>`;
  } else if (m === 'nokey') {
    el.innerHTML = '<span>🔑</span><span><b>실전 모드를 골랐지만 쓸 수 있는 키가 없습니다.</b> Gemini 무료 키 하나만 넣어도 바로 실전으로 전환됩니다. 그전까지는 요청 시 데모로 대체됩니다.</span>';
  } else if (mode === 'demo') {
    el.innerHTML = '<span>🧪</span><span><b>데모 모드</b> — 키 없이 모든 기능을 예시 결과로 체험합니다. 실제 AI 요청은 보내지 않습니다.</span>';
  } else {
    el.innerHTML = '<span>⚙️</span><span><b>자동 모드</b> — 저장된 키가 있으면 실전 AI, 없으면 데모로 동작합니다.</span>';
  }
}

/* ---------------- 제작 툴 (직접 추가·수정·삭제) ---------------- */
function renderTools() {
  const box = $('#toolLauncher');
  if (!box) return;
  if (!Array.isArray(state.aiTools)) state.aiTools = [];
  box.innerHTML = state.aiTools.map((t) => `
    <div class="ai-tool" data-ai-tool="${esc(t.id)}">
      <div class="ai-row">
        <span class="ai-em">${TOOL_EMOJI[t.kind] || '🔌'}</span>
        <div class="ai-main">
          <div><b>${esc(t.name || '이름 없음')}</b> <span class="tiny muted">${esc(t.kind || '')}</span> ${t.plan ? `<span class="tag" style="font-size:10px">${esc(t.plan)}</span>` : ''}</div>
          <div class="tiny muted">${esc(t.account || '계정·로그인 메모 없음')}</div>
          <div class="tiny muted ai-usage">
            ${t.freeNote ? `<span>무료: ${esc(t.freeNote)}</span>` : ''}
            ${t.paidNote ? `<span>유료·잔여: ${esc(t.paidNote)}</span>` : ''}
            ${t.cost ? `<span class="ai-cost">월 ${esc(t.cost)}</span>` : ''}
          </div>
        </div>
        <button class="mini-ic" type="button" data-ai-edit="${esc(t.id)}" title="수정">✏️</button>
        <button class="mini-ic" type="button" data-ai-del="${esc(t.id)}" title="삭제">🗑</button>
      </div>
      <div class="row tight mt6">
        ${t.url ? `<a class="btn btn-sm" href="${esc(t.url)}" target="_blank" rel="noopener">🔐 로그인/열기 ↗</a>` : ''}
        ${t.billingUrl ? `<a class="btn btn-sm" href="${esc(t.billingUrl)}" target="_blank" rel="noopener">💳 요금제/결제 ↗</a>` : ''}
      </div>
      <div class="ai-edit hidden" data-ai-form="${esc(t.id)}">
        <div class="grid2" style="gap:8px">
          <div class="field"><label>이름</label><input type="text" data-f="name" value="${esc(t.name || '')}" placeholder="예: 그록, 퍼플렉시티"></div>
          <div class="field"><label>종류</label><input type="text" data-f="kind" value="${esc(t.kind || '')}" placeholder="텍스트 / 영상 / 음악 / 음성 / 검색"></div>
        </div>
        <div class="grid2" style="gap:8px">
          <div class="field"><label>요금 구분</label>
            <select data-f="plan">
              ${['무료', '무료+유료', '유료'].map((v) => `<option value="${v}"${(t.plan || '무료') === v ? ' selected' : ''}>${v}</option>`).join('')}
            </select>
          </div>
          <div class="field"><label>월 비용</label><input type="text" data-f="cost" value="${esc(t.cost || '')}" placeholder="예: £8.80 / ₩9,900"></div>
        </div>
        <div class="field"><label>무료 사용량 메모</label><input type="text" data-f="freeNote" value="${esc(t.freeNote || '')}" placeholder="예: 하루 10크레딧 무료"></div>
        <div class="field"><label>유료 사용량·잔여 크레딧 메모</label><input type="text" data-f="paidNote" value="${esc(t.paidNote || '')}" placeholder="예: Pro 500크레딧 중 380 남음"></div>
        <div class="field"><label>API 키·로그인 계정 메모</label><input type="text" data-f="account" value="${esc(t.account || '')}" placeholder="예: free4253 / 구글 로그인"></div>
        <div class="field"><label>🔐 로그인·실행 URL</label><input type="text" data-f="url" value="${esc(t.url || '')}" placeholder="https://"></div>
        <div class="field"><label>💳 요금제·결제 URL</label><input type="text" data-f="billingUrl" value="${esc(t.billingUrl || '')}" placeholder="https://…/pricing"></div>
        <div class="row"><button class="btn btn-sm btn-primary" type="button" data-ai-save="${esc(t.id)}">저장</button><button class="btn btn-sm btn-ghost" type="button" data-ai-cancel="${esc(t.id)}">취소</button></div>
      </div>
    </div>`).join('') || '<div class="empty"><span class="big">🔌</span>등록된 AI·툴이 없습니다.<br>＋ 새 AI/툴 추가로 만드세요.</div>';

  $$('[data-ai-edit]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-ai-form="${b.dataset.aiEdit}"]`)?.classList.toggle('hidden');
  }));
  $$('[data-ai-cancel]', box).forEach((b) => b.addEventListener('click', () => {
    box.querySelector(`[data-ai-form="${b.dataset.aiCancel}"]`)?.classList.add('hidden');
  }));
  $$('[data-ai-save]', box).forEach((b) => b.addEventListener('click', () => {
    const form = box.querySelector(`[data-ai-form="${b.dataset.aiSave}"]`);
    if (!form) return;
    const t = state.aiTools.find((x) => x.id === b.dataset.aiSave);
    if (!t) return;
    form.querySelectorAll('[data-f]').forEach((inp) => { t[inp.dataset.f] = inp.value.trim().slice(0, 200); });
    save();
    toast('저장했습니다');
    renderTools();
  }));
  $$('[data-ai-del]', box).forEach((b) => b.addEventListener('click', () => {
    const t = state.aiTools.find((x) => x.id === b.dataset.aiDel);
    if (!t) return;
    if (!confirm(`"${t.name}"을(를) 목록에서 삭제할까요?`)) return;
    state.aiTools = state.aiTools.filter((x) => x.id !== t.id);
    save();
    renderTools();
    toast('삭제했습니다');
  }));
}

function bindCustom() {
  $('#aiToolAdd')?.addEventListener('click', () => {
    if (!Array.isArray(state.aiTools)) state.aiTools = [];
    const t = { id: `tool-${Date.now().toString(36)}`, name: '새 AI/툴', kind: '텍스트', account: '', url: '', billingUrl: '', plan: '무료', freeNote: '', paidNote: '', cost: '' };
    state.aiTools.push(t);
    save();
    renderTools();
    const form = document.querySelector(`[data-ai-form="${t.id}"]`);
    form?.classList.remove('hidden');
    form?.querySelector('[data-f="name"]')?.focus();
  });

  const base = $('#customBase');
  const key = $('#customKey');
  const model = $('#customModel');
  const commit = () => {
    if (!state.settings.custom) state.settings.custom = {};
    state.settings.custom.baseUrl = (base?.value || '').trim();
    state.settings.custom.key = (key?.value || '').trim();
    state.settings.custom.model = (model?.value || '').trim();
    save();
  };
  [base, key, model].forEach((el) => el?.addEventListener('change', commit));
  $('#customSave')?.addEventListener('click', () => {
    commit();
    toast('커스텀 AI 설정을 저장했습니다');
    updateModeNotice();
    document.dispatchEvent(new CustomEvent('mode:changed'));
  });
  $('#customReveal')?.addEventListener('click', () => {
    if (!key) return;
    const showing = key.type === 'text';
    key.type = showing ? 'password' : 'text';
    $('#customReveal').textContent = showing ? '보기' : '숨기기';
  });
  $('#customTest')?.addEventListener('click', async (e) => {
    commit();
    const btn = e.currentTarget;
    const prev = btn.textContent;
    btn.disabled = true;
    btn.textContent = '확인 중…';
    markKey('custom', 'wait', '확인 중');
    try {
      const r = await testProvider('custom');
      markKey('custom', r.ok ? 'ok' : 'err', r.ok ? '연결됨' : '실패');
      const hint = document.getElementById('hint-custom');
      if (hint) hint.textContent = r.message;
      toast(r.ok ? '커스텀 AI 연결 성공' : `커스텀 AI: ${r.message}`);
    } catch (err) {
      markKey('custom', 'err', '실패');
      toast(err.message || '연결에 실패했습니다');
    } finally {
      btn.disabled = false;
      btn.textContent = prev;
      updateModeNotice();
      document.dispatchEvent(new CustomEvent('mode:changed'));
    }
  });
}

/* ---------------- 데이터 관리 ---------------- */
function bindData() {
  $('#dataExport')?.addEventListener('click', () => {
    download(`ai-office-backup-${dateKey()}.json`, exportJson());
    toast('내 데이터를 내보냈습니다');
  });

  const file = $('#dataImport');
  $('#dataImportBtn')?.addEventListener('click', () => file?.click());
  file?.addEventListener('change', async () => {
    const f = file.files?.[0];
    if (!f) return;
    try {
      const text = await f.text();
      importJson(text);
      toast('가져왔습니다. 화면을 새로 고칩니다');
      setTimeout(() => location.reload(), 600);
    } catch (e) {
      toast('가져오지 못했습니다: ' + (e.message || 'JSON 형식 확인'));
    } finally {
      file.value = '';
    }
  });

  $('#dataWipe')?.addEventListener('click', () => {
    if (!confirm('이 기기에 저장된 모든 기록·플랫폼·API 키를 지웁니다. 계속할까요?')) return;
    if (!confirm('정말 전체 초기화할까요? 되돌릴 수 없습니다.')) return;
    wipe();
    toast('초기화했습니다');
    setTimeout(() => location.reload(), 600);
  });
}

/* 다른 탭에서 모드가 바뀌었을 때 표시 갱신 */
document.addEventListener('mode:changed', () => {
  try { updateModeNotice(); } catch (_) { /* noop */ }
});
