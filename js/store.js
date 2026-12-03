/* 저장소: 모든 데이터는 이 브라우저의 localStorage에만 남습니다. */

const STORAGE_KEY = 'ai-office.v1';

export const FIELDS = [
  { id: 'biz', label: '본업 마케팅', emoji: '🏠', desc: '플레이스·당근·홈페이지·카카오·숨고' },
  { id: 'youtube', label: '유튜브', emoji: '📺', desc: '쇼츠·롱폼·리뷰·이슈 채널별 제작' },
  { id: 'sns', label: 'SNS', emoji: '📱', desc: '블로그·티스토리·스레드·인스타' },
  { id: 'shop', label: '상품 소싱', emoji: '🛍️', desc: '쿠팡·네이버·오늘의집·토스·알리' },
  { id: 'giveaway', label: '응모·협찬', emoji: '🎁', desc: '체험단·경품·브랜드 협찬' }
];

export function defaultPlatforms() {
  return {
    biz: [
      { id: 'bz-place', name: '네이버 스마트플레이스', desc: '새소식·리뷰 답글·대표키워드', guide: '지역명+서비스명 키워드를 자연스럽게 반복, 반말·짧은 문장, 과장·최상급 금지, 사진 3장 이상, 마지막에 예약 유도' },
      { id: 'bz-danggn', name: '당근 비즈프로필', desc: '동네 새소식·후기 답글', guide: '동네 말투(반말), 우리 지역명 노출, 가능 시간·가격 명확히, 이웃에게 말 걸 듯' },
      { id: 'bz-home', name: '홈페이지 상위노출(SEO)', desc: '검색 유입 글·메타태그·구조', guide: '대전·세종+에어컨청소 키워드, 제목 30자 이내, H2 소제목 구조, 지역명 자연 삽입, 메타 디스크립션 80~150자' },
      { id: 'bz-kakao', name: '카카오채널 · 숨고', desc: '소식·견적서 문안·프로필', guide: '짧은 안내문, 예약·상담 유도, 견적서는 항목·금액·일정을 명확히, 전문가 신뢰감 있는 문체' }
    ],
    youtube: [
      { id: 'yt-shorts-review', name: '쇼츠 리뷰·생활꿀템', desc: '제품·살림템 45~55초 리뷰', guide: '실사용 후기, 전후 비교, 구매 링크는 고정댓글에', channelId: '' },
      { id: 'yt-shorts-story', name: '감동실화 쇼츠', desc: '사연·감동 60초 스토리', guide: '1인칭 사연, 반전 결말, 자막 중심, 잔잔한 BGM', channelId: '' },
      { id: 'yt-shorts-movie', name: '영화요약 쇼츠', desc: '영화 줄거리 50~55초 요약', guide: '스포일러 경고, 핵심 갈등 3단계, 저작권 안전을 위해 스틸컷 최소화', channelId: '' },
      { id: 'yt-senior-long', name: '시니어 롱폼', desc: '8~12분 인생·추억 이야기', guide: '천천히 또박또박, 큰 자막, 광고 삽입 지점 고려, 60대 이상 시청자', channelId: '' },
      { id: 'yt-webtoon', name: '웹툰·애니 해설', desc: '작품 해설·결말 분석', guide: '스포일러 구간 표시, 인물 관계 정리, 컷별 해설', channelId: '' },
      { id: 'yt-issue30', name: '30초 이슈', desc: '오늘의 이슈 30초 브리핑', guide: '팩트만, 출처 표기, 감정 자극 최소화, 30초 엄수', channelId: '' },
      { id: 'yt-bgm', name: 'BGM·음악 채널', desc: '1시간 플레이리스트·수익화', guide: '분위기 설명, 트랙리스트, 저작권 안전 음원, 썸네일 무드', channelId: '' }
    ],
    sns: [
      { id: 'sn-blog', name: '네이버 블로그', desc: '검색 상위노출 정보+후기 글', guide: '제목 앞 키워드, 소제목 5개, 사진 10~15장 배치, #태그 15개', custom: false },
      { id: 'sn-tistory', name: '티스토리', desc: 'SEO 정보글·애드센스', guide: '검색 의도 정면 대응, H2/H3 구조, 도입 3줄 요약, 표 활용', custom: false },
      { id: 'sn-threads', name: '스레드', desc: '짧은 반말·음슴체 연속글', guide: '1~2줄 문장, 첫 줄 훅, 마지막에 질문으로 댓글 유도, 해시태그 1~2개', custom: false },
      { id: 'sn-instagram', name: '인스타그램', desc: '릴스 캡션·해시태그 20개', guide: '첫 줄 후킹, 줄바꿈으로 호흡, 저장 유도 CTA, 해시태그 20개(대형5·중형10·소형5)', custom: false }
    ],
    shop: [
      { id: 'sh-coupang', name: '쿠팡', desc: '쿠팡파트너스 제휴', guide: '쿠팡파트너스 링크, 가격·배송 강조, 구매 전환 카피' },
      { id: 'sh-naver', name: '네이버', desc: '네이버쇼핑·스마트스토어', guide: '검색 키워드 중심, 정보성 비교, 리뷰 신뢰' },
      { id: 'sh-ohou', name: '오늘의집', desc: '인테리어·살림 감성', guide: '실사용 사진 중심, 공간 연출, 감성 문체' },
      { id: 'sh-toss', name: '토스', desc: '토스 쇼핑·혜택', guide: '가격·혜택·간편결제 강조, 짧은 문장' },
      { id: 'sh-aliexpress', name: '알리익스프레스', desc: '가성비 직구', guide: '가격 메리트, 배송 기간 고지, 품질 리스크 솔직하게' }
    ],
    giveaway: [
      { id: 'gw-free', name: '무료 체험단', desc: '제품·매장 방문형 체험', guide: '지원 동기·콘텐츠 계획·일정 준수 강조' },
      { id: 'gw-prize', name: '경품 응모', desc: '이벤트·경품 당첨', guide: '짧고 진솔한 한마디, 과장 금지' },
      { id: 'gw-brand', name: '브랜드 협찬', desc: '기업 협찬·광고 제안', guide: '매체 소개·도달률·제작 역량, 공정위 문구 포함' }
    ]
  };
}

