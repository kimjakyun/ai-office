/* PC 작업실(pc-worker) 원격 연결 클라이언트
   ─ 이 파일에는 터널 주소도 토큰도 절대 적지 않습니다.
   ─ 주소·열쇠는 사장님이 화면에서 넣거나 #worker_url=… 링크로 열 때 한 번만 받아
     이 기기 브라우저(localStorage)에 저장합니다. */

const CFG_KEY = 'ai-office.pc.v1';
const DEFAULT_TIMEOUT = 15000;

/* ---------------- 연결 설정 ---------------- */
function readRaw() {
  try {
    const raw = localStorage.getItem(CFG_KEY);
    if (!raw) return null;
    const o = JSON.parse(raw);
    if (!o || typeof o !== 'object') return null;
    return o;
  } catch (e) {
    return null;
  }
}

export function loadCfg() {
  const o = readRaw() || {};
  return { url: String(o.url || '').trim(), token: String(o.token || '').trim(), savedAt: o.savedAt || '',
    lan: Array.isArray(o.lan) ? o.lan : [], name: String(o.name || ''), via: String(o.via || '') };
}

export function hasCfg() {
  const c = loadCfg();
  return !!(c.url && c.token);
}

export function saveCfg(url, token, meta = {}) {
  const cfg = { url: normUrl(url).url, token: String(token || '').trim(), savedAt: new Date().toISOString() };
  if (meta && (meta.lan || meta.name)) {
    cfg.lan = Array.isArray(meta.lan) ? meta.lan.map((x) => normUrl(x).url).filter(Boolean) : [];
    cfg.name = String(meta.name || '');
  }
  if (meta && meta.via) cfg.via = String(meta.via);
  try {
    localStorage.setItem(CFG_KEY, JSON.stringify(cfg));
  } catch (e) {
    console.warn('PC 연결 설정을 저장하지 못했습니다', e);
  }
  if (cfg.url && cfg.token) rememberConnection(cfg, meta && meta.via);
  return cfg;
}

export function clearCfg() {
  try { localStorage.removeItem(CFG_KEY); } catch (e) { /* noop */ }
}

