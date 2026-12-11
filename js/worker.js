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
  return { url: String(o.url || '').trim(), token: String(o.token || '').trim(), savedAt: o.savedAt || '' };
}

export function hasCfg() {
  const c = loadCfg();
  return !!(c.url && c.token);
}

export function saveCfg(url, token) {
  const cfg = { url: normUrl(url).url, token: String(token || '').trim(), savedAt: new Date().toISOString() };
  try {
    localStorage.setItem(CFG_KEY, JSON.stringify(cfg));
  } catch (e) {
    console.warn('PC 연결 설정을 저장하지 못했습니다', e);
  }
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
  const opt = {
    method,
    headers: { 'X-Worker-Token': c.token },
    cache: 'no-store',
    signal: timeoutSignal(timeout)
  };
  if (body !== null && body !== undefined) {
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(url, opt);
  } catch (e) {
    if (e && (e.name === 'TimeoutError' || e.name === 'AbortError')) {
      throw new WorkerError('timeout', '노트북이 15초 안에 답하지 않았습니다.', { cause: e });
    }
    // 브라우저는 CORS·네트워크 실패를 구분해 주지 않습니다 → 둘 다 안내
    throw new WorkerError('offline', '노트북에 닿지 못했습니다(꺼짐·터널 주소 변경·CORS).', { cause: e });
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text.slice(0, 400) }; }
  if (res.status === 401) {
    throw new WorkerError('token', '열쇠(TOKEN)가 맞지 않습니다. 노트북 화면의 토큰을 다시 넣어 주세요.', { status: 401, data });
  }
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `노트북이 ${res.status} 로 답했습니다.`;
    throw new WorkerError(res.status === 404 ? 'oldver' : 'http', msg, { status: res.status, data });
  }
  return data;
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
