/* 유튜브 — 운영 중인 채널 목록 + 채널 워크스페이스(레퍼런스 → 제작 → 업로드) */
import { state, getKey, save, addLog, logsOf } from './store.js';
import {
  $, $$, esc, toast, copyText, compact, fmtNum, relDate, errorNotice, uid
} from './ui.js';
import { askJson, resolveMode } from './providers.js';
import { ytReady, searchTrending, durationText, videoUrl } from './youtube.js';
import { channels, findChannel, addChannel, updateChannel, deleteChannel, isMusicChannel, isLongChannel, primaryKeyword, normalizeHandle, displayTopic } from './channels.js';
import { demoChannelRef, demoChannelContent } from './channel-demo.js';
import { renderChannelVideo, videoFileName, videoSupport } from './video.js';
import {
  buildCaptions, oauthClientId, uploadToYouTube, saveUploadRecord, lastUploads, PLATFORM_LINKS, normTags
} from './upload.js';

const cache = new Map();      // channelId -> { ref, content, video }
let activeId = null;
let rendering = false;
let stopSignal = null;
let uploading = false;

function cacheOf(id) {
  if (!cache.has(id)) cache.set(id, { ref: null, content: null, video: null, kw: '' });
  return cache.get(id);
}

export function initYoutube() {
  const list = $('#ytChannelList');
  if (!list) return;
  renderChannelList();
  bindAddForm();
  document.addEventListener('mode:changed', () => {
    if (activeId) refreshBadges();
  });
}

/* ================= 채널 목록 ================= */
export function showYoutube() {
  activeId = null;
  const page = $('#view-youtube');
  if (!page) return;
  renderChannelList();
  const form = $('#ytAddForm');
  if (form) form.classList.remove('show');
}

function renderChannelList() {
  const box = $('#ytChannelList');
  if (!box) return;
  const list = channels();
  const countEl = $('#ytChannelCount');
  if (countEl) countEl.textContent = `${list.length}개`;
  box.innerHTML = list.map((c) => {
    const logs = logsOf(c.id, 1);
    const stat = state.channelStats?.[c.id];
    return `<button class="chcard" type="button" data-ch="${esc(c.id)}">
      <span class="ch-em" style="background:color-mix(in srgb, ${esc(c.color || '#6b7cff')} 26%, transparent)">${c.emoji || '📺'}</span>
      <span class="ch-main">
        <b>${esc(c.name)}</b>
        <small>${esc(displayTopic(c))}</small>
        <span class="ch-tags">
          <span class="tag">${esc(c.badge || '쇼츠')}</span>
          ${c.handle ? '<span class="tag badge-live">@연동</span>' : '<span class="tag">@핸들 미등록</span>'}
          ${stat ? `<span class="tag badge-info">구독 ${compact(stat.subs)}</span>` : ''}
          ${logs[0] ? `<span class="tiny muted">${esc(logs[0].action)} · ${relDate(logs[0].ts)}</span>` : ''}
        </span>
      </span>
      <span class="pgo">›</span>
    </button>`;
  }).join('') || '<div class="empty"><span class="big">📺</span>채널이 없습니다. ＋ 새 채널 추가로 만드세요.</div>';

  $$('[data-ch]', box).forEach((b) => b.addEventListener('click', () => {
    location.hash = `#channel/${b.dataset.ch}`;
  }));
}

function bindAddForm() {
  const toggle = $('#ytAddToggle');
  const form = $('#ytAddForm');
  const saveBtn = $('#ytAddSave');
  if (!toggle || !form) return;
  toggle.addEventListener('click', () => {
    form.classList.toggle('show');
    if (form.classList.contains('show')) form.querySelector('[name="ytName"]')?.focus();
  });
  $('#ytAddCancel')?.addEventListener('click', () => form.classList.remove('show'));
  saveBtn?.addEventListener('click', () => {
    const name = form.querySelector('[name="ytName"]')?.value.trim();
    if (!name) { toast('채널 이름을 입력해 주세요'); return; }
    const c = addChannel({
      name,
      emoji: form.querySelector('[name="ytEmoji"]')?.value.trim() || '📺',
      type: form.querySelector('[name="ytKind"]')?.value || 'shorts',
      topic: form.querySelector('[name="ytTopic"]')?.value.trim() || '새 주제',
      keywords: form.querySelector('[name="ytKeywords"]')?.value.trim() || '',
      handle: normalizeHandle(form.querySelector('[name="ytHandle"]')?.value)
    });
    form.querySelectorAll('input').forEach((i) => { i.value = ''; });
    form.classList.remove('show');
    renderChannelList();
    toast(`“${c.name}” 채널을 추가했습니다`);
    location.hash = `#channel/${c.id}`;
  });
}