/* ---------------- 운영 중인 유튜브 채널 (10개 기본) ---------------- */
export function defaultChannels() {
  return [
    { id: 'yt-jamong', name: '유자몽만물', emoji: '🍊', badge: '쇼츠', type: 'shorts', topic: '꿀템·제휴 리뷰 쇼츠', keywords: ['생활 꿀템 추천', '가성비 살림템', '쿠팡 제휴 리뷰'], tone: '친근한 반말, 실사용 후기', seconds: 50, ratio: '9:16', color: '#ff8a3d', handle: '', note: '제품 전후 비교 → 구매 링크는 고정댓글' },
    { id: 'yt-maeum', name: '마음뭉클', emoji: '💗', badge: '쇼츠', type: 'shorts', topic: '감동 실화·역사 위인 쇼츠', keywords: ['감동 실화', '역사 위인 이야기', '눈물 나는 사연'], tone: '차분한 1인칭 낭독', seconds: 55, ratio: '9:16', color: '#e2557b', handle: '', note: '반전은 마지막 8초, 자막 중심' },
    { id: 'yt-1min', name: '1분컷시네마', emoji: '🎬', badge: '쇼츠', type: 'shorts', topic: '영화 1분 요약 쇼츠', keywords: ['영화 1분 요약', '영화 결말 해설', '명작 영화 리뷰'], tone: '속도감 있는 스포일러 경고형', seconds: 55, ratio: '9:16', color: '#4f7cff', handle: '', note: '한 영화 최대 2편, 50~55초 엄수' },
    { id: 'yt-life', name: '인생 한 페이지', emoji: '📖', badge: '롱폼', type: 'long', topic: '시니어 사연 롱폼', keywords: ['시니어 인생 이야기', '어르신 사연', '인생 회고 낭독'], tone: '천천히 또박또박, 큰 자막', seconds: 60, ratio: '16:9', color: '#b68a4a', handle: '', note: '롱폼은 8~12분, 미리보기는 60초 렌더링' },
    { id: 'yt-30sec', name: '오늘의 30초 이슈', emoji: '📰', badge: '쇼츠', type: 'shorts', topic: '시사·생활혜택 이슈 쇼츠', keywords: ['정부 지원금 신청', '생활 혜택 정보', '오늘의 시사 이슈'], tone: '팩트만, 출처 표기', seconds: 30, ratio: '9:16', color: '#2aa889', handle: '', note: '30초 엄수·출처 자막 필수' },
    { id: 'yt-webtoon', name: '웹툰극장', emoji: '📚', badge: '롱폼', type: 'long', topic: '연재 웹툰 드라마 롱폼', keywords: ['웹툰 드라마', '인기 웹툰 스토리', '웹툰 결말 해설'], tone: '이야기꾼 말투, 인물 관계 정리', seconds: 60, ratio: '16:9', color: '#8b5cf6', handle: '', note: '스포일러 구간 표시, 컷별 해설' },
    { id: 'yt-onepiece', name: '원피스극장', emoji: '🏴‍☠️', badge: '쇼츠', type: 'shorts', topic: '애니 컷편집 쇼츠', keywords: ['원피스 명장면', '애니메이션 명장면', '원피스 리뷰'], tone: '열혈 해설', seconds: 55, ratio: '9:16', color: '#f0b429', handle: '', note: '좌우 잘림 주의(레터박스), 저작권 안전 컷' },
    { id: 'yt-luxury', name: '명품실속상회', emoji: '👜', badge: '쇼츠', type: 'shorts', topic: '명품·해외직구 제휴 쇼츠', keywords: ['명품 가성비', '해외직구 명품', '명품 제휴 리뷰'], tone: '실속 비교, 과장 없이', seconds: 50, ratio: '9:16', color: '#c0953f', handle: '', note: '정품·가품 주의 문구, 제휴 고지' },
    { id: 'yt-warmnote', name: 'Warm Note Café', emoji: '☕', badge: 'BGM 롱폼', type: 'music', topic: '재즈·카페 로파이 BGM 롱폼', keywords: ['재즈 카페 음악', '로파이 공부 음악', '카페 BGM'], tone: '잔잔한 로파이·재즈', seconds: 60, ratio: '16:9', color: '#a8703c', handle: '', note: '1시간 루핑 화면, Suno 프롬프트 필수' },
    { id: 'yt-velvet', name: 'Velvet Lyric Café', emoji: '🎙️', badge: 'BGM 롱폼', type: 'music', topic: '감성 보컬 BGM 롱폼', keywords: ['감성 보컬 음악', '새벽 감성 플레이리스트', '발라드 BGM'], tone: '감성 보컬·발라드', seconds: 60, ratio: '16:9', color: '#7c5cbf', handle: '', note: '보컬 가사·분위기 중심' }
  ];
}

