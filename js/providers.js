/* AI 제공자 연결 — 브라우저에서 각 사 API로 직접 호출 (서버 없음) */
import { state, getKey } from './store.js';

export const PROVIDER_LABEL = { gemini: 'Gemini', openai: 'OpenAI', anthropic: 'Claude', custom: '커스텀 AI' };
export const PROVIDER_ORDER = ['gemini', 'openai', 'anthropic', 'custom'];

export class NoKeyError extends Error {
  constructor() { super('실전 모드인데 API 키가 없습니다. 설정실에서 키를 넣거나 데모 모드로 전환하세요.'); this.name = 'NoKeyError'; }
}
export class AiError extends Error {
  constructor(message, { provider, status, raw } = {}) {
    super(message);
    this.name = 'AiError';
    this.provider = provider;
    this.status = status;
    this.raw = raw;
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export function pickProvider() {
  const pref = state.settings.provider || 'auto';
  if (pref !== 'auto' && getKey(pref)) return pref;
  return PROVIDER_ORDER.find((p) => getKey(p)) || null;
}

/** auto | demo | live | nokey */
export function resolveMode() {
  if (state.settings.mode === 'demo') return 'demo';
  const p = pickProvider();
  if (p) return 'live';
  return state.settings.mode === 'live' ? 'nokey' : 'demo';
}

export function modeLabel() {
  const m = resolveMode();
  if (m === 'live') return { text: `실전 · ${PROVIDER_LABEL[pickProvider()]}`, mode: 'live' };
  if (m === 'nokey') return { text: '키 필요', mode: 'demo' };
  return { text: '데모 모드', mode: 'demo' };
}

function friendlyError(provider, status, raw) {
  const msg = String(raw || '');
  if (status === 400 || status === 404) {
    if (/API_KEY_INVALID|API key not valid|invalid_api_key/i.test(msg)) return 'API 키가 올바르지 않습니다. 설정실에서 다시 확인해 주세요.';
    if (/model/i.test(msg) && /not found|does not exist|unsupported/i.test(msg)) return '모델명을 찾을 수 없습니다. [연결 테스트]로 사용 가능한 모델을 자동 선택해 주세요.';
    return `요청이 거부되었습니다(400). ${msg.slice(0, 180)}`;
  }
  if (status === 401 || status === 403) {
    if (/quota|QUOTA/i.test(msg)) return '무료 할당량이 소진되었습니다. 잠시 후 다시 시도하거나 다른 제공자 키를 넣어 주세요.';
    return `키가 거부되었습니다(${status}). 결제/권한 상태와 키를 확인해 주세요. ${msg.slice(0, 140)}`;
  }
  if (status === 429) return '요청 한도(또는 크레딧)를 초과했습니다. 잠시 후 다시 시도하거나 다른 제공자로 바꿔 주세요.';
  if (status >= 500) return '제공자 서버가 잠시 불안정합니다. 조금 뒤 다시 시도해 주세요.';
  return msg.slice(0, 240) || `요청 실패(${status || '네트워크'})`;
}

async function request(url, options, provider) {
  let res;
  try {
    res = await fetch(url, options);
  } catch (e) {
    throw new AiError(
      '브라우저에서 API로 직접 연결하지 못했습니다. 인터넷 연결을 확인하고, 광고·추적 차단 확장이 있으면 이 사이트를 예외로 두세요.',
      { provider, status: 0, raw: String(e) }
    );
  }
  if (!res.ok) {
    let raw = '';
    try { raw = await res.text(); } catch (_) { /* noop */ }
    let parsedMsg = raw;
    try {
      const j = JSON.parse(raw);
      parsedMsg = j?.error?.message || j?.error?.status || j?.message || raw;
    } catch (_) { /* noop */ }
    throw new AiError(friendlyError(provider, res.status, parsedMsg), { provider, status: res.status, raw: raw.slice(0, 600) });
  }
  return res;
}

/* ---------- 실제 호출 ---------- */
async function callGemini({ system, prompt, maxTokens, json, useSearch }) {
  const key = getKey('gemini');
  const model = (state.settings.models.gemini || 'gemini-3.5-flash-lite').replace(/^models\//, '');
  const body = {
    contents: [{ role: 'user', parts: [{ text: prompt }] }],
    generationConfig: { temperature: 0.85, maxOutputTokens: Math.max(256, maxTokens || 1800) }
  };
  if (system) body.system_instruction = { parts: [{ text: system }] };
  // 구글 검색 그라운딩: responseMimeType(json)와 함께 쓰면 400이 나므로 텍스트로 받는다
  if (useSearch) body.tools = [{ google_search: {} }];
  if (json && !useSearch) body.generationConfig.responseMimeType = 'application/json';
  const res = await request(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(key)}`,
    { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    'gemini'
  );
  const data = await res.json();
  const cand = data?.candidates?.[0];
  const text = (cand?.content?.parts || []).map((p) => p.text || '').join('').trim();
  const sources = [...new Set((cand?.groundingMetadata?.groundingChunks || [])
    .map((c) => c?.web?.uri)
    .filter((u) => u && /^https?:/i.test(u)))].slice(0, 8);
  if (!text) {
    const reason = cand?.finishReason || data?.promptFeedback?.blockReason;
    throw new AiError(`응답이 비어 있습니다${reason ? ` (${reason})` : ''}. 다른 표현으로 다시 시도해 주세요.`, { provider: 'gemini' });
  }
  return { text, model, sources };
}

async function callOpenAI({ system, prompt, maxTokens, json }) {
  const key = getKey('openai');
  const model = state.settings.models.openai || 'gpt-4o-mini';
  const body = {
    model,
    messages: [
      ...(system ? [{ role: 'system', content: system }] : []),
      { role: 'user', content: prompt }
    ]
  };
  const modern = /^(gpt-5|o[1-9])/i.test(model);
  if (!modern) body.temperature = 0.85;
  if (json) body.response_format = { type: 'json_object' };
  const res = await request('https://api.openai.com/v1/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${key}` },
    body: JSON.stringify(body)
  }, 'openai');
  const data = await res.json();
  const text = (data?.choices?.[0]?.message?.content || '').trim();
  if (!text) throw new AiError('응답이 비어 있습니다. 다시 시도해 주세요.', { provider: 'openai' });
  return { text, model };
}