/* ================= 채널 워크스페이스 ================= */
export function showChannel(id) {
  const c = findChannel(id);
  if (!c) { location.hash = '#youtube'; return; }
  activeId = id;
  const root = $('#channelRoot');
  if (!root) return;
  const st = cacheOf(id);
  const clientId = oauthClientId();
  const support = videoSupport();

  root.innerHTML = `
    <div class="workbar">
      <button class="back" id="chBack" type="button">← 채널 목록</button>
      <div class="crumb">${c.emoji} 유튜브 · <b>${esc(c.name)}</b></div>
    </div>

    <div class="card ch-hero">
      <div class="workhead">
        <div class="ic" style="background:color-mix(in srgb, ${esc(c.color)} 28%, transparent)">${c.emoji || '📺'}</div>
        <div style="min-width:0">
          <h2>${esc(c.name)}</h2>
          <div class="sub">${esc(displayTopic(c))} · ${esc(c.badge || '쇼츠')} · ${c.ratio === '16:9' ? '가로 16:9' : '세로 9:16'} · 약 ${Number(c.seconds) || 50}초${isMusicChannel(c) ? ' (BGM)' : isLongChannel(c) ? ' (롱폼)' : ''}</div>
        </div>
        <div class="tools">
          <button class="mini-ic" id="chEdit" title="채널 정보 수정" type="button">✏️</button>
        </div>
      </div>
      <div class="renamebox" id="chEditBox">
        <input type="text" id="chName" value="${esc(c.name)}" aria-label="채널 이름">
        <input type="text" id="chTopic" value="${esc(c.topic)}" aria-label="주제">
        <input type="text" id="chHandle" value="${esc(c.handle || '')}" aria-label="채널 핸들" placeholder="@핸들 또는 UC… ID">
        <button class="btn btn-sm btn-primary" id="chSave" type="button">저장</button>
        <button class="btn btn-sm btn-ghost" id="chCancel" type="button">취소</button>
        ${c.custom ? '<button class="btn btn-sm btn-ghost" id="chDelete" type="button" style="color:var(--bad)">채널 삭제</button>' : ''}
      </div>
      <div class="row tight mt10">
        <span class="tag ${ytReady() ? 'badge-live' : ''}">${ytReady() ? 'YouTube API 연결됨' : 'YouTube API 키 없음'}</span>
        <span class="tag ${resolveMode() === 'live' ? 'badge-live' : 'badge-demo'}">${resolveMode() === 'live' ? '실전 AI' : '데모 AI'}</span>
        <span class="tag">${c.handle ? `채널 ${esc(c.handle)}` : '채널 @핸들 미등록'}</span>
        <span class="spacer"></span>
        <button class="chip" data-jump="stepRef" type="button">① 레퍼런스</button>
        <button class="chip" data-jump="stepMake" type="button">② 제작</button>
        <button class="chip" data-jump="stepUp" type="button">③ 업로드</button>
      </div>
    </div>

    <!-- ① 레퍼런스 -->
    <div class="card" id="stepRef">
      <div class="card-head">
        <div class="ic">🔍</div>
        <div><h3>① 잘되는 채널 레퍼런스</h3><div class="desc">이 채널 주제로 지금 잘되는 영상을 찾아 후킹·구성·제목 공식을 뽑습니다</div></div>
        <div class="right"><span class="tag ${ytReady() ? 'badge-live' : 'badge-demo'}">${ytReady() ? '실데이터' : '데모 샘플'}</span></div>
      </div>
      <div class="field">
        <label for="refKw">검색 키워드 (채널 주제 기본값)</label>
        <input type="text" id="refKw" value="${esc(st.kw || primaryKeyword(c))}" placeholder="예: ${esc(c.keywords?.[0] || '주제 키워드')}">
      </div>
      <div class="row">
        <button class="btn btn-primary" id="runRef" type="button">🔍 잘되는 채널 찾기</button>
        <span class="tiny muted">${ytReady() ? 'YouTube Data API search.list · 최근 90일 · 조회수순' : '키를 넣으면 실제 조회수 데이터로 바뀝니다'}</span>
      </div>
      <div class="loader" id="refLoader"><span class="spin"></span><span id="refLoaderText">잘되는 영상을 찾는 중…</span></div>
      <div class="result ${st.ref ? 'show' : ''}" id="refResult">${st.ref ? refHtml(st.ref, c) : ''}</div>
    </div>

    <!-- ② 제작 -->
    <div class="card" id="stepMake">
      <div class="card-head">
        <div class="ic">🎬</div>
        <div><h3>② 제작 — 대본부터 영상 파일까지</h3><div class="desc">버튼 한 번: 대본·장면표·제목·설명·태그 → 실제 영상 렌더링(미리보기·다운로드)</div></div>
        <div class="right"><span class="tag badge-info">${support.ok ? '영상 렌더 가능' : '녹화 미지원'}</span></div>
      </div>
      <div class="field">
        <label for="makeTopic">이번 영상 주제 (비우면 레퍼런스/채널 주제 사용)</label>
        <input type="text" id="makeTopic" value="${esc(st.topic || '')}" placeholder="예: ${esc(c.keywords?.[1] || c.topic)}">
      </div>
      <div class="row">
        <button class="btn btn-primary" id="runMake" type="button">🎬 제작 — 대본 + 영상</button>
        <button class="btn" id="makeToUpload" type="button" title="업로드 단계로 이동">🚀 업로드</button>
        <button class="btn btn-sm" id="stopMake" type="button" hidden>■ 렌더링 중지</button>
        <span class="tiny muted" id="makeState">${support.ok ? (isLongChannel(c) || isMusicChannel(c) ? '롱폼은 최대 90초 미리보기로 렌더링됩니다' : '') : '이 브라우저는 MediaRecorder를 지원하지 않아 대본만 만들 수 있습니다.'}</span>
      </div>
      <div class="renderbar" id="renderBar" hidden><div class="fill" id="renderFill"></div></div>
      <div class="tiny muted" id="renderTxt" hidden></div>
      <div class="loader" id="makeLoader"><span class="spin"></span><span id="makeLoaderText">대본을 쓰는 중…</span></div>
      <div id="makeResult">${st.content ? contentHtml(st.content, c) : ''}</div>
      <div id="videoBox">${st.video ? videoHtml(st.video, c, st.content) : ''}</div>
      <div class="hr"></div>
      <div class="tiny muted mb10">고화질 AI 영상·음성이 필요하면 여기서 바로 이어서 만드세요. 위 대본·장면 프롬프트는 복사해서 붙여넣으면 됩니다.</div>
      <div class="row tight">
        <a class="btn btn-sm" href="https://typecast.ai/" target="_blank" rel="noopener">🎙️ 타입캐스트 음성 ↗</a>
        <a class="btn btn-sm" href="https://app.klingai.com/" target="_blank" rel="noopener">🎥 클링 영상 ↗</a>
        <a class="btn btn-sm" href="https://suno.com/create" target="_blank" rel="noopener">🎵 수노 BGM ↗</a>
        <a class="btn btn-sm" href="https://www.capcut.com/ko-kr/" target="_blank" rel="noopener">✂️ 캡컷 편집 ↗</a>
      </div>
    </div>

    <!-- ③ 업로드 -->
    <div class="card" id="stepUp">
      <div class="card-head">
        <div class="ic">🚀</div>
        <div><h3>③ 멀티 플랫폼 업로드</h3><div class="desc">유튜브는 OAuth 설정 시 앱에서 바로(비공개) 업로드 · 인스타·틱톡·클립은 파일 저장 + 캡션 복사 + 업로드 창</div></div>
      </div>
      <div id="upBody">${uploadHtml(c, st, clientId)}</div>
    </div>`;

  wireWorkspace(c, st);
  renderChannelList();
}