export const DEFAULTS = () => ({
  version: 1,
  settings: {
    mode: 'auto',            // auto | demo | live
    provider: 'auto',        // auto | gemini | openai | anthropic
    theme: 'dark',           // dark | light | auto
    keys: { gemini: '', openai: '', anthropic: '', youtube: '' },
    custom: { baseUrl: '', key: '', model: '' },
    oauth: { googleClientId: '' },
    uploadPrivacy: 'private', // private | unlisted | public (유튜브 업로드 공개 범위)
    models: {
      gemini: 'gemini-3.5-flash-lite',
      openai: 'gpt-4o-mini',
      anthropic: 'claude-sonnet-4-5'
    },
    round2: true
  },
  profile: { category: '', region: '', followers: '', link: '', bio: '' },
  bizProfile: { name: '', category: '', links: {} },
  channels: defaultChannels(),
  channelStats: {},
  platforms: defaultPlatforms(),
  platformMeta: {},
  logs: [],
  channel: null,
  tasks: {},
  giveaways: [],
  milestones: [],
  meetings: [],
  tools: {},
  aiTools: [
    { id: 'tool-kling', name: '클링 AI', kind: '영상', account: '', url: 'https://app.klingai.com/', billingUrl: 'https://app.klingai.com/global/membership', plan: '유료', freeNote: '가입 시 체험 크레딧', paidNote: '', cost: '' },
    { id: 'tool-suno', name: '수노(Suno)', kind: '음악', account: '', url: 'https://suno.com/', billingUrl: 'https://suno.com/pricing', plan: '유료', freeNote: '무료 플랜 일일 생성 한도', paidNote: '', cost: '£8.80 (Pro)' },
    { id: 'tool-vrew', name: '브루(Vrew)', kind: '편집', account: '', url: 'https://vrew.ai/', billingUrl: 'https://vrew.ai/pricing', plan: '무료', freeNote: '무료 플랜 워터마크·길이 제한', paidNote: '', cost: '' },
    { id: 'tool-typecast', name: '타입캐스트', kind: '음성', account: '', url: 'https://typecast.ai/', billingUrl: 'https://typecast.ai/pricing', plan: '무료', freeNote: '무료 월 글자수 한도', paidNote: '', cost: '' },
    { id: 'tool-capcut', name: '캡컷', kind: '편집', account: '', url: 'https://www.capcut.com/ko-kr/', billingUrl: 'https://www.capcut.com/ko-kr/pricing', plan: '무료', freeNote: '무료 편집·자동 자막 지원', paidNote: '', cost: '' },
    { id: 'tool-miricanvas', name: '미리캔버스', kind: '디자인', account: '', url: 'https://www.miricanvas.com/', billingUrl: 'https://www.miricanvas.com/pricing', plan: '무료', freeNote: '무료 템플릿 + 일부 유료', paidNote: '', cost: '' }
  ],
  team: [
    { id: 'tm-owner', name: '사장님 (최종결정권자)', role: '유료 결제·최종 방향·중요 결정 승인', status: 'wait', badge: '👑' },
    { id: 'tm-main', name: '메인 피클 (총괄)', role: '전체 일정·업무 분배·최종 검수·API 업로드·보고', status: 'wait', badge: '🧠' },
    { id: 'tm-yuna', name: '유나 피클', role: '마음뭉클 · 1분컷 · 웹툰/원피스 조립 · 주 2회 리서치', status: 'wait' },
    { id: 'tm-wan', name: '완 피클', role: '유자몽 · 인생 한 페이지 오전 · 원피스 조립 · 타입캐스트 음성', status: 'wait' },
    { id: 'tm-father', name: '아버지 피클', role: '인생 한 페이지 오전 자료 · 가전백과 티스토리 · 14:30 16곳 점검', status: 'wait' },
    { id: 'tm-mother', name: '어머니 피클', role: '오늘의 30초 이슈 · 09:10 16곳 점검 · 무료 체험단 리서치', status: 'wait' },
    { id: 'tm-inlaw-f', name: '장인어른 피클', role: '인생 한 페이지 오후 · 네이버 블로그 · 체험단 신청 · 클링 AI', status: 'wait' },
    { id: 'tm-inlaw-m', name: '장모님 피클', role: '음악 2채널 · 웹툰 천하일기 · 명품 스레드 · 수노', status: 'wait' },
    { id: 'tm-kiring', name: '키링', role: 'AI 비서 · 역할 배정 전', status: 'wait' },
    { id: 'tm-vooy', name: 'Vooy', role: 'AI 비서 · 역할 배정 전', status: 'wait' }
  ],
  keyStatus: {}
});