/* 붙여넣기 실수 정리 — 끝 슬래시·/api·?token=… 를 알아서 떼어 냅니다. */
export function normUrl(input) {
  let text = String(input || '').trim();
  let token = '';
  if (!text) return { url: '', token };
  if (!/^https?:\/\//i.test(text)) text = 'https://' + text;
  // 주소에 딸려 온 열쇠(?token=… 또는 #worker_token=…) 분리
  try {
    const u = new URL(text);
    const q = u.searchParams.get('token') || u.searchParams.get('worker_token');
    if (q) token = q;
    u.search = '';
    u.hash = '';
    let path = u.pathname.replace(/\/+$/, '');
    path = path.replace(/\/api$/i, '');
    u.pathname = path || '/';
    text = u.toString().replace(/\/+$/, '');
  } catch (e) {
    text = text.replace(/\?.*$/, '').replace(/#.*$/, '').replace(/\/+$/, '');
  }
  return { url: text, token };
}

/* #worker_url=…&worker_token=… (또는 ?worker_url=…) 로 열면 저장하고 주소를 깨끗이 지웁니다.
   해시는 서버 로그·리퍼러에 남지 않아 더 안전합니다. */
export function captureFromLocation() {
  const hash = String(location.hash || '');
  const search = String(location.search || '');
  const pick = (text) => {
    const out = {};
    text.replace(/^[#?]/, '').split('&').forEach((pair) => {
      if (!pair) return;
      const i = pair.indexOf('=');
      const k = decodeURIComponent(i < 0 ? pair : pair.slice(0, i)).trim();
      const v = i < 0 ? '' : decodeURIComponent(pair.slice(i + 1).replace(/\+/g, ' '));
      if (/^(worker_?url|url)$/i.test(k)) out.url = v;
      if (/^(worker_?token|token)$/i.test(k)) out.token = v;
    });
    return out;
  };
  const fromHash = /worker_?(url|token)=|^#?(url|token)=/i.test(hash) ? pick(hash) : {};
  const fromSearch = /worker_?(url|token)=/i.test(search) ? pick(search) : {};
  const found = { ...fromSearch, ...fromHash };
  if (!found.url && !found.token) return null;

  const before = loadCfg();
  const url = normUrl(found.url || before.url).url;
  const token = String(found.token || normUrl(found.url || '').token || before.token).trim();
  if (!url || !token) return { incomplete: true };
  saveCfg(url, token);

  // 주소창에서 열쇠를 지운다(기록·공유 방지)
  try {
    const clean = location.pathname + (hash.includes('worker_') || /^#(url|token)=/i.test(hash) ? '#pc' : '');
    history.replaceState(null, '', clean);
  } catch (e) { /* noop */ }
  return { url, token };
}

/* 이 폰에서 바로 열 수 있는 자동 연결 링크 (지금 보고 있는 화면 그대로) */
export function autoLink() {
  const c = loadCfg();
  if (!c.url || !c.token) return '';
  let path = location.pathname;
  if (path.endsWith('/index.html')) path = path.slice(0, -'index.html'.length);
  else if (!path.endsWith('/')) path += '/';
  return `${location.origin}${path}#worker_url=${encodeURIComponent(c.url)}&worker_token=${encodeURIComponent(c.token)}`;
}

/* ---------------- 호출 ---------------- */
export class WorkerError extends Error {
  constructor(kind, message, extra = {}) {
    super(message);
    this.kind = kind;
    Object.assign(this, extra);
  }
}

function timeoutSignal(ms) {
  if (typeof AbortSignal !== 'undefined' && AbortSignal.timeout) return AbortSignal.timeout(ms);
  const ctl = new AbortController();
  setTimeout(() => ctl.abort(), ms);
  return ctl.signal;
}

export async function call(path, { method = 'GET', body = null, timeout = DEFAULT_TIMEOUT, cfg = null } = {}) {
  const c = cfg || loadCfg();
  if (!c.url || !c.token) throw new WorkerError('noconfig', '노트북 주소와 열쇠를 먼저 넣어 주세요.');
  const url = normUrl(c.url).url + (path.startsWith('/') ? path : `/${path}`);
  let status = 0;
  let text = '';
  try {
    const res = await rawRequest(url, { method, token: c.token, body, timeout });
    status = res.status; text = res.text;
  } catch (e) {
    if (e && (e.name === 'TimeoutError' || e.name === 'AbortError')) {
      throw new WorkerError('timeout', '노트북이 15초 안에 답하지 않았습니다.', { cause: e });
    }
    // 브라우저는 CORS·네트워크 실패를 구분해 주지 않습니다 → 둘 다 안내
    throw new WorkerError('offline', '노트북에 닿지 못했습니다(꺼짐·터널 주소 변경·CORS).', { cause: e });
  }
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text.slice(0, 400) }; }
  if (status === 401) {
    throw new WorkerError('token', '열쇠(TOKEN)가 맞지 않습니다. 노트북 화면의 토큰을 다시 넣어 주세요.', { status: 401, data });
  }
  if (status < 200 || status >= 300) {
    const msg = (data && (data.detail || data.message || data.error)) || `노트북이 ${status} 로 답했습니다.`;
    throw new WorkerError(status === 404 ? 'oldver' : 'http', msg, { status, data });
  }
  return data;
}

/* 한 번의 요청 — 앱(안드로이드) 안이면 앱 다리로도 보냅니다.
   https 화면에서 http://192.168.x.x(같은 와이파이 노트북)로 가는 요청은 브라우저가 막으므로,
   앱이 대신 보내고 결과(status·text)를 돌려줍니다. */
async function rawRequest(url, { method = 'GET', token = '', body = null, timeout = DEFAULT_TIMEOUT } = {}) {
  const app = typeof window !== 'undefined' ? window.BanjjakApp : null;
  if (app && typeof app.httpRequest === 'function') {
    try {
      const out = await bridgeHttp(url, { method, token, body, timeout });
      if (out && typeof out.status === 'number' && out.status > 0) return out;
    } catch (e) { /* 다리 실패 → 아래 fetch 로 */ }
  }
  const opt = {
    method,
    headers: { 'X-Worker-Token': token },
    cache: 'no-store',
    signal: timeoutSignal(timeout)
  };
  if (body !== null && body !== undefined) {
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  const res = await fetch(url, opt);
  return { status: res.status, text: await res.text() };
}

/* ---------------- 읽기 ---------------- */
export async function fetchState() {
  return call('/api/state', { timeout: 20000 });
}

export async function fetchLogs(after = -1) {
  return call(`/api/logs?after=${Number.isFinite(after) ? after : -1}`, { timeout: 9000 });
}

/* ---------------- 일감(job) ---------------- */
export async function startJob(path, body) {
  const res = await call(path, { method: 'POST', body: body || {} });
  const id = res && (res.job_id || res.id);
  if (!id) throw new WorkerError('job', '일감 번호를 받지 못했습니다.', { data: res });
  return id;
}

export async function getJob(id) {
  return call(`/api/job/${encodeURIComponent(id)}`, { timeout: 9000 });
}

/* job 이 끝날 때까지 2.5초 간격으로 확인 (기본 6분) */
export async function waitJob(id, onTick = null, { interval = 2500, limit = 145 } = {}) {
  for (let i = 0; i < limit; i += 1) {
    const job = await getJob(id);
    if (onTick) onTick(job);
    if (job && (job.status === 'done' || job.status === 'error')) return job;
    await new Promise((r) => setTimeout(r, interval));
  }
  throw new WorkerError('timeout', '작업이 6분 안에 끝나지 않았습니다. 노트북 화면에서 직접 확인해 주세요.');
}

/* 결과에서 화면에 쓸 알맹이만 골라 냅니다(영상 분석은 원문이 아주 큽니다). */
export function jobOutcome(job) {
  const out = { status: job?.status || '', error: job?.error || '', title: job?.title || '', at: job?.ended || job?.started || '', result: null };
  const r = job?.result;
  if (!r || typeof r !== 'object') { out.result = r === undefined ? null : r; return out; }
  const pick = (o, keys) => {
    const d = {};
    keys.forEach((k) => { if (o[k] !== undefined) d[k] = o[k]; });
    return d;
  };
  if (r.analysis || r.video) {
    out.kind = 'video';
    out.result = {
      ok: r.ok, mode: r.mode,
      video: pick(r.video || {}, ['title', 'channel', 'length', 'views', 'published']),
      analysis: pick(r.analysis || {}, ['one_line', 'target_viewer', 'hook', 'structure', 'apply', 'next_action', 'risks'])
    };
    return out;
  }
  if (Array.isArray(r.items)) {
    out.kind = 'list';
    out.result = { ok: r.ok, keyword: r.keyword, count: r.count, note: r.note, items: r.items.slice(0, 8) };
    return out;
  }
  if (r.rows) {
    out.kind = 'rows';
    out.result = { ok: r.ok, checked_at: r.checked_at, rows: (r.rows || []).slice(0, 20), summary: r.summary,
      message: r.message, keyword: r.keyword, scanned: r.scanned, count: r.count, filters: r.filters,
      issued: (r.issued || []).slice(0, 6), issued_note: r.issued_note, note: r.note,
      csv_path: r.csv_path, json_path: r.json_path };
    return out;
  }
  if (r.images || r.body || r.video || r.caption) {
    // 새 기능(캐러셀·원고·가격 배지)은 결과를 그대로 넘깁니다.
    out.kind = 'rich';
    out.result = {
      ok: r.ok, message: r.message, error: r.error,
      images: (r.images || []).slice(0, 12), count: r.count, size: r.size,
      caption: String(r.caption || '').slice(0, 4000),
      caption_text: String(r.caption_text || '').slice(0, 6000),
      hashtags: (r.hashtags || []).slice(0, 20), pinned: r.pinned, zip: r.zip, folder: r.folder,
      title: String(r.title || '').slice(0, 200), body: String(r.body || '').slice(0, 12000),
      first3: String(r.first3 || '').slice(0, 600), tags: (r.tags || []).slice(0, 20),
      photo_notes: (r.photo_notes || []).slice(0, 12), char_count: r.char_count, mode: r.mode,
      saved: r.saved, save_note: r.save_note, save_url: r.save_url, path: r.path,
      video: r.video, source: r.source, size_mb: r.size_mb, seconds: r.seconds,
      resolution: r.resolution, topic: r.topic, used_ai: r.used_ai
    };
    return out;
  }
  if (r.dry_run !== undefined && Array.isArray(r.steps)) {
    out.kind = 'social';
    const steps = r.steps.slice(0, 4).map((s) => ({
      kind: s.kind || '', ok: s.ok !== false, posted: Number(s.posted || 0),
      targets: Number(s.targets || 0),
      note: String(s.note || '').slice(0, 200),
      error: String(s.error || '').slice(0, 200)
    }));
    out.result = { ok: r.ok !== false, dry_run: !!r.dry_run, posted: Number(r.posted || 0), at: r.at || '', steps,
      errors: steps.map((s) => s.error).filter(Boolean) };
    return out;
  }
  if (r.targets || r.dry_run !== undefined) {
    out.kind = 'social';
    out.result = pick(r, ['ok', 'dry_run', 'posted', 'targets', 'errors', 'note']);
    return out;
  }
  out.kind = 'plain';
  out.result = pick(r, ['ok', 'message', 'note', 'logged_in', 'profile', 'completion', 'headline',
    'description', 'screenshots', 'url', 'count', 'mode']);
  if (!Object.keys(out.result).length) {
    const s = JSON.stringify(r);
    out.result = { note: s.length > 600 ? `${s.slice(0, 600)}…` : s };
  }
  return out;
}


/* ================= 간편 연결 (1줄 코드 · QR · 같은 와이파이 · 최근 연결) =================
   ─ 노트북 [📱 폰 연결] 창이 만든 1줄 코드(bjk1.…)나 QR 문자열이면 주소·열쇠·와이파이 주소가 한 번에 들어옵니다.
   ─ 앱(반짝반짝 PC작업실)에서는 앱 다리로 같은 와이파이 노트북을 찾고, 6자리 짝짓기 코드로 열쇠를 받아옵니다.
   ─ 성공한 연결은 최근 연결(최대 6개)에 남고, 다음에 자동으로 다시 연결합니다. */
const RECENT_KEY = 'ai-office.pc.recent.v1';
const CODE_PREFIX = 'bjk1.';

export function listRecent() {
  try {
    const a = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]');
    return Array.isArray(a) ? a : [];
  } catch (e) { return []; }
}

function rememberConnection(cfg, via) {
  try {
    const rows = listRecent().filter((r) => !(r.url === cfg.url && r.token === cfg.token));
    rows.unshift({ url: cfg.url, token: cfg.token, lan: cfg.lan || [], name: cfg.name || '',
      via: via || '', at: new Date().toISOString() });
    localStorage.setItem(RECENT_KEY, JSON.stringify(rows.slice(0, 6)));
  } catch (e) { /* noop */ }
}

export function forgetRecent() {
  try { localStorage.removeItem(RECENT_KEY); } catch (e) { /* noop */ }
}

function b64ToText(b64) {
  const pad = '='.repeat((4 - (b64.length % 4)) % 4);
  const bin = atob(b64.replace(/-/g, '+').replace(/_/g, '/') + pad);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder('utf-8').decode(bytes);
}

export function parseConnectCode(text) {
  const raw = String(text || '').trim();
  if (!raw) return null;
  if (raw.startsWith(CODE_PREFIX)) {
    try {
      const d = JSON.parse(b64ToText(raw.slice(CODE_PREFIX.length).replace(/\s+/g, '')));
      if (!d || !d.t) return null;
      const lan = (Array.isArray(d.l) ? d.l : []).map((x) => normUrl(x).url).filter(Boolean);
      return { url: normUrl(d.u || '').url, token: String(d.t), lan, name: String(d.n || '') };
    } catch (e) { return null; }
  }
  const parts = raw.split(/[\s|]+/).filter(Boolean);
  if (parts.length >= 2 && /^https?:\/\//i.test(parts[0]) && !/^https?:\/\//i.test(parts[1])) {
    return { url: normUrl(parts[0]).url, token: parts[1].trim(), lan: [], name: '' };
  }
  const u = normUrl(raw);
  if (u.url && u.token) return { url: u.url, token: u.token, lan: [], name: '' };
  return null;
}

export function isLanUrl(url) {
  return /^http:\/\/(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)/i.test(String(url || ''));
}

export async function probeUrl(url, token, timeout = 6000) {
  try {
    const st = await call('/api/state', { timeout, cfg: { url: normUrl(url).url, token } });
    return st && st.version ? st : null;
  } catch (e) { return null; }
}

/* 1줄 코드(또는 QR 문자열)로 연결 — 담긴 터널 주소와 같은 와이파이 주소를 차례로 시도 */
export async function connectWithCode(text, { timeout = 6000 } = {}) {
  const code = parseConnectCode(text);
  if (!code || !code.token) {
    throw new WorkerError('code', '연결코드를 읽지 못했습니다. 노트북 [📱 폰 연결] 창의 1줄 코드를 그대로 붙여넣어 주세요.');
  }
  const cands = [code.url, ...code.lan].filter(Boolean);
  for (const u of cands) {
    const st = await probeUrl(u, code.token, timeout);
    if (st) {
      const via = isLanUrl(u) ? 'lan' : 'tunnel';
      saveCfg(u, code.token, { lan: code.lan, name: code.name, via });
      return { url: u, token: code.token, state: st, via, lan: code.lan };
    }
  }
  throw new WorkerError('offline', '연결코드는 읽었지만 노트북에 닿지 못했습니다. 같은 와이파이면 노트북이 켜져 있는지, 밖이면 원격 연결이 켜져 있는지 확인해 주세요.');
}

/* 6자리 짝짓기 코드로 같은 와이파이 노트북에서 열쇠 받기 */
export async function pairWithCode(lanUrl, code, { timeout = 8000 } = {}) {
  const base = normUrl(lanUrl).url;
  const body = { code: String(code || '').trim() };
  let res = null;
  const app = typeof window !== 'undefined' ? window.BanjjakApp : null;
  if (app && typeof app.httpRequest === 'function') {
    const out = await bridgeHttp(base + '/api/pair/claim', { method: 'POST', token: '', body, timeout });
    if (out && out.status > 0) res = { status: out.status, text: out.text };
  }
  if (!res) {
    try {
      const r = await fetch(base + '/api/pair/claim', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body), signal: timeoutSignal(timeout)
      });
      res = { status: r.status, text: await r.text() };
    } catch (e) {
      throw new WorkerError('offline', '같은 와이파이의 노트북에 닿지 못했습니다.');
    }
  }
  let data = null;
  try { data = JSON.parse(res.text); } catch (e) { data = null; }
  if (res.status !== 200 || !data || !data.ok) {
    throw new WorkerError('pair', (data && data.error) || ('짝짓기 실패 (' + res.status + ')'));
  }
  const token = String(data.token || '');
  const lan = (data.lan || []).map((x) => normUrl(x).url).filter(Boolean);
  const cands = [base, ...lan, normUrl(data.url || '').url].filter(Boolean);
  let okUrl = ''; let st = null;
  for (const u of cands) { st = await probeUrl(u, token, timeout); if (st) { okUrl = u; break; } }
  if (!st) throw new WorkerError('offline', '짝짓기는 됐지만 연결 확인에 실패했습니다.');
  saveCfg(okUrl, token, { lan, name: data.name || '노트북', via: isLanUrl(okUrl) ? 'lan' : 'tunnel' });
  return { url: okUrl, token, state: st, via: isLanUrl(okUrl) ? 'lan' : 'tunnel', lan };
}