async function callAnthropic({ system, prompt, maxTokens, json }) {
  const key = getKey('anthropic');
  const model = state.settings.models.anthropic || 'claude-sonnet-4-5';
  const body = {
    model,
    max_tokens: Math.max(256, maxTokens || 1800),
    temperature: 0.85,
    messages: [{ role: 'user', content: prompt }]
  };
  if (system) body.system = system;
  const res = await request('https://api.anthropic.com/v1/messages', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'x-api-key': key,
      'anthropic-version': '2023-06-01',
      'anthropic-dangerous-direct-browser-access': 'true'
    },
    body: JSON.stringify(body)
  }, 'anthropic');
  const data = await res.json();
  const text = (data?.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('').trim();
  if (!text) throw new AiError('응답이 비어 있습니다. 다시 시도해 주세요.', { provider: 'anthropic' });
  return { text, model };
}

/* OpenAI 호환 커스텀 엔드포인트 (Base URL + API Key + 모델명) */
async function callCustom({ system, prompt, maxTokens, json }) {
  const cfg = state.settings.custom || {};
  const key = getKey('custom');
  const base = String(cfg.baseUrl || '').trim().replace(/\/+$/, '');
  if (!base) throw new AiError('설정실 > 커스텀 AI에 Base URL을 먼저 넣어 주세요.', { provider: 'custom' });
  const url = /\/chat\/completions$/.test(base) ? base : `${base}/chat/completions`;
  const body = {
    model: String(cfg.model || 'gpt-4o-mini').trim(),
    messages: [
      ...(system ? [{ role: 'system', content: system }] : []),
      { role: 'user', content: prompt }
    ],
    temperature: 0.85
  };
  if (json) body.response_format = { type: 'json_object' };
  const res = await request(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...(key ? { Authorization: `Bearer ${key}` } : {}) },
    body: JSON.stringify(body)
  }, 'custom');
  const data = await res.json();
  const text = (data?.choices?.[0]?.message?.content || data?.message?.content || '').trim();
  if (!text) throw new AiError('응답이 비어 있습니다. 모델명과 엔드포인트를 확인해 주세요.', { provider: 'custom' });
  return { text, model: body.model };
}