function isObj(v) { return v && typeof v === 'object' && !Array.isArray(v); }

function merge(base, extra) {
  if (!isObj(base)) return extra === undefined ? base : extra;
  const out = Array.isArray(base) ? base.slice() : { ...base };
  if (!isObj(extra)) return out;
  for (const k of Object.keys(extra)) {
    out[k] = isObj(base[k]) && isObj(extra[k]) ? merge(base[k], extra[k]) : extra[k];
  }
  return out;
}

export const state = DEFAULTS();

/* 신규 사용이 중단된 구버전 기본 모델(2.5 계열 flash)을 현재 모델로 올린다 */
function migrate(m) {
  if (!m.settings) m.settings = {};
  if (!m.settings.models) m.settings.models = {};
  if (!m.settings.custom) m.settings.custom = { baseUrl: '', key: '', model: '' };
  if (!m.settings.oauth || typeof m.settings.oauth !== 'object') m.settings.oauth = { googleClientId: '' };
  if (!m.settings.uploadPrivacy) m.settings.uploadPrivacy = 'private';
  // 운영 채널 목록(기본 10개) — 사용자가 추가·삭제한 목록은 그대로 둔다
  if (!Array.isArray(m.channels)) m.channels = defaultChannels();
  if (!m.channelStats || typeof m.channelStats !== 'object') m.channelStats = {};
  // 본업 마케팅 업체 정보(이 기기에만 저장) — 비어 있으면 그대로 둔다
  if (!m.bizProfile || typeof m.bizProfile !== 'object') m.bizProfile = { name: '', category: '', links: {} };
  if (!m.bizProfile.links || typeof m.bizProfile.links !== 'object') m.bizProfile.links = {};
  const gm = m.settings.models.gemini;
  if (!gm || /^gemini-2\.5-flash(-lite)?$/.test(gm)) m.settings.models.gemini = 'gemini-3.5-flash-lite';
  // 기본 제공 툴에 나중에 추가된 필드(요금제·결제 URL 등)를 채워 넣는다
  const defTools = DEFAULTS().aiTools;
  if (!Array.isArray(m.aiTools) || !m.aiTools.length) {
    m.aiTools = defTools;
  } else {
    m.aiTools = m.aiTools.map((t) => {
      const d = defTools.find((x) => x.id === t.id);
      return d ? { ...d, ...t } : t;
    });
  }
  // 예전 기본 팀원(tm-1~tm-7)을 그대로 쓰던 경우에만 지휘 체계 판으로 교체 (사용자가 고친 팀은 유지)
  const oldIds = ['tm-1', 'tm-2', 'tm-3', 'tm-4', 'tm-5', 'tm-6', 'tm-7'];
  if (!Array.isArray(m.team) || !m.team.length || m.team.every((t) => oldIds.includes(t && t.id))) {
    m.team = DEFAULTS().team;
  }
  return m;
}