/* 앱 다리(안드로이드) — 한 번의 HTTP 요청을 앱이 대신 보냄 */
let _bridgeSeq = 0;
const _bridgeWaits = new Map();
if (typeof window !== 'undefined') {
  window.BanjjakOnHttp = function (id, payload) {
    const w = _bridgeWaits.get(id);
    if (!w) return;
    _bridgeWaits.delete(id);
    try { w.resolve(typeof payload === 'string' ? JSON.parse(payload) : payload); }
    catch (e) { w.resolve({ status: 0, text: '' }); }
  };
}

function bridgeHttp(url, { method = 'GET', token = '', body = null, timeout = DEFAULT_TIMEOUT } = {}) {
  return new Promise((resolve) => {
    const app = window.BanjjakApp;
    const id = 'h' + (++_bridgeSeq);
    const timer = setTimeout(() => {
      if (_bridgeWaits.has(id)) { _bridgeWaits.delete(id); resolve({ status: 0, text: '' }); }
    }, Number(timeout || DEFAULT_TIMEOUT) + 4000);
    _bridgeWaits.set(id, { resolve: (v) => { clearTimeout(timer); resolve(v); } });
    try {
      app.httpRequest(id, String(method || 'GET'), String(url), String(token || ''),
        body == null ? '' : JSON.stringify(body), String(Math.round(Number(timeout || DEFAULT_TIMEOUT))));
    } catch (e) {
      clearTimeout(timer); _bridgeWaits.delete(id); resolve({ status: 0, text: '' });
    }
  });
}

