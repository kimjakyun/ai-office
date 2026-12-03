/* 업로드 — 유튜브(구글 OAuth 있으면 실제 업로드, 없으면 스튜디오 안내)
   인스타·틱톡·네이버 클립은 정적 웹앱에서 자동 게시가 불가능하므로
   '파일 저장 + 캡션 복사 + 업로드 페이지 열기'로 정직하게 안내합니다. */
import { state, save } from './store.js';

const GIS_SRC = 'https://accounts.google.com/gsi/client';
const SCOPE = 'https://www.googleapis.com/auth/youtube.upload';

export function oauthClientId() {
  return String(state.settings?.oauth?.googleClientId || '').trim();
}

function loadGis() {
  if (window.google?.accounts?.oauth2) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = document.querySelector(`script[src="${GIS_SRC}"]`);
    if (existing) {
      existing.addEventListener('load', () => resolve());
      existing.addEventListener('error', () => reject(new Error('구글 로그인 스크립트를 불러오지 못했습니다.')));
      return;
    }
    const s = document.createElement('script');
    s.src = GIS_SRC;
    s.async = true;
    s.defer = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('구글 로그인 스크립트를 불러오지 못했습니다. 광고 차단·인터넷 연결을 확인하세요.'));
    document.head.appendChild(s);
  });
}

/** 구글 로그인 → YouTube 업로드 권한 토큰 (브라우저에서만, 서버 없음) */
export async function getUploadToken() {
  const clientId = oauthClientId();
  if (!clientId) throw new Error('AI 연결실에 Google OAuth 클라이언트 ID가 없습니다.');
  await loadGis();
  return new Promise((resolve, reject) => {
    let settled = false;
    const done = (v) => { if (!settled) { settled = true; resolve(v); } };
    const fail = (e) => { if (!settled) { settled = true; reject(e); } };
    try {
      const client = window.google.accounts.oauth2.initTokenClient({
        client_id: clientId,
        scope: SCOPE,
        callback: (resp) => {
          if (resp?.access_token) done(resp.access_token);
          else fail(new Error(resp?.error_description || resp?.error || '구글 로그인이 취소되었습니다.'));
        },
        error_callback: (err) => {
          fail(new Error(err?.message || '구글 로그인 창이 닫혔습니다. 다시 시도해 주세요.'));
        }
      });
      client.requestAccessToken({ prompt: '' });
    } catch (e) {
      fail(e);
    }
  });
}

/** 실제 업로드 (resumable). 성공해야만 성공으로 표시합니다. */
export async function uploadToYouTube({ blob, title, description, tags, privacy = 'private', onStatus }) {
  const token = await getUploadToken();
  if (onStatus) onStatus('유튜브 업로드 세션을 여는 중…');
  const initRes = await fetch('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json; charset=UTF-8',
      'X-Upload-Content-Type': blob.type || 'video/webm',
      'X-Upload-Content-Length': String(blob.size)
    },
    body: JSON.stringify({
      snippet: {
        title: String(title || '').slice(0, 100),
        description: String(description || '').slice(0, 5000),
        tags: (tags || []).map((t) => String(t).replace(/^#/, '')).slice(0, 30),
        categoryId: '22'
      },
      status: { privacyStatus: privacy, selfDeclaredMadeForKids: false }
    })
  });
  if (!initRes.ok) {
    let msg = '';
    try { const j = await initRes.json(); msg = j?.error?.message || ''; } catch (_) { /* noop */ }
    throw new Error(uploadErrorText(initRes.status, msg));
  }
  const location = initRes.headers.get('Location');
  if (!location) throw new Error('업로드 주소를 받지 못했습니다. 다시 시도해 주세요.');

  if (onStatus) onStatus('영상 파일을 올리는 중…');
  const videoId = await new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('PUT', location, true);
    xhr.setRequestHeader('Content-Type', blob.type || 'video/webm');
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onStatus) onStatus(`영상 파일을 올리는 중… ${Math.round((e.loaded / e.total) * 100)}%`);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try { resolve(JSON.parse(xhr.responseText)?.id || ''); } catch (_) { resolve(''); }
      } else {
        let msg = '';
        try { msg = JSON.parse(xhr.responseText)?.error?.message || ''; } catch (_) { /* noop */ }
        reject(new Error(uploadErrorText(xhr.status, msg)));
      }
    };
    xhr.onerror = () => reject(new Error('업로드 중 연결이 끊겼습니다. 잠시 후 다시 시도해 주세요.'));
    xhr.send(blob);
  });
  if (!videoId) throw new Error('업로드는 접수됐지만 영상 ID를 받지 못했습니다. 스튜디오에서 확인해 주세요.');
  return { videoId, url: `https://youtu.be/${videoId}`, privacy };
}

