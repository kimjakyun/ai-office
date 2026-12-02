/* 공통 UI 유틸 */

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

export function esc(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function fmtNum(n) {
  const v = Number(n);
  if (!isFinite(v)) return '-';
  return v.toLocaleString('ko-KR');
}

export function compact(n) {
  const v = Number(n);
  if (!isFinite(v)) return '-';
  if (v >= 100000000) return (v / 100000000).toFixed(v >= 1000000000 ? 0 : 1).replace(/\.0$/, '') + '억';
  if (v >= 10000) return (v / 10000).toFixed(v >= 100000 ? 0 : 1).replace(/\.0$/, '') + '만';
  if (v >= 1000) return (v / 1000).toFixed(1).replace(/\.0$/, '') + '천';
  return String(v);
}

export function dateKey(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function todayKo(d = new Date()) {
  const days = ['일', '월', '화', '수', '목', '금', '토'];
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${days[d.getDay()]})`;
}

export function relDate(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return '방금';
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
  if (diff < 86400 * 30) return `${Math.floor(diff / 86400)}일 전`;
  return `${d.getFullYear()}.${d.getMonth() + 1}.${d.getDate()}.`;
}

export function dday(dateStr) {
  if (!dateStr) return { label: '-', cls: 'na', days: null };
  const target = new Date(dateStr + 'T00:00:00');
  if (isNaN(target)) return { label: '날짜?', cls: 'na', days: null };
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((target - today) / 86400000);
  if (days === 0) return { label: 'D-DAY', cls: 'hot', days };
  if (days > 0) return { label: `D-${days}`, cls: days <= 3 ? 'hot' : days <= 7 ? 'soon' : 'off', days };
  return { label: `D+${-days}`, cls: 'done', days };
}

let toastTimer;
export function toast(message, ms = 2200) {
  const el = $('#toast');
  if (!el) return;
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), ms);
}

export async function copyText(text, label = '복사되었습니다 ✅') {
  const t = String(text ?? '');
  if (!t) { toast('복사할 내용이 없습니다'); return false; }
  // 1) Clipboard API — https(보안 컨텍스트) + 사용자 제스처에서만 동작
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(t);
      toast(label);
      return true;
    }
  } catch (e) {
    console.warn('clipboard API 실패 → execCommand 폴백', e);
  }
  // 2) textarea + execCommand 폴백 — http, 구형 안드로이드 웹뷰, 권한 거부 대비
  if (legacyCopy(t)) { toast(label); return true; }
  toast('복사에 실패했습니다. 내용을 길게 눌러 직접 복사해 주세요.', 2800);
  return false;
}

function legacyCopy(text) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;padding:0;border:0;opacity:0;pointer-events:none;z-index:-1;';
  const y = window.scrollY;
  const active = document.activeElement;
  document.body.appendChild(ta);
  let ok = false;
  try {
    ta.focus({ preventScroll: true });
    ta.select();
    ta.setSelectionRange(0, text.length);
    ok = document.execCommand('copy');
  } catch (e) {
    console.warn('execCommand 복사 실패', e);
    ok = false;
  } finally {
    ta.remove();
    if (active && typeof active.focus === 'function') { try { active.focus({ preventScroll: true }); } catch (_) { /* noop */ } }
    window.scrollTo(0, y);
  }
  return !!ok;
}

export function download(filename, text, type = 'application/json') {
  const blob = new Blob([text], { type: `${type};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

/* 아주 가벼운 마크다운 → HTML (외부 라이브러리 없이) */
export function mdToHtml(src) {
  if (!src) return '';
  let text = String(src).replace(/\r\n/g, '\n');

  // 코드 블록 먼저 보존
  const blocks = [];
  text = text.replace(/```([a-zA-Z0-9+-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(`<pre><code>${esc(code.replace(/\n$/, ''))}</code></pre>`);
    return `\u0000CODE${blocks.length - 1}\u0000`;
  });

  const inline = (s) => {
    let out = esc(s);
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
    out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    out = out.replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,·!?]|$)/g, '$1<em>$2</em>');
    out = out.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    return out;
  };

  const lines = text.split('\n');
  const out = [];
  let list = null; // 'ul' | 'ol'
  let quote = false;

  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  const closeQuote = () => { if (quote) { out.push('</blockquote>'); quote = false; } };

  for (const raw of lines) {
    const line = raw.replace(/\s+$/, '');
    if (/^\u0000CODE\d+\u0000$/.test(line.trim())) {
      closeList(); closeQuote();
      out.push(blocks[Number(line.trim().replace(/\u0000CODE|\u0000/g, ''))]);
      continue;
    }
    if (!line.trim()) { closeList(); closeQuote(); continue; }

    const h = line.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      closeList(); closeQuote();
      const level = Math.min(6, h[1].length + 2);
      out.push(`<h${level}>${inline(h[2])}</h${level}>`);
      continue;
    }
    if (/^(-{3,}|\*{3,})$/.test(line.trim())) { closeList(); closeQuote(); out.push('<hr>'); continue; }
    if (/^>\s?/.test(line)) {
      closeList();
      if (!quote) { out.push('<blockquote>'); quote = true; }
      out.push(`<p>${inline(line.replace(/^>\s?/, ''))}</p>`);
      continue;
    }
    const ol = line.match(/^\s*(\d+)[.)]\s+(.*)$/);
    const ul = line.match(/^\s*[-*•]\s+(.*)$/);
    if (ol) {
      closeQuote();
      if (list !== 'ol') { closeList(); out.push('<ol>'); list = 'ol'; }
      out.push(`<li>${inline(ol[2])}</li>`);
      continue;
    }
    if (ul) {
      closeQuote();
      if (list !== 'ul') { closeList(); out.push('<ul>'); list = 'ul'; }
      out.push(`<li>${inline(ul[1])}</li>`);
      continue;
    }
    closeList(); closeQuote();
    out.push(`<p>${inline(line)}</p>`);
  }
  closeList(); closeQuote();
  return out.join('\n');
}

export function setLoading(name, on, text) {
  const el = typeof name === 'string' ? document.getElementById(name) : name;
  if (!el) return;
  el.classList.toggle('show', !!on);
  if (text) {
    const t = el.querySelector('[id$="LoaderText"]') || el.querySelector('span:last-child');
    if (t) t.textContent = text;
  }
}

export function showResult(container, html) {
  const el = typeof container === 'string' ? document.getElementById(container) : container;
  if (!el) return;
  el.innerHTML = html;
  el.classList.add('show');
}

export function errorNotice(msg, extra = '') {
  return `<div class="notice bad"><span>⚠️</span><span><b>${esc(msg)}</b>${extra ? `<br>${extra}` : ''}</span></div>`;
}

export function debounce(fn, ms = 250) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

export function uid() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
}

/* 복사 버튼을 문서 전체에서 위임 처리 (동적 렌더링 뒤에도 항상 동작) */
export function wireCopyButtons() {
  document.addEventListener('click', (e) => {
    // data-copy-text만 있는 버튼도 잡는다 (예전에는 [data-copy]만 찾아서 복사가 전혀 안 됐음)
    const btn = e.target.closest('[data-copy-text], [data-copy]');
    if (!btn) return;
    e.preventDefault();
    let text = btn.getAttribute('data-copy-text');
    if (text == null) {
      const id = btn.getAttribute('data-copy');
      const src = id ? document.getElementById(id) : null;
      if (src) {
        text = src.dataset.copyValue != null ? src.dataset.copyValue : src.innerText;
      }
    }
    if (text == null) return;
    copyText(text, btn.getAttribute('data-copy-label') || '복사되었습니다 ✅');
  });
}