export function hasNativeBridge() {
  const app = typeof window !== 'undefined' ? window.BanjjakApp : null;
  return !!(app && typeof app.scanLan === 'function');
}

/* 같은 와이파이에서 노트북 찾기(앱) — ["http://192.168.x.y:8787", ...] */
export function nativeScanLan(timeoutMs = 15000) {
  return new Promise((resolve) => {
    const app = typeof window !== 'undefined' ? window.BanjjakApp : null;
    if (!app || typeof app.scanLan !== 'function') { resolve([]); return; }
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(Array.isArray(v) ? v : []); } };
    window.BanjjakOnLan = (payload) => {
      try { finish(typeof payload === 'string' ? JSON.parse(payload) : payload); } catch (e) { finish([]); }
    };
    try { app.scanLan(); } catch (e) { finish([]); }
    setTimeout(() => finish([]), timeoutMs);
  });
}

/* QR 코드 찍기(앱) — 찍은 글자 또는 null */
export function nativeScanQr(timeoutMs = 120000) {
  return new Promise((resolve) => {
    const app = typeof window !== 'undefined' ? window.BanjjakApp : null;
    if (!app || typeof app.scanQr !== 'function') { resolve(null); return; }
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v == null ? null : String(v)); } };
    window.BanjjakOnQr = (text) => finish(text);
    window.BanjjakOnQrCancel = () => finish(null);
    try { app.scanQr(); } catch (e) { finish(null); }
    setTimeout(() => finish(null), timeoutMs);
  });
}

