/* 운영 채널 관리 — 10개 기본 채널 + 사용자 추가분 (localStorage) */
import { state, save, defaultChannels } from './store.js';

function uidLike() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
}

export function channels() {
  if (!Array.isArray(state.channels)) state.channels = defaultChannels();
  return state.channels;
}

export function findChannel(id) {
  return channels().find((c) => c.id === id) || null;
}

export function isMusicChannel(c) {
  return !!c && (c.type === 'music' || /bgm|음악|플레이리스트|music/i.test(`${c.topic || ''} ${c.name || ''}`));
}

export function isLongChannel(c) {
  return !!c && (c.type === 'long' || c.badge === '롱폼');
}

/** 카드·헤더에 보여줄 주제 (배지와 겹치는 끝말은 뺀다) */
export function displayTopic(c) {
  const topic = String(c?.topic || '').trim();
  const badge = String(c?.badge || '').trim();
  if (!badge || topic === badge) return topic;
  if (topic.endsWith(badge)) {
    const cut = topic.slice(0, -badge.length).replace(/[ ·,-]+$/, '').trim();
    return cut || topic;
  }
  return topic;
}

/** 레퍼런스·제작에 넘길 기본 키워드 */
export function primaryKeyword(c, input) {
  const v = String(input || '').trim();
  if (v) return v;
  return (c.keywords && c.keywords[0]) || c.topic || c.name;
}

export function addChannel(data) {
  const c = {
    id: `yt-${uidLike()}`,
    name: String(data.name || '').trim().slice(0, 30) || '새 채널',
    emoji: String(data.emoji || '📺').slice(0, 4),
    badge: data.type === 'long' ? '롱폼' : data.type === 'music' ? 'BGM 롱폼' : '쇼츠',
    type: data.type || 'shorts',
    topic: String(data.topic || '').trim().slice(0, 60) || '새 주제',
    keywords: String(data.keywords || '')
      .split(/[,、]/).map((s) => s.trim()).filter(Boolean).slice(0, 6),
    tone: String(data.tone || '자연스러운 한국어').slice(0, 60),
    seconds: Number(data.seconds) || (data.type === 'long' ? 60 : 50),
    ratio: data.type === 'long' || data.type === 'music' ? '16:9' : '9:16',
    color: data.color || '#6b7cff',
    handle: String(data.handle || '').trim(),
    note: '',
    custom: true
  };
  if (!c.keywords.length) c.keywords = [c.topic];
  channels().push(c);
  save();
  return c;
}

export function updateChannel(id, patch) {
  const c = findChannel(id);
  if (!c) return null;
  Object.assign(c, patch);
  save();
  return c;
}

export function deleteChannel(id) {
  state.channels = channels().filter((c) => c.id !== id);
  if (state.channelStats) delete state.channelStats[id];
  save();
}

/** 채널 핸들·ID 저장 (@없이 넣어도 붙여준다) */
export function normalizeHandle(v) {
  const s = String(v || '').trim();
  if (!s) return '';
  if (/^https?:\/\//i.test(s) || /^UC[\w-]{20,}$/.test(s)) return s;
  return s.startsWith('@') ? s : `@${s.replace(/^@/, '')}`;
}
