/* YouTube Data API v3 — 브라우저에서 키로 직접 조회 */
import { getKey } from './store.js';

const API = 'https://www.googleapis.com/youtube/v3/';

export function ytReady() { return !!getKey('youtube'); }

function ytError(status, msg) {
  const m = String(msg || '');
  if (/quota/i.test(m)) return new Error('YouTube API 일일 할당량을 초과했습니다. 내일 초기화되거나 다른 키를 넣어 주세요. (검색 1회 ≈ 100 units)');
  if (status === 400 && /API key not valid|invalid/i.test(m)) return new Error('YouTube API 키가 올바르지 않습니다.');
  if (status === 403) return new Error(m || 'YouTube API 권한이 없습니다. Google Cloud에서 YouTube Data API v3가 사용 설정됐는지 확인해 주세요.');
  return new Error(m || `YouTube API 오류(${status})`);
}

async function ytGet(path, params) {
  const key = getKey('youtube');
  if (!key) throw new Error('YouTube Data API 키가 없습니다. [설정실]에서 키를 먼저 넣어 주세요.');
  const url = new URL(API + path);
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v);
  });
  url.searchParams.set('key', key);
  let res;
  try {
    res = await fetch(url.toString());
  } catch (e) {
    throw new Error('YouTube API에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요.');
  }
  if (!res.ok) {
    let msg = '';
    try { const j = await res.json(); msg = j?.error?.message || ''; } catch (_) { /* noop */ }
    throw ytError(res.status, msg);
  }
  return res.json();
}

export function parseChannelKey(input) {
  const raw = String(input || '').trim();
  if (!raw) return null;
  if (/^UC[\w-]{20,}$/.test(raw)) return { id: raw };
  if (raw.startsWith('@')) return { handle: raw };
  try {
    if (/^https?:\/\//i.test(raw)) {
      const u = new URL(raw);
      const parts = u.pathname.split('/').filter(Boolean);
      if (parts[0] === 'channel' && parts[1]) return { id: parts[1] };
      if (parts[0] && parts[0].startsWith('@')) return { handle: parts[0] };
      if ((parts[0] === 'c' || parts[0] === 'user') && parts[1]) return { handle: '@' + parts[1] };
      if (parts[0]) return { handle: '@' + parts[0] };
      return null;
    }
  } catch (_) { /* noop */ }
  return { handle: '@' + raw.replace(/^@/, '') };
}

export async function getChannel(input) {
  const k = parseChannelKey(input);
  if (!k) throw new Error('채널 @핸들 또는 UC… ID를 입력해 주세요.');
  const params = { part: 'snippet,statistics,contentDetails', maxResults: 1 };
  if (k.id) params.id = k.id; else params.forHandle = k.handle;
  const data = await ytGet('channels', params);
  const ch = data?.items?.[0];
  if (!ch) throw new Error('채널을 찾지 못했습니다. @핸들 철자나 채널 ID를 확인해 주세요.');
  const s = ch.statistics || {};
  return {
    id: ch.id,
    title: ch.snippet?.title || '',
    handle: ch.snippet?.customUrl || k.handle || '',
    thumbnail: ch.snippet?.thumbnails?.medium?.url || ch.snippet?.thumbnails?.default?.url || '',
    desc: ch.snippet?.description || '',
    subs: Number(s.subscriberCount || 0),
    hiddenSubs: !!s.hiddenSubscriberCount,
    views: Number(s.viewCount || 0),
    videoCount: Number(s.videoCount || 0),
    uploads: ch.contentDetails?.relatedPlaylists?.uploads || '',
    fetchedAt: new Date().toISOString()
  };
}

export async function getRecentVideos(uploadsPlaylist, max = 5) {
  if (!uploadsPlaylist) return [];
  const pl = await ytGet('playlistItems', { part: 'contentDetails', playlistId: uploadsPlaylist, maxResults: Math.min(10, max) });
  const ids = (pl.items || []).map((i) => i.contentDetails?.videoId).filter(Boolean);
  if (!ids.length) return [];
  const vids = await ytGet('videos', { part: 'snippet,statistics,contentDetails', id: ids.join(',') });
  const order = new Map(ids.map((id, i) => [id, i]));
  return (vids.items || [])
    .sort((a, b) => order.get(a.id) - order.get(b.id))
    .slice(0, max)
    .map((v) => ({
      id: v.id,
      title: v.snippet?.title || '',
      publishedAt: v.snippet?.publishedAt || '',
      thumb: v.snippet?.thumbnails?.medium?.url || '',
      views: Number(v.statistics?.viewCount || 0),
      likes: Number(v.statistics?.likeCount || 0),
      comments: Number(v.statistics?.commentCount || 0),
      duration: v.contentDetails?.duration || ''
    }));
}

/** 키워드로 최근 급상승/고조회 영상 조회 */
export async function searchTrending(query, { days = 45, max = 8, order = 'viewCount' } = {}) {
  const q = String(query || '').trim();
  if (!q) throw new Error('검색어가 비어 있습니다.');
  const after = new Date(Date.now() - days * 86400000).toISOString();
  const data = await ytGet('search', {
    part: 'snippet',
    type: 'video',
    q,
    order,
    maxResults: max,
    regionCode: 'KR',
    relevanceLanguage: 'ko',
    publishedAfter: after,
    videoDuration: 'any'
  });
  const items = (data.items || []).filter((i) => i.id?.videoId);
  if (!items.length) return [];
  const ids = items.map((i) => i.id.videoId);
  const vids = await ytGet('videos', { part: 'statistics,snippet,contentDetails', id: ids.join(',') });
  const statMap = new Map((vids.items || []).map((v) => [v.id, v]));
  return items.map((i) => {
    const v = statMap.get(i.id.videoId) || {};
    return {
      id: i.id.videoId,
      title: i.snippet?.title || v.snippet?.title || '',
      channel: i.snippet?.channelTitle || '',
      channelId: i.snippet?.channelId || '',
      publishedAt: i.snippet?.publishedAt || '',
      thumb: v.snippet?.thumbnails?.medium?.url || i.snippet?.thumbnails?.medium?.url || '',
      views: Number(v.statistics?.viewCount || 0),
      likes: Number(v.statistics?.likeCount || 0),
      duration: v.contentDetails?.duration || ''
    };
  }).sort((a, b) => b.views - a.views);
}

export function durationText(iso) {
  const m = /^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso || '');
  if (!m) return '';
  const [h, mi, s] = [Number(m[2] || 0), Number(m[3] || 0), Number(m[4] || 0)];
  const total = h * 3600 + mi * 60 + s;
  if (total >= 3600) return `${h}:${String(mi).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${mi}:${String(s).padStart(2, '0')}`;
}

/** 영상 댓글 목록 (commentThreads.list) */
export async function getComments(videoId, max = 10) {
  if (!videoId) return [];
  const data = await ytGet('commentThreads', {
    part: 'snippet',
    videoId,
    maxResults: Math.min(20, max),
    order: 'relevance',
    textFormat: 'plainText'
  });
  return (data.items || []).map((t) => {
    const c = t.snippet?.topLevelComment?.snippet || {};
    return {
      id: t.id,
      author: c.authorDisplayName || '',
      authorImg: c.authorProfileImageUrl || '',
      text: c.textDisplay || c.textOriginal || '',
      likes: Number(c.likeCount || 0),
      publishedAt: c.publishedAt || '',
      videoId
    };
  });
}

export const videoUrl = (id) => `https://youtu.be/${id}`;
export const studioVideoUrl = (id) => `https://studio.youtube.com/video/${id}/comments`;