/* 저장된 후보 + (앱이면) 같은 와이파이에서 찾은 PC 로 다시 연결 */
export async function autoReconnect({ timeout = 5000, includeScan = true } = {}) {
  const tries = [];
  const seen = new Set();
  const push = (url, token, lan, name) => {
    const u = normUrl(url || '').url;
    if (!u || !token || seen.has(u + '|' + token)) return;
    seen.add(u + '|' + token);
    tries.push({ url: u, token, lan: lan || [], name: name || '' });
  };
  const cur = loadCfg();
  if (cur.url && cur.token) push(cur.url, cur.token, cur.lan, cur.name);
  for (const r of listRecent()) {
    push(r.url, r.token, r.lan, r.name);
    for (const l of (r.lan || [])) push(l, r.token, r.lan, r.name);
  }
  if (includeScan && hasNativeBridge()) {
    let hosts = [];
    try { hosts = await nativeScanLan(); } catch (e) { hosts = []; }
    if (hosts.length) {
      const tokens = Array.from(new Set(tries.map((t) => t.token)));
      for (const t of tokens) for (const h of hosts) push(h, t, hosts, '');
    }
  }
  for (const t of tries) {
    const st = await probeUrl(t.url, t.token, timeout);
    if (st) {
      const via = isLanUrl(t.url) ? 'lan' : 'tunnel';
      saveCfg(t.url, t.token, { lan: t.lan, name: t.name, via });
      return { url: t.url, token: t.token, state: st, via };
    }
  }
  return null;
}