function uploadErrorText(status, msg) {
  const m = String(msg || '');
  if (status === 401) return '구글 로그인이 만료되었습니다. 다시 로그인해 주세요.';
  if (status === 403) {
    if (/quota/i.test(m)) return 'YouTube API 할당량이 부족합니다. 업로드 1건에 약 1,600 units를 씁니다. 내일 다시 시도하거나 스튜디오에서 직접 올려 주세요.';
    if (/scope|permission|forbidden/i.test(m)) return '업로드 권한이 없습니다. OAuth 동의 화면에서 YouTube 업로드 권한을 허용했는지 확인해 주세요.';
    return `업로드가 거부되었습니다(403). ${m.slice(0, 160)}`;
  }
  if (status === 400) return `업로드 요청이 거부되었습니다(400). ${m.slice(0, 160)}`;
  return `업로드 실패(${status}). ${m.slice(0, 160)}`;
}

/* ---------------- 플랫폼별 캡션 ---------------- */
export function normTags(list, withHash = true) {
  return (Array.isArray(list) ? list : [])
    .map((t) => String(t || '').trim().replace(/^#/, '').replace(/\s+/g, ''))
    .filter(Boolean)
    .map((t) => (withHash ? `#${t}` : t));
}

export function buildCaptions(content, channel) {
  const title = content?.title || content?.title3?.[0] || '새 영상';
  const tags = normTags(content?.tags || [], true);
  const tagLine = tags.slice(0, 10).join(' ');
  const desc = content?.description || '';
  const hook = content?.hookLine || (content?.scenes?.[0]?.narration || '');
  const igTags = normTags([...(content?.tags || []), '#릴스', '#추천', '#일상', '#영상', '#팔로우', '#좋아요', '#데일리', '#커피타임', '#힐링', '#오늘의영상'], true).slice(0, 20);
  return {
    youtube: {
      title,
      description: `${desc}\n\n${tagLine}`.trim(),
      tags: normTags(content?.tags || [], false)
    },
    instagram: {
      caption: `${hook ? hook + '\n\n' : ''}${title}\n\n${desc.split('\n')[0]}\n\n${igTags.join(' ')}`,
      hashtags: igTags.join(' ')
    },
    tiktok: {
      caption: `${title} ${tags.slice(0, 6).join(' ')}`,
      hashtags: tags.slice(0, 6).join(' ')
    },
    naverClip: {
      title,
      description: `${desc}\n\n${tagLine}`.trim(),
      tags: normTags(content?.tags || [], false)
    }
  };
}

export const PLATFORM_LINKS = {
  youtubeStudio: (channelId) => (channelId
    ? `https://studio.youtube.com/channel/${encodeURIComponent(channelId)}/videos/upload`
    : 'https://studio.youtube.com/'),
  instagram: 'https://www.instagram.com/',
  tiktok: 'https://www.tiktok.com/tiktokstudio/upload',
  naverClip: 'https://clipcreators.naver.com/web',
  publer: 'https://publer.com/'
};

export function saveUploadRecord(rec) {
  if (!state.uploads) state.uploads = [];
  state.uploads.unshift({ id: `up-${Date.now().toString(36)}`, ts: Date.now(), ...rec });
  if (state.uploads.length > 100) state.uploads.length = 100;
  save();
}

export function lastUploads(limit = 5) {
  return (state.uploads || []).slice(0, limit);
}