function wireWorkspace(c, st) {
  $('#chBack')?.addEventListener('click', () => { location.hash = '#youtube'; });
  $('#chEdit')?.addEventListener('click', () => $('#chEditBox')?.classList.toggle('show'));
  $('#chCancel')?.addEventListener('click', () => $('#chEditBox')?.classList.remove('show'));
  $('#chSave')?.addEventListener('click', () => {
    const name = $('#chName')?.value.trim();
    if (!name) { toast('채널 이름을 입력해 주세요'); return; }
    updateChannel(c.id, {
      name,
      topic: $('#chTopic')?.value.trim().slice(0, 60) || c.topic,
      handle: normalizeHandle($('#chHandle')?.value)
    });
    toast('채널 정보를 저장했습니다');
    showChannel(c.id);
  });

  $$('[data-jump]').forEach((b) => b.addEventListener('click', () => {
    document.getElementById(b.dataset.jump)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }));

  $('#makeToUpload')?.addEventListener('click', () => {
    document.getElementById('stepUp')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    toast('③ 업로드에서 플랫폼을 고르세요');
  });
  $('#chDelete')?.addEventListener('click', () => {
    if (!confirm(`"${c.name}" 채널을 목록에서 삭제할까요?`)) return;
    deleteChannel(c.id);
    toast('채널을 삭제했습니다');
    location.hash = '#youtube';
  });
  $('#runRef')?.addEventListener('click', () => runReference(c));
  $('#runMake')?.addEventListener('click', () => runMake(c));
  $('#stopMake')?.addEventListener('click', () => {
    if (stopSignal) { stopSignal.stopped = true; toast('렌더링을 멈추고 지금까지 만든 영상을 저장합니다'); }
  });

  wireResultCopy();
  wireUpload(c, st);
}

/* ================= ① 레퍼런스 ================= */
async function runReference(c) {
  const st = cacheOf(c.id);
  const kw = ($('#refKw')?.value || '').trim() || primaryKeyword(c);
  st.kw = kw;
  const loader = $('#refLoader');
  const res = $('#refResult');
  const btn = $('#runRef');
  if (btn) btn.disabled = true;
  if (loader) loader.classList.add('show');
  if (res) { res.classList.remove('show'); res.innerHTML = ''; }

  try {
    let videos = [];
    let real = false;
    let dataNote = '';
    if (ytReady()) {
      try {
        videos = await searchTrending(kw, { days: 90, max: 8 });
        real = true;
      } catch (e) {
        dataNote = `YouTube 조회 실패: ${e.message}`;
      }
    }
    const prompt = `[채널] ${c.name} — ${c.topic} / ${c.tone || '한국어'}
[형식] ${isMusicChannel(c) ? 'BGM 롱폼(가로 16:9, 1시간 루핑)' : isLongChannel(c) ? '롱폼(가로 16:9, 8~12분)' : '쇼츠(세로 9:16, 45~55초)'}
[검색 키워드] ${kw}
${videos.length ? `[실제 고조회 영상 — 최근 90일 한국, 조회수순]\n${videos.map((v, i) => `${i + 1}. ${v.title} / ${v.channel} / ${fmtNum(v.views)}회 / ${durationText(v.duration) || '길이 미확인'}`).join('\n')}` : '[실제 데이터 없음 — 일반 지식 기준으로 분석]'}
[요청] 이 채널에 바로 적용할 벤치마킹 포인트. ① 잘되는 채널·영상의 공통 공식 ② 제목 공식(실제 예시 문장) ③ 0~2초 후킹 방식 ④ 구성·길이·컷 수 ⑤ 썸네일 문구 ⑥ 따라할 것/피할 것 ⑦ 다음 영상 주제 3개.
[조건] 데이터에 없는 채널명을 지어내지 말 것. "꾸준히 하세요" 같은 일반론 금지. 바로 쓸 수 있는 문장으로.
[스키마] {"summary":"2문장 진단","points":[{"label":"항목","detail":"내용"}],"titleFormulas":[{"formula":"공식","example":"예시 문장"}],"hooks":["후킹 방식"],"format":{"length":"길이","cuts":"컷 수","thumbnail":"썸네일 문구"},"dos":["따라할 것"],"donts":["피할 것"],"nextTopics":["주제1","주제2","주제3"]}`;

    const demo = () => {
      const d = demoChannelRef(c, kw);
      return {
        summary: d.summary,
        points: d.channels.map((ch) => ({ label: ch.name, detail: `왜 통함: ${ch.why}\n제목 공식: ${ch.titleFormula}\n첫 문장: ${ch.hook}\n구성: ${ch.format}\n베낄 점: ${ch.copy}` })),
        titleFormulas: d.titleFormulas,
        hooks: d.hooks,
        format: { length: isLongChannel(c) ? '8~12분' : isMusicChannel(c) ? '1시간' : '45~55초', cuts: isLongChannel(c) ? '8~12 챕터' : '6~8컷', thumbnail: d.thumbnail || d.videos[0].title.slice(0, 14) },
        dos: d.dos,
        donts: d.donts,
        nextTopics: d.nextTopics
      };
    };
    const { data, mode } = await askJson({ system: `너는 유튜브 채널 "${c.name}"의 콘텐츠 전략가다. 실제 데이터를 근거로 바로 실행할 수 있는 한국어로 답한다.`, prompt, maxTokens: 2400, demo });

    st.ref = { data, videos, real, mode, note: dataNote, kw, at: Date.now() };
    if (res) { res.innerHTML = refHtml(st.ref, c); res.classList.add('show'); }
    wireResultCopy();
    addLog({ field: 'youtube', pid: c.id, platformName: c.name, action: '레퍼런스', title: data.summary || kw, text: (data.points || []).map((p) => `${p.label}: ${p.detail}`).join('\n') });
    renderChannelList();
  } catch (e) {
    if (res) { res.innerHTML = errorNotice(e.message); res.classList.add('show'); }
  } finally {
    if (btn) btn.disabled = false;
    if (loader) loader.classList.remove('show');
  }
}

