/* 설정실 — API 키(BYOK) · 실행 모드 · 제작 툴 · 데이터 관리 */
import { state, save, getKey, setKey, exportJson, importJson, wipe } from './store.js';
import { $, $$, esc, toast, download, dateKey } from './ui.js';
import { testProvider, modeLabel, resolveMode, PROVIDER_LABEL } from './providers.js';

export const APP_VERSION = '1.1.1';

const PROVIDERS = [
  { id: 'gemini', label: 'Google Gemini' },
  { id: 'openai', label: 'OpenAI (GPT)' },
  { id: 'anthropic', label: 'Anthropic (Claude)' }
];

const TOOLS = [
  { id: 'kling', emoji: '🎬', name: '클링 AI', url: 'https://app.klingai.com/', hint: '이미지→영상 생성' },
  { id: 'suno', emoji: '🎵', name: '수노(Suno)', url: 'https://suno.com/', hint: 'BGM·노래 생성' },
  { id: 'typecast', emoji: '🎙️', name: '타입캐스트', url: 'https://typecast.ai/', hint: 'AI 나레이션' },
  { id: 'capcut', emoji: '✂️', name: '캡컷', url: 'https://www.capcut.com/ko-kr/', hint: '영상 편집' },
  { id: 'miricanvas', emoji: '🖼️', name: '미리캔버스', url: 'https://www.miricanvas.com/', hint: '썸네일·카드뉴스' }
];

let testing = false;

export function initSettings() {
  fillInputs();
  bindKeys();
  bindMode();
  renderTools();
  bindData();
  const ver = $('#appVersion');
  if (ver) ver.textContent = APP_VERSION;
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
  const pref = $('#preferredProvider');
  if (pref) pref.value = state.settings.provider || 'auto';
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

/* ---------------- 제작 툴 ---------------- */
function renderTools() {
  const box = $('#toolLauncher');
  if (!box) return;
  if (!state.tools) state.tools = {};
  box.innerHTML = TOOLS.map((t) => {
    if (!state.tools[t.id]) state.tools[t.id] = { memo: '' };
    return `<div class="tool-row" data-tool="${t.id}">
      <a class="btn btn-sm" href="${t.url}" target="_blank" rel="noopener"><span>${t.emoji}</span>${esc(t.name)} ↗</a>
      <div class="toolmeta tiny muted">${esc(t.hint)}</div>
      <input type="text" data-tool-memo="${t.id}" placeholder="계정·크레딧 메모" value="${esc(state.tools[t.id].memo || '')}" aria-label="${esc(t.name)} 메모">
    </div>`;
  }).join('');
  $$('[data-tool-memo]', box).forEach((el) => el.addEventListener('change', () => {
    state.tools[el.dataset.toolMemo] = { ...(state.tools[el.dataset.toolMemo] || {}), memo: el.value.trim().slice(0, 160) };
    save();
    toast('메모를 저장했습니다');
  }));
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