export function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return state;
    const parsed = JSON.parse(raw);
    const merged = migrate(merge(DEFAULTS(), parsed));
    Object.keys(state).forEach((k) => { delete state[k]; });
    Object.assign(state, merged);
  } catch (e) {
    console.warn('저장된 데이터를 읽지 못했습니다:', e);
  }
  return state;
}

let saveTimer = null;
export function save() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (e) {
      console.error('저장 실패', e);
      if (String(e).includes('Quota')) alert('브라우저 저장 공간이 가득 찼습니다. 설정실에서 데이터를 정리해 주세요.');
    }
  }, 120);
}

export function saveNow() {
  clearTimeout(saveTimer);
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (e) { console.error(e); }
}

export function exportJson() {
  return JSON.stringify(state, null, 2);
}

export function importJson(text) {
  const parsed = JSON.parse(text);
  if (!isObj(parsed)) throw new Error('JSON 객체가 아닙니다.');
  const merged = migrate(merge(DEFAULTS(), parsed));
  Object.keys(state).forEach((k) => { delete state[k]; });
  Object.assign(state, merged);
  saveNow();
}

export function wipe() {
  localStorage.removeItem(STORAGE_KEY);
  const fresh = DEFAULTS();
  Object.keys(state).forEach((k) => { delete state[k]; });
  Object.assign(state, fresh);
  saveNow();
}

/* ---------- API 키 ---------- */
export function getKey(name) {
  if (name === 'custom') return String(state.settings.custom?.key || '').trim();
  return (state.settings.keys[name] || '').trim();
}
export function setKey(name, value) {
  state.settings.keys[name] = String(value || '').trim();
  save();
}
export function hasAiKey(p) {
  if (p) return !!getKey(p);
  return ['gemini', 'openai', 'anthropic'].some((x) => !!getKey(x));
}
export function hasYtKey() { return !!getKey('youtube'); }

/* ---------- 플랫폼(분야별 세부 채널) ---------- */
export function platformsOf(field) {
  if (!state.platforms || !Array.isArray(state.platforms[field])) state.platforms[field] = [];
  return state.platforms[field];
}

export function findPlatform(field, id) {
  return platformsOf(field).find((p) => p.id === id) || null;
}

export function addPlatform(field, data) {
  const p = {
    id: `c-${uidLike()}`,
    name: String(data.name || '').trim().slice(0, 30) || '새 플랫폼',
    desc: String(data.desc || '').trim().slice(0, 60),
    guide: String(data.guide || '').trim().slice(0, 200),
    channelId: String(data.channelId || '').trim(),
    custom: true
  };
  platformsOf(field).push(p);
  save();
  return p;
}

export function updatePlatform(field, id, patch) {
  const p = findPlatform(field, id);
  if (!p) return null;
  Object.assign(p, patch);
  save();
  return p;
}

export function deletePlatform(field, id) {
  const list = platformsOf(field);
  const i = list.findIndex((p) => p.id === id);
  if (i >= 0) list.splice(i, 1);
  delete state.platformMeta[id];
  save();
}

export function resetPlatforms(field) {
  state.platforms[field] = defaultPlatforms()[field];
  save();
}

export function platformMeta(id) {
  if (!state.platformMeta[id]) state.platformMeta[id] = { memo: '', done: {}, updatedAt: null };
  const m = state.platformMeta[id];
  if (!m.done) m.done = {};
  return m;
}

function uidLike() {
  return Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
}

/* ---------- 생성 기록 ---------- */
export function addLog(entry) {
  state.logs.unshift({ id: uidLike(), ts: Date.now(), ...entry });
  if (state.logs.length > 300) state.logs.length = 300;
  save();
}

export function logsOf(pid, limit = 8) {
  return (state.logs || []).filter((l) => l.pid === pid).slice(0, limit);
}