function refHtml(ref, c) {
  const { data, videos = [], real, mode, note } = ref;
  const badge = `<span class="tag ${real ? 'badge-live' : 'badge-demo'}">${real ? '실데이터 + AI 분석' : '데모 샘플'}</span>`;
  const vids = videos.length
    ? `<div class="blk"><div class="bh"><b>📡 실제 고조회 영상 ${videos.length}개</b><div class="right"><span class="tag badge-live">LIVE</span></div></div>
        <div class="bb"><div class="ref-videos">${videos.slice(0, 8).map((v) => `
          <a class="ref-video" href="${videoUrl(v.id)}" target="_blank" rel="noopener">
            ${v.thumb ? `<img src="${esc(v.thumb)}" alt="" loading="lazy">` : '<span class="ref-noimg">▶</span>'}
            <span class="ref-meta"><b>${esc(v.title)}</b>
            <span class="tiny muted">${esc(v.channel)} · 조회 ${compact(v.views)} · ${relDate(v.publishedAt)}${v.duration ? ` · ${durationText(v.duration)}` : ''}</span></span>
          </a>`).join('')}</div></div></div>`
    : `<div class="notice"><span>🎬</span><span class="tiny">${ytReady() ? '검색 결과가 없어 AI 지식으로 분석했습니다. 키워드를 바꿔 다시 시도해 보세요.' : 'YouTube API 키가 없어 <b>데모 샘플</b>로 보여줍니다. AI 연결실에서 무료 키를 넣으면 실제 조회수 데이터로 바뀝니다.'}</span></div>`;

  const points = (data.points || []).map((p) => `<div class="ref-ch"><div class="ref-ch-name">${esc(p.label)}</div><div class="tiny" style="margin-top:5px;white-space:pre-line;color:var(--text-2)">${esc(p.detail)}</div></div>`).join('');
  const formulas = (data.titleFormulas || []).map((f) => `<div class="md small"><p><strong>${esc(f.formula)}</strong><br><span class="muted">${esc(f.example)}</span></p></div>`).join('');
  return `<div class="result-head"><h4>🔍 레퍼런스 분석</h4><div class="right">${badge}</div></div>
    ${data.summary ? `<div class="md" style="margin-bottom:10px"><p>${esc(data.summary)}</p></div>` : ''}
    ${vids}
    ${points ? `<div class="blk"><div class="bh"><b>적용 포인트</b></div><div class="bb"><div class="ref-channels">${points}</div></div></div>` : ''}
    ${formulas ? `<div class="blk"><div class="bh"><b>제목 공식</b></div><div class="bb">${formulas}</div></div>` : ''}
    ${(data.hooks || []).length ? `<div class="blk"><div class="bh"><b>0~2초 후킹</b></div><div class="bb"><div class="md"><ul>${data.hooks.map((h) => `<li>${esc(h)}</li>`).join('')}</ul></div></div></div>` : ''}
    ${data.format ? `<div class="blk"><div class="bh"><b>구성</b></div><div class="bb"><div class="kv"><dt>길이</dt><dd>${esc(data.format.length || '')}</dd><dt>컷·챕터</dt><dd>${esc(data.format.cuts || '')}</dd><dt>썸네일</dt><dd>${esc(data.format.thumbnail || '')}</dd></div></div></div>` : ''}
    ${(data.dos?.length || data.donts?.length) ? `<div class="blk"><div class="bh"><b>따라할 것 / 피할 것</b></div><div class="bb"><div class="md"><p><strong>따라하기</strong></p><ul>${(data.dos || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul><p><strong>피하기</strong></p><ul>${(data.donts || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div></div></div>` : ''}
    ${(data.nextTopics || []).length ? `<div class="blk"><div class="bh"><b>다음 영상 주제 3개</b><div class="right"><span class="tag">바로 제작</span></div></div><div class="bb"><div class="row tight">${data.nextTopics.slice(0, 3).map((t) => `<button class="btn btn-sm" type="button" data-use-topic="${esc(t)}">${esc(t)}</button>`).join('')}</div></div></div>` : ''}
    <div class="row">
      <button class="btn btn-sm btn-primary" type="button" data-to-make>🎬 이 분석으로 제작하기 →</button>
    </div>
    <div class="tiny muted mt6">${esc(note || data.note || '')}${mode === 'demo' ? ' · 데모 결과는 실제 조회수와 다릅니다.' : ''}</div>`;
}

/* ================= ② 제작 ================= */
async function runMake(c) {
  if (rendering) { toast('이미 렌더링 중입니다'); return; }
  const st = cacheOf(c.id);
  const topicInput = ($('#makeTopic')?.value || '').trim();
  const topic = topicInput || st.topic || st.ref?.kw || primaryKeyword(c);
  st.topic = topicInput;
  const loader = $('#makeLoader');
  const btn = $('#runMake');
  if (btn) btn.disabled = true;
  if (loader) { loader.classList.add('show'); const t = $('#makeLoaderText'); if (t) t.textContent = '대본·장면표·제목을 쓰는 중…'; }

  try {
    const demo = () => demoChannelContent(c, topic);
    let schema;
    let prompt;
    if (isMusicChannel(c)) {
      schema = `{"kind":"music","title3":["플레이리스트 제목 3안"],"tracks":[{"no":1,"title":"트랙명(영문)","length":"3:00"}],"sunoStyle":"Suno 스타일 프롬프트(영문)","mood":"분위기 설명(한국어 2줄)","description":"유튜브 설명(트랙리스트 포함)","tags":["#태그 10개"],"coverText":"커버 문구(영문 3~5단어)","pinnedComment":"고정댓글"}`;
      prompt = `[채널] ${c.name} — ${c.topic} / ${c.tone || ''}
[주제] ${topic}
[요청] 1시간 BGM 롱폼 패키지: 플레이리스트 제목 3안, 10~12곡 트랙리스트(영문 곡명·길이), Suno에 그대로 붙여넣을 영문 스타일 프롬프트, 분위기 설명, 유튜브 설명(트랙리스트 포함), #태그 10개, 커버 문구, 고정댓글. 기존 곡을 복제하지 말고 분위기만 묘사(저작권 안전).
[스키마] ${schema}`;
    } else {
      schema = `{"kind":"video","title3":["제목 3안"],"title":"최종 제목","hookLine":"0~2초 첫 문장","scenes":[{"n":1,"time":"0:00-0:07","visual":"화면 지시","narration":"나레이션·자막"}],"script":"전체 대본(줄바꿈 포함)","description":"유튜브 설명(첫 2줄 승부)","tags":["#태그 10~15개"],"pinnedComment":"고정댓글","thumbnailText":"썸네일 문구(12자 이내)","note":"제작 메모 1가지"}`;
      prompt = `[채널] ${c.name} — ${c.topic} / ${c.tone || '한국어'}
[형식] ${isLongChannel(c) ? '롱폼 8~12분(가로 16:9), 8개 챕터' : `쇼츠 세로 9:16, ${Number(c.seconds) || 50}초 안팎(45~55초 엄수)`}
[주제] ${topic}
[레퍼런스 요약] ${st.ref ? [st.ref.data.summary, ...(st.ref.data.dos || []).slice(0, 3)].filter(Boolean).join(' / ') : '없음 — 채널 주제에 맞춰 자체 기획'}
[요청] 실제로 촬영·편집해 올릴 완성 대본. 0~2초 후킹, 6~8개 장면(각 장면 시간·화면·나레이션), 전체 대본, 제목 3안, 유튜브 설명, #태그, 고정댓글, 썸네일 문구. 자막은 12자 이내로 끊어라.
[주의] ${isLongChannel(c) ? '시니어가 듣기 좋게 천천히, 큰 자막 기준.' : '첫 2초에 결과·반전을 먼저 보여줄 것.'} AI가 쓴 티가 나는 상투어 금지.
[스키마] ${schema}`;
    }
    const { data, mode } = await askJson({ system: `너는 "${c.name}" 채널의 전담 작가다. ${c.tone || ''} 한국어로 실제 업로드 가능한 완성도를 만든다.`, prompt, maxTokens: 3200, demo });

    st.content = normalizeContent(data, c, topic);
    st.contentMode = mode;
    const box = $('#makeResult');
    if (box) box.innerHTML = contentHtml(st.content, c);
    wireResultCopy();
    addLog({ field: 'youtube', pid: c.id, platformName: c.name, action: '제작', title: st.content.title || topic, text: st.content.script || st.content.description || '' });
    renderChannelList();

    // 대본이 나왔으니 로더는 끄고, 이어서 실제 영상 렌더링
    if (loader) loader.classList.remove('show');

    // 이어서 실제 영상 렌더링
    await renderNow(c, st);
  } catch (e) {
    const box = $('#makeResult');
    if (box) box.innerHTML = errorNotice(e.message);
    toast(e.message || '제작에 실패했습니다');
  } finally {
    if (btn) btn.disabled = false;
    if (loader) loader.classList.remove('show');
  }
}

function normalizeContent(data, c, topic) {
  if (data.kind === 'music' || (!data.scenes && data.tracks)) {
    return {
      kind: 'music',
      title3: data.title3 || [],
      title: (data.title3 || [])[0] || topic,
      tracks: data.tracks || [],
      sunoStyle: data.sunoStyle || '',
      mood: data.mood || '',
      description: data.description || '',
      tags: data.tags || [],
      coverText: data.coverText || c.name,
      pinnedComment: data.pinnedComment || '',
      topic
    };
  }
  const scenes = (data.scenes || []).map((s, i) => ({
    n: s.n || s.cut || i + 1,
    time: s.time || '',
    visual: s.visual || '',
    narration: s.narration || s.text || ''
  }));
  return {
    kind: 'video',
    title3: data.title3 || data.titles || [],
    title: data.title || (data.title3 || data.titles || [])[0] || topic,
    hookLine: data.hookLine || data.hook?.lines?.[0] || '',
    scenes,
    script: data.script || scenes.map((s) => `[${s.time}] ${s.narration}`).join('\n'),
    description: data.description || '',
    tags: data.tags || [],
    pinnedComment: data.pinnedComment || '',
    thumbnailText: data.thumbnailText || '',
    note: data.note || '',
    topic
  };
}

function contentHtml(d, c) {
  const copy = (label, text, primary) => `<button class="btn btn-sm${primary ? ' btn-primary' : ''}" type="button" data-copy-text="${esc(String(text || '').slice(0, 8000))}" data-copy-label="복사했습니다">📋 복사</button>`;
  const blk = (label, inner, text) => `<div class="blk"><div class="bh"><b>${esc(label)}</b><div class="right">${text ? copy('복사', text) : ''}</div></div><div class="bb">${inner}</div></div>`;
  const tagPills = (list) => `<div class="pill-list">${normTags(list, true).map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>`;

  if (d.kind === 'music') {
    return `<div class="result-head"><h4>🎵 BGM 패키지</h4><div class="right"><span class="tag badge-info">제작 완료</span></div></div>
      ${blk('플레이리스트 제목 3안', `<div class="md">${(d.title3 || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.title3 || []).join('\n'))}
      ${d.mood ? blk('분위기', `<div class="md"><p>${esc(d.mood)}</p></div>`, d.mood) : ''}
      ${d.sunoStyle ? blk('🎧 Suno 프롬프트 (영문)', `<div class="md"><p style="font-family:ui-monospace,monospace;font-size:12.5px">${esc(d.sunoStyle)}</p></div>`, d.sunoStyle) : ''}
      ${(d.tracks || []).length ? blk(`트랙리스트 ${d.tracks.length}곡`, `<div class="table-wrap"><table><thead><tr><th>#</th><th>트랙</th><th>길이</th></tr></thead><tbody>${d.tracks.map((t) => `<tr><td class="num">${esc(t.no)}</td><td>${esc(t.title)}</td><td class="num">${esc(t.length || '')}</td></tr>`).join('')}</tbody></table></div>`, d.tracks.map((t) => `${t.no}. ${t.title} (${t.length})`).join('\n')) : ''}
      ${blk('유튜브 설명', `<div class="md"><p style="white-space:pre-line">${esc(d.description)}</p></div>`, d.description)}
      ${blk(`#태그 ${normTags(d.tags).length}개`, tagPills(d.tags), normTags(d.tags).join(' '))}
      ${d.pinnedComment ? blk('고정댓글', `<div class="md"><p>${esc(d.pinnedComment)}</p></div>`, d.pinnedComment) : ''}
      <div class="notice"><span>🎵</span><span class="tiny">영상은 트랙리스트 카드로 렌더링됩니다. 실제 음원은 <a href="https://suno.com/create" target="_blank" rel="noopener">Suno</a>에서 프롬프트를 붙여넣어 만들고, 캡컷에서 1시간 루핑으로 붙이세요.</span></div>`;
  }

  const scenes = d.scenes || [];
  return `<div class="result-head"><h4>✍️ 대본·장면표 완성</h4><div class="right"><span class="tag badge-info">제작 완료</span></div></div>
    ${blk('제목 3안', `<div class="md">${(d.title3 || []).map((t) => `<p>· ${esc(t)}</p>`).join('')}</div>`, (d.title3 || []).join('\n'))}
    ${d.hookLine ? blk('0~2초 후킹', `<div class="md"><p>${esc(d.hookLine)}</p></div>`, d.hookLine) : ''}
    ${scenes.length ? blk(`장면표 ${scenes.length}컷`, `<div class="table-wrap"><table><thead><tr><th>컷</th><th>시간</th><th>화면</th><th>나레이션·자막</th></tr></thead><tbody>${scenes.map((s) => `<tr><td class="num">${esc(s.n)}</td><td class="num">${esc(s.time)}</td><td>${esc(s.visual)}</td><td>${esc(s.narration)}</td></tr>`).join('')}</tbody></table></div>`, scenes.map((s) => `${s.n}. ${s.time} | ${s.visual} | ${s.narration}`).join('\n')) : ''}
    ${blk('전체 대본', `<div class="md"><p style="white-space:pre-line">${esc(d.script || '')}</p></div>`, d.script || '')}
    ${blk('유튜브 설명', `<div class="md"><p style="white-space:pre-line">${esc(d.description || '')}</p></div>`, d.description || '')}
    ${blk(`#태그 ${normTags(d.tags).length}개`, tagPills(d.tags), normTags(d.tags).join(' '))}
    ${d.thumbnailText ? blk('썸네일 문구', `<div class="md"><p style="font-size:16px;font-weight:800">${esc(d.thumbnailText)}</p></div>`, d.thumbnailText) : ''}
    ${d.pinnedComment ? blk('고정댓글', `<div class="md"><p>${esc(d.pinnedComment)}</p></div>`, d.pinnedComment) : ''}`;
}

function contentToScenes(d, c) {
  if (!d) return [];
  if (d.kind === 'music') {
    const tracks = d.tracks || [];
    const scenes = [{ n: 1, time: '0:00-0:06', visual: '커버 이미지', narration: `${d.coverText || c.name}\n${(d.title3 || [])[0] || ''}` }];
    tracks.slice(0, 9).forEach((t, i) => {
      const a = 6 + i * 6;
      scenes.push({ n: i + 2, time: `${Math.floor(a / 60)}:${String(a % 60).padStart(2, '0')}-${Math.floor((a + 6) / 60)}:${String((a + 6) % 60).padStart(2, '0')}`, visual: '트랙리스트', narration: `${t.title} · ${t.length}` });
    });
    return scenes;
  }
  return d.scenes || [];
}

async function renderNow(c, st) {
  if (!st.content) return;
  const support = videoSupport();
  if (!support.ok) {
    toast('이 브라우저는 영상 녹화를 지원하지 않아 대본만 만들었습니다');
    return;
  }
  rendering = true;
  stopSignal = { stopped: false };
  const bar = $('#renderBar');
  const fill = $('#renderFill');
  const txt = $('#renderTxt');
  const stopBtn = $('#stopMake');
  if (bar) bar.hidden = false;
  if (txt) txt.hidden = false;
  if (stopBtn) stopBtn.hidden = false;

  const scenes = contentToScenes(st.content, c);
  const title = st.content.title || st.content.title3?.[0] || c.name;
  try {
    const out = await renderChannelVideo({
      scenes,
      title,
      channel: c,
      ratio: c.ratio || (isLongChannel(c) || isMusicChannel(c) ? '16:9' : '9:16'),
      stopSignal,
      onProgress: (t, total) => {
        const pct = Math.min(100, Math.round((t / total) * 100));
        if (fill) fill.style.width = `${pct}%`;
        if (txt) txt.textContent = `영상 렌더링 ${Math.floor(t)}초 / ${Math.floor(total)}초 (${pct}%) — 브라우저가 화면을 녹화하는 중입니다`;
      }
    });
    st.video = out;
    if (txt) txt.textContent = `렌더링 완료 · ${Math.round(out.duration)}초 · ${(out.size / 1024 / 1024).toFixed(1)}MB`;
    if (fill) fill.style.width = '100%';
    const vbox = $('#videoBox');
    if (vbox) vbox.innerHTML = videoHtml(out, c, st.content);
    // 업로드 카드도 이제 파일이 생겼으므로 다시 그린다(버튼 활성화)
    const upBody = $('#upBody');
    if (upBody) { upBody.innerHTML = uploadHtml(c, st, oauthClientId()); wireUpload(c, st); }
    wireResultCopy();
    addLog({ field: 'youtube', pid: c.id, platformName: c.name, action: '영상 렌더', title, text: `${Math.round(out.duration)}초 영상 파일 생성` });
  } catch (e) {
    if (txt) txt.textContent = `렌더링 실패: ${e.message}`;
    toast(e.message || '영상 렌더링에 실패했습니다');
  } finally {
    rendering = false;
    stopSignal = null;
    if (stopBtn) stopBtn.hidden = true;
  }
}

function videoHtml(v, c, content) {
  const fname = videoFileName(c, content?.title || c.name, v.ext);
  return `<div class="blk vidblk"><div class="bh"><b>🎞 생성된 영상</b><div class="right"><span class="tag badge-live">${Math.round(v.duration)}초 · ${v.ext.toUpperCase()}</span></div></div>
    <div class="bb">
      <video class="vidprev" src="${v.url}" controls playsinline preload="metadata"></video>
      <div class="row tight mt10">
        <a class="btn btn-sm btn-primary" href="${v.url}" download="${esc(fname)}">⬇️ 영상 파일 저장 (${(v.size / 1024 / 1024).toFixed(1)}MB)</a>
        <button class="btn btn-sm" type="button" id="rerender">🔄 다시 렌더링</button>
      </div>
      <div class="tiny muted mt6">자막 카드 + 잔잔한 배경음이 들어간 미리보기 영상입니다. 실제 나레이션은 타입캐스트에서 입혀 주세요. (${esc(v.mime || '')})</div>
    </div></div>`;
}

/* ================= ③ 업로드 ================= */
function uploadHtml(c, st, clientId) {
  const has = !!st.content;
  const caps = has ? buildCaptions(st.content, c) : null;
  const disabled = has ? '' : 'disabled';
  const ytBtn = clientId
    ? `<button class="btn btn-sm btn-primary" type="button" data-upload="youtube" ${st.video ? '' : 'disabled'}>▶️ 구글 로그인 후 유튜브 업로드</button>`
    : `<button class="btn btn-sm btn-primary" type="button" data-upload="youtube" ${st.video ? '' : 'disabled'}>▶️ 유튜브 스튜디오 업로드</button>`;
  const copyCaps = (label, text) => (text ? `<button class="btn btn-sm" type="button" data-copy-text="${esc(text.slice(0, 4000))}" data-copy-label="${esc(label)} 복사">📋 ${esc(label)} 복사</button>` : '');
  const dl = st.video
    ? `<a class="btn btn-sm" href="${st.video.url}" download="${esc(videoFileName(c, st.content?.title || c.name, st.video.ext))}">⬇️ 영상 파일 저장</a>`
    : '<button class="btn btn-sm" type="button" disabled>⬇️ 영상 파일 저장</button>';

  return `
    <div class="notice"><span>ℹ️</span><span class="tiny"><b>정직 안내</b> — 유튜브는 구글 OAuth를 연결하면 이 앱에서 바로 <b>비공개</b>로 업로드됩니다. 인스타그램·틱톡·네이버 클립은 정적 웹앱(서버·비밀키 없음)에서 자동 게시가 불가능해 <b>영상 파일 저장 + 캡션 복사 + 업로드 창 열기</b>까지만 지원합니다. 업로드된 것처럼 표시하지 않습니다.</span></div>

    <div class="up-row">
      <div class="up-head"><span class="up-ic">▶️</span><div><b>유튜브</b><small>${clientId ? 'Google OAuth 연결됨 · 비공개 업로드' : 'OAuth 미설정 → 스튜디오로 이동'}</small></div><span class="tag ${clientId ? 'badge-live' : ''}">${clientId ? '자동 업로드 가능' : '직접 업로드'}</span></div>
      <div class="row tight">
        ${ytBtn}
        ${copyCaps('제목·설명·태그', caps ? `${caps.youtube.title}\n\n${caps.youtube.description}` : '')}
        ${dl}
        <a class="btn btn-sm btn-ghost" href="${PLATFORM_LINKS.youtubeStudio('')}" target="_blank" rel="noopener">스튜디오 열기 ↗</a>
      </div>
      <div class="tiny muted up-status" id="upStatus-youtube"></div>
    </div>

    <div class="up-row">
      <div class="up-head"><span class="up-ic">📸</span><div><b>인스타그램 릴스</b><small>앱·웹에서 직접 게시 (자동 게시 불가)</small></div><span class="tag">파일+캡션</span></div>
      <div class="row tight">
        ${dl}
        ${copyCaps('릴스 캡션·해시태그', caps?.instagram.caption || '')}
        <button class="btn btn-sm btn-primary" type="button" data-prep="instagram" ${st.video ? '' : 'disabled'}>⚡ 한 번에 준비</button>
        <a class="btn btn-sm" href="${PLATFORM_LINKS.instagram}" target="_blank" rel="noopener">인스타 업로드 창 ↗</a>
      </div>
      <div class="tiny muted up-status">영상을 저장한 뒤 인스타 앱에서 릴스로 올리고, 복사한 캡션을 붙여넣으세요.</div>
    </div>

    <div class="up-row">
      <div class="up-head"><span class="up-ic">🎵</span><div><b>틱톡</b><small>틱톡 스튜디오 웹 업로드</small></div><span class="tag">파일+캡션</span></div>
      <div class="row tight">
        ${dl}
        ${copyCaps('틱톡 캡션', caps?.tiktok.caption || '')}
        <button class="btn btn-sm btn-primary" type="button" data-prep="tiktok" ${st.video ? '' : 'disabled'}>⚡ 한 번에 준비</button>
        <a class="btn btn-sm" href="${PLATFORM_LINKS.tiktok}" target="_blank" rel="noopener">틱톡 업로드 창 ↗</a>
      </div>
      <div class="tiny muted up-status">세로 영상(9:16)이 가장 잘 맞습니다. 가로 영상이면 캡컷에서 세로로 잘라 올리세요.</div>
    </div>

    <div class="up-row">
      <div class="up-head"><span class="up-ic">🟢</span><div><b>네이버 클립</b><small>네이버 클립 크리에이터 업로드</small></div><span class="tag">파일+캡션</span></div>
      <div class="row tight">
        ${dl}
        ${copyCaps('클립 제목·설명', caps ? `${caps.naverClip.title}\n\n${caps.naverClip.description}` : '')}
        <button class="btn btn-sm btn-primary" type="button" data-prep="naverClip" ${st.video ? '' : 'disabled'}>⚡ 한 번에 준비</button>
        <a class="btn btn-sm" href="${PLATFORM_LINKS.naverClip}" target="_blank" rel="noopener">네이버 클립 열기 ↗</a>
      </div>
      <div class="tiny muted up-status">숏폼 세로 영상을 권장합니다. 클립 해시태그는 5개까지 붙일 수 있습니다.</div>
    </div>

    ${has ? '' : '<div class="notice warn"><span>🎬</span><span class="tiny">② 제작에서 영상을 먼저 만들면 업로드 버튼과 캡션 복사가 활성화됩니다.</span></div>'}
    <div class="hr"></div>
    <div class="row tight">
      <a class="btn btn-sm btn-ghost" href="${PLATFORM_LINKS.publer}" target="_blank" rel="noopener">🗓 퍼블러(예약 발행) ↗</a>
      <span class="tiny muted">여러 플랫폼 예약 발행이 필요할 때 쓰는 외부 도구입니다.</span>
    </div>
    <div id="upHistory" class="mt10">${uploadHistoryHtml(c)}</div>`;
}

function uploadHistoryHtml(c) {
  const list = lastUploads(5).filter((u) => !u.channelId || u.channelId === c.id);
  if (!list.length) return '';
  return `<div class="tiny muted mb10">최근 업로드 기록</div>${list.map((u) => `<div class="msrow"><span class="tag ${u.ok ? 'badge-live' : 'badge-info'}">${u.ok ? '업로드' : '시도'}</span><span class="t">${esc(u.title || '')} <span class="tiny muted">${esc(u.channelName || '')}</span></span><span class="d">${relDate(u.ts)}</span>${u.url ? `<a class="btn btn-sm btn-ghost" href="${esc(u.url)}" target="_blank" rel="noopener">열기 ↗</a>` : ''}</div>`).join('')}`;
}

function wireUpload(c, st) {
  const caps = st.content ? buildCaptions(st.content, c) : null;

  $$('[data-prep]', document).forEach((btn) => btn.addEventListener('click', () => {
    if (!st.video || !caps) { toast('먼저 ② 제작에서 영상을 만들어 주세요'); return; }
    const kind = btn.dataset.prep;
    const link = kind === 'instagram' ? PLATFORM_LINKS.instagram : kind === 'tiktok' ? PLATFORM_LINKS.tiktok : PLATFORM_LINKS.naverClip;
    const cap = kind === 'instagram' ? caps.instagram.caption : kind === 'tiktok' ? caps.tiktok.caption : `${caps.naverClip.title}\n\n${caps.naverClip.description}`;
    const label = kind === 'instagram' ? '인스타그램' : kind === 'tiktok' ? '틱톡' : '네이버 클립';
    const win = window.open(link, '_blank', 'noopener');
    if (!win) toast(`${label} 창이 차단되었습니다 — 아래 [업로드 창] 버튼을 눌러 주세요`, 3200);
    downloadBlob(st.video.url, videoFileName(c, st.content?.title || c.name, st.video.ext));
    copyText(cap, `${label} 캡션을 복사했습니다`);
    if (win) toast(`${label} 업로드 창을 열고, 영상 저장과 캡션 복사를 함께 준비했습니다`, 3200);
  }));
  const goStudio = (msg) => {
    if (caps) {
      copyText(`${caps.youtube.title}\n\n${caps.youtube.description}`, '제목·설명·태그를 복사했습니다');
    }
    window.open(PLATFORM_LINKS.youtubeStudio(''), '_blank', 'noopener');
    setStatus('youtube', msg);
  };

  $$('[data-upload="youtube"]', document).forEach((btn) => btn.addEventListener('click', async () => {
    if (!st.video) { toast('먼저 ② 제작에서 영상을 만들어 주세요'); return; }
    if (uploading) return;
    if (!oauthClientId()) {
      goStudio('유튜브 스튜디오 업로드 창을 열고 제목·설명·태그를 복사했습니다. [영상 파일 저장]으로 내려받아 업로드하세요. AI 연결실에서 Google OAuth 클라이언트 ID를 넣으면 앱에서 바로 업로드됩니다.');
      return;
    }
    uploading = true;
    btn.disabled = true;
    const prev = btn.textContent;
    btn.textContent = '업로드 준비 중…';
    try {
      const privacy = state.settings.uploadPrivacy || 'private';
      const res = await uploadToYouTube({
        blob: st.video.blob,
        title: caps.youtube.title,
        description: caps.youtube.description,
        tags: caps.youtube.tags,
        privacy,
        onStatus: (m) => setStatus('youtube', m)
      });
      setStatus('youtube', `✅ 유튜브 업로드 완료 (${privacy === 'private' ? '비공개' : privacy === 'unlisted' ? '일부 공개' : '공개'}) · ${res.url}`);
      saveUploadRecord({ ok: true, platform: 'youtube', channelId: c.id, channelName: c.name, title: caps.youtube.title, url: res.url });
      toast('유튜브 업로드에 성공했습니다');
    } catch (e) {
      setStatus('youtube', `⚠️ ${e.message}`);
      saveUploadRecord({ ok: false, platform: 'youtube', channelId: c.id, channelName: c.name, title: caps?.youtube.title });
      toast('업로드하지 못했습니다 — 안내를 확인하세요');
    } finally {
      uploading = false;
      btn.disabled = false;
      btn.textContent = prev;
      const h = $('#upHistory');
      if (h) h.innerHTML = uploadHistoryHtml(c);
    }
  }));
}

function setStatus(platform, text) {
  const el = document.getElementById(`upStatus-${platform}`);
  if (el) el.textContent = text;
}

/* 공통: 결과 안에서 바로 제작/주제 넘기기 · 다시 렌더링 */
function wireResultCopy() {
  $$('[data-to-make]').forEach((b) => {
    if (b.dataset.bound) return;
    b.dataset.bound = '1';
    b.addEventListener('click', () => {
      document.getElementById('stepMake')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      const c = findChannel(activeId);
      if (c) runMake(c);
    });
  });
  $$('[data-use-topic]').forEach((b) => {
    if (b.dataset.bound) return;
    b.dataset.bound = '1';
    b.addEventListener('click', () => {
      const el = document.getElementById('makeTopic');
      if (el) el.value = b.dataset.useTopic;
      document.getElementById('stepMake')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      toast('주제를 넣었습니다 — [🎬 제작]을 누르세요');
    });
  });
  const re = document.getElementById('rerender');
  if (re && !re.dataset.bound) {
    re.dataset.bound = '1';
    re.addEventListener('click', () => {
      const c = findChannel(activeId);
      const st = cacheOf(activeId);
      if (c && st.content) renderNow(c, st);
    });
  }
}

export function refreshBadges() {
  if (!document.getElementById('view-channel')?.classList.contains('active')) return;
  const c = activeId ? findChannel(activeId) : null;
  if (c) showChannel(c.id);
}


function downloadBlob(url, filename) {
  try {
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
  } catch (e) {
    console.warn('파일 저장 실패', e);
  }
}