export async function callText({ provider, system, prompt, maxTokens = 1800, json = false, useSearch = false }) {
  const p = provider || pickProvider();
  if (!p) throw new NoKeyError();
  if (p === 'gemini') return callGemini({ system, prompt, maxTokens, json, useSearch });
  if (p === 'openai') return callOpenAI({ system, prompt, maxTokens, json });
  if (p === 'anthropic') return callAnthropic({ system, prompt, maxTokens, json });
  if (p === 'custom') return callCustom({ system, prompt, maxTokens, json });
  throw new AiError('알 수 없는 제공자입니다.', { provider: p });
}

/* ---------- JSON 파싱(느슨하게) ---------- */
export function parseJsonLoose(text) {
  if (!text) throw new AiError('빈 응답입니다.');
  let t = String(text).trim();
  t = t.replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '').trim();
  try { return JSON.parse(t); } catch (_) { /* continue */ }
  const first = t.search(/[[{]/);
  if (first >= 0) {
    const open = t[first];
    const close = open === '{' ? '}' : ']';
    let depth = 0, inStr = false, escNext = false;
    for (let i = first; i < t.length; i++) {
      const ch = t[i];
      if (inStr) {
        if (escNext) escNext = false;
        else if (ch === '\\') escNext = true;
        else if (ch === '"') inStr = false;
        continue;
      }
      if (ch === '"') inStr = true;
      else if (ch === open) depth++;
      else if (ch === close) {
        depth--;
        if (depth === 0) {
          const slice = t.slice(first, i + 1);
          try { return JSON.parse(slice); } catch (e) { break; }
        }
      }
    }
  }
  throw new AiError('AI 응답을 JSON으로 해석하지 못했습니다. 다시 시도해 주세요.', { raw: t.slice(0, 400) });
}

const JSON_RULE = '\n\n[출력 규칙] 아래 JSON 스키마에 맞는 JSON 객체 하나만 출력하세요. 설명, 인사, 마크다운 코드펜스는 쓰지 마세요. 모든 값은 한국어로 쓰고, 문자열 안에 줄바꿈이 필요하면 \\n을 사용하세요.';

export async function askJson({ system, prompt, maxTokens = 2200, demo, useSearch = false }) {
  const mode = resolveMode();
  if (mode === 'demo') {
    await sleep(600 + Math.random() * 500);
    return { data: demo(), mode: 'demo', provider: null, model: null, grounded: false, sources: [] };
  }
  if (mode === 'nokey') throw new NoKeyError();
  const provider = pickProvider();
  // 검색 그라운딩은 Gemini만 지원. json 모드 대신 텍스트로 받아 완만하게 파싱하고, 실패하면 일반 호출로 자동 폴백
  if (useSearch && provider === 'gemini') {
    try {
      const out = await callText({
        provider,
        system,
        prompt: prompt + '\n\n[출력 규칙] 아래 JSON 스키마에 맞는 JSON 객체 하나만 출력하세요. 설명·인사·마크다운 코드펜스는 쓰지 마세요. 모든 값은 한국어로 쓰세요.',
        maxTokens,
        json: false,
        useSearch: true
      });
      return { data: parseJsonLoose(out.text), mode: 'live', provider, model: out.model, grounded: true, sources: out.sources || [] };
    } catch (e) {
      console.warn('검색 그라운딩 응답을 해석하지 못해 일반 호출로 전환합니다:', e);
    }
  }
  const { text, model } = await callText({ provider, system, prompt: prompt + JSON_RULE, maxTokens, json: true });
  return { data: parseJsonLoose(text), mode: 'live', provider, model, grounded: false, sources: [] };
}

export async function askText({ system, prompt, maxTokens = 1400, demo }) {
  const mode = resolveMode();
  if (mode === 'demo') {
    await sleep(700 + Math.random() * 600);
    return { text: demo(), mode: 'demo', provider: null, model: null };
  }
  if (mode === 'nokey') throw new NoKeyError();
  const provider = pickProvider();
  const out = await callText({ provider, system, prompt, maxTokens });
  return { text: out.text, mode: 'live', provider, model: out.model };
}

/* ---------- 연결 테스트 ---------- */
export async function testProvider(name) {
  const key = getKey(name);
  if (!key) return { ok: false, message: '키를 먼저 입력해 주세요.' };
  try {
    if (name === 'gemini') {
      const res = await request(`https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key=${encodeURIComponent(key)}`, {}, 'gemini');
      const data = await res.json();
      const models = (data.models || []).filter((m) => (m.supportedGenerationMethods || []).includes('generateContent'));
      const ids = models.map((m) => m.name.replace(/^models\//, ''));
      // TTS·이미지·임베딩 모델은 일반 텍스트 요청에 쓸 수 없으므로 제외
      const isText = (id) => !/(tts|image|audio|embed|vision|computer-use|robotics|deep-research|lyria|antigravity|nano-banana|transcribe)/i.test(id);
      const textIds = ids.filter(isText);
      const preferred = ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-flash'];
      const good = preferred.find((p) => textIds.includes(p))
        || textIds.filter((id) => /^gemini/.test(id) && /flash/.test(id)).sort().pop()
        || textIds.find((id) => /^gemini/.test(id))
        || textIds[0];
      if (good) state.settings.models.gemini = good;
      return { ok: true, message: `연결 OK · 사용 가능한 모델 ${ids.length}개${good ? ` · 선택: ${good}` : ''}`, model: good, count: ids.length };
    }
    if (name === 'openai') {
      const res = await request('https://api.openai.com/v1/models', { headers: { Authorization: `Bearer ${key}` } }, 'openai');
      const data = await res.json();
      const ids = (data.data || []).map((m) => m.id).filter((id) => /^(gpt|o[1-9])/.test(id) && !/embed|audio|tts|realtime|image|transcribe|search|moderation|codex-mini|davinci|whisper/i.test(id));
      const pref = ['gpt-4o-mini', 'gpt-4.1-mini', 'gpt-4o', 'gpt-5-mini', 'gpt-5'];
      const good = pref.find((p) => ids.includes(p)) || ids.sort()[0];
      if (good) state.settings.models.openai = good;
      return { ok: true, message: `연결 OK · 채팅 모델 ${ids.length}개${good ? ` · 선택: ${good}` : ''}`, model: good, count: ids.length };
    }
    if (name === 'anthropic') {
      const res = await request('https://api.anthropic.com/v1/models?limit=100', {
        headers: {
          'x-api-key': key,
          'anthropic-version': '2023-06-01',
          'anthropic-dangerous-direct-browser-access': 'true'
        }
      }, 'anthropic');
      const data = await res.json();
      const ids = (data.data || []).map((m) => m.id);
      const good = ids.find((id) => /sonnet-4/.test(id)) || ids.find((id) => /haiku/.test(id)) || ids[0];
      if (good) state.settings.models.anthropic = good;
      return { ok: true, message: `연결 OK · 모델 ${ids.length}개${good ? ` · 선택: ${good}` : ''}`, model: good, count: ids.length };
    }
    if (name === 'youtube') {
      const res = await request(`https://www.googleapis.com/youtube/v3/videos?part=snippet&chart=mostPopular&maxResults=1&regionCode=KR&key=${encodeURIComponent(key)}`, {}, 'youtube');
      const data = await res.json();
      const title = data?.items?.[0]?.snippet?.title;
      return { ok: true, message: `연결 OK · 인기 영상 확인${title ? `: ${title.slice(0, 40)}` : ''}` };
    }
    if (name === 'custom') {
      const cfg = state.settings.custom || {};
      const base = String(cfg.baseUrl || '').trim().replace(/\/+$/, '');
      if (!base) return { ok: false, message: 'Base URL을 먼저 입력해 주세요.' };
      const res = await request(`${base}/models`, {
        headers: { ...(String(cfg.key || '').trim() ? { Authorization: `Bearer ${String(cfg.key).trim()}` } : {}) }
      }, 'custom');
      const data = await res.json();
      const ids = (data?.data || []).map((m) => m.id).filter(Boolean);
      return { ok: true, message: `연결 OK · 모델 ${ids.length}개${cfg.model ? ` · 사용: ${cfg.model}` : ''}`, count: ids.length };
    }
    return { ok: false, message: '알 수 없는 대상입니다.' };
  } catch (e) {
    return { ok: false, message: e.message || '연결 실패' };
  }
}
