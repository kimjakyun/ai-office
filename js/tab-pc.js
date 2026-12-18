/* PC 작업실 탭 — 집 노트북의 pc-worker 를 폰에서 직접 보고 실행합니다.
   AI 비서실(#pc)과 폰 홈 화면용 PC작업실 앱(pc/index.html)이 이 화면을 같이 씁니다. */
import { $, $$, esc, toast, copyText, relDate, fmtNum } from './ui.js';
import {
  loadCfg, saveCfg, clearCfg, hasCfg, captureFromLocation, autoLink, call,
  fetchState, fetchLogs, startJob, waitJob, jobOutcome, WorkerError, normUrl,
  connectWithCode, pairWithCode, autoReconnect, listRecent, forgetRecent,
  nativeScanQr, nativeScanLan, hasNativeBridge, isLanUrl, probeUrl
} from './worker.js';
import { initHotdealTab, showHotdeal } from './tab-hotdeal.js';

const TICK_IDLE = 20000;   // 평소 20초
const TICK_BUSY = 5000;    // 작업 중 5초

const view = {
  mounted: false,
  state: null,
  online: false,
  error: '',
  busy: '',          // 지금 돌리는 일 이름
  logLines: [],
  logAfter: -1,
  timer: null,
  lastAt: '',
  confirmSocial: 0
};

/* ---------------- 바깥에서 부르는 함수 ---------------- */
export function capturePcLink() {
  const got = captureFromLocation();
  return !!(got && !got.incomplete);
}

export function initPcTab({ standalone = false } = {}) {
  if (view.mounted) return;
  view.standalone = standalone;
  mount();
  fillCfgInputs();
  bind();
  renderRecent();
  view.mounted = true;
  if (hasCfg() && isActive()) refresh({ quiet: false });
  else renderAll();
  schedule();
  if (!standalone) initHotdealTab({ standalone: false, isActive: isActive });
}

/* 이 화면이 지금 보이는 중인지 — 안 보이면 20초 새로고침을 멈춥니다 */
function isActive() {
  if (view.standalone) return true;
  return /^#pc(\/|$)/.test(location.hash || '');
}

export function showPc() {
  if (!view.mounted) return;
  renderAll();
  renderRecent();
  if (hasCfg()) refresh({ quiet: true });
  schedule();
  showHotdeal();
}

/* ---------------- 뼈대 ---------------- */
function mount() {
  const root = $('#pcRoot');
  if (!root || root.dataset.mounted === '1') return;
  root.dataset.mounted = '1';
  // 폰 앱(APK) 설치 파일 — pc/index.html(홈 화면 앱)은 같은 폴더, AI 비서실(#pc)은 pc/ 아래에 있습니다.
  const apkHref = view.standalone ? 'banjjak-pc-v1.7.0.apk' : 'pc/banjjak-pc-v1.7.0.apk';
  root.innerHTML = `
  <div class="pc-hero">
    <div class="pc-hero-top">
      <span class="led" id="pcLed"></span>
      <div class="pc-hero-txt">
        <b id="pcConnText">노트북 확인 중…</b>
        <small id="pcConnSub">집 노트북의 PC 작업실과 연결합니다</small>
      </div>
      <button class="btn btn-sm btn-ghost" id="pcRefresh" type="button">새로고침</button>
    </div>
    <div class="pc-gauges">
      <div class="pc-g"><b id="pcGBlog">-</b><span>오늘 블로그</span></div>
      <div class="pc-g"><b id="pcGPlace">-</b><span>오늘 플레이스</span></div>
      <div class="pc-g"><b id="pcGRoutine">-</b><span>루틴 자동</span></div>
      <div class="pc-g"><b id="pcGRunning">-</b><span>실행 중</span></div>
    </div>
    <div class="pc-flags" id="pcFlags"></div>
  </div>

  <div class="notice" id="pcHelp" hidden></div>

  <div class="card" id="pcQuick">
    <div class="card-head">
      <div class="ic">📱</div>
      <div>
        <h3>폰 ↔ 노트북 간편 연결</h3>
        <div class="desc">긴 주소·열쇠를 따로 넣지 않아도 됩니다 — QR · 1줄 코드 · 같은 와이파이 자동 찾기</div>
      </div>
    </div>
    <div class="row" style="flex-wrap:wrap;gap:8px">
      <button class="btn btn-sm btn-primary" id="pcQrScan" type="button">📷 QR 스캔</button>
      <button class="btn btn-sm" id="pcLanScan" type="button">📡 같은 와이파이 PC 찾기</button>
      <button class="btn btn-sm" id="pcPasteToggle" type="button">📋 1줄 코드 붙여넣기</button>
    </div>
    <div class="row mt10" style="flex-wrap:wrap;gap:8px">
      <a class="btn btn-sm" id="pcApkGet" href="${apkHref}" download="banjjak-pc-v1.7.0.apk" rel="noopener">📱 폰 앱 v1.7.0 받기 (APK)</a>
    </div>
    <div id="pcPasteBox" hidden>
      <div class="field" style="margin-top:8px"><label for="pcOneLine">1줄 연결코드 (노트북 화면 [📱 폰 연결] 창에서 복사)</label>
        <input type="text" id="pcOneLine" placeholder="bjk1.eyJ2Ijox…" autocomplete="off" spellcheck="false" autocapitalize="off"></div>
      <div class="row"><button class="btn btn-sm btn-primary" id="pcOneLineGo" type="button">이 코드로 연결</button></div>
    </div>
    <div id="pcPairBox" hidden>
      <div class="field" style="margin-top:8px"><label for="pcPairCode">노트북 화면의 6자리 짝짓기 코드</label>
        <input type="text" id="pcPairCode" inputmode="numeric" maxlength="6" placeholder="123456" autocomplete="off"></div>
      <div class="row"><button class="btn btn-sm btn-primary" id="pcPairGo" type="button">코드로 연결</button></div>
      <div class="hint mt6" id="pcPairHint">같은 와이파이로 찾은 노트북에 이 코드를 보내 열쇠를 받아옵니다.</div>
    </div>
    <div id="pcRecent" class="mt10"></div>
    <div class="hint mt6" id="pcQuickHint"></div>
  </div>

  <div class="card" id="pcActions">
    <div class="card-head">
      <div class="ic">🖥️</div>
      <div>
        <h3>노트북에 시키기</h3>
        <div class="desc">폰에서 눌러도 실행은 집 노트북이 합니다 · 결과는 여기로 돌아옵니다</div>
      </div>
    </div>

    <!-- ① 영상 분석 -->
    <details class="pc-sec" open>
      <summary><span class="ic">🎬</span>① 유튜브 영상 분석</summary>
      <div class="pc-sec-body">
        <div class="row" style="flex-wrap:nowrap">
          <input type="url" id="pcVideoUrl" placeholder="https://youtu.be/… 또는 watch?v=…" inputmode="url" autocomplete="off" spellcheck="false">
          <button class="btn btn-primary" id="pcVideoGo" type="button" data-act="video">분석</button>
        </div>
        <div class="hint mt6">자막·썸네일을 읽어 훅·구조·우리 채널 적용안까지 뽑습니다(1~3분).</div>
        <div id="pcVideoOut"></div>
      </div>
    </details>

    <!-- ② 블로그 소통 -->
    <details class="pc-sec">
      <summary><span class="ic">🤝</span>② 블로그 소통</summary>
      <div class="pc-sec-body">
        <div class="pc-social" id="pcSocialToday"></div>
        <div class="row mt10">
          <button class="btn btn-sm" id="pcSocialDry" type="button" data-act="social-dry">미리보기</button>
          <button class="btn btn-sm btn-primary" id="pcSocialRun" type="button" data-act="social-run">실제 실행</button>
          <button class="btn btn-sm btn-ghost" id="pcSocialStatus" type="button" data-act="social-status">현황</button>
        </div>
        <div class="hint mt6">실제 실행은 노트북에 로그인된 네이버에서 <b>댓글·이웃 신청을 진짜로 남깁니다</b>. 한 번 더 눌러야 시작합니다.</div>
        <div id="pcSocialOut"></div>
      </div>
    </details>

    <!-- ③ 빠른 조회 -->
    <details class="pc-sec">
      <summary><span class="ic">🔎</span>③ 스마트플레이스 · 숨고 · 브랜드커넥트</summary>
      <div class="pc-sec-body">
        <div class="pc-quick">
          <div class="pc-qcard">
            <b>스마트플레이스</b>
            <div class="tiny muted" id="pcPlaceLast">최근 새소식 기록 없음</div>
            <button class="btn btn-sm mt6" type="button" data-act="place-last">최근 결과</button>
          </div>
          <div class="pc-qcard">
            <b>숨고</b>
            <div class="tiny muted" id="pcSoomgoLast">점검 기록 없음</div>
            <button class="btn btn-sm mt6" type="button" data-act="soomgo-status">상태 조회</button>
          </div>
          <div class="pc-qcard">
            <b>브랜드커넥트</b>
            <div class="tiny muted" id="pcBcLast">로그인 확인 전</div>
            <button class="btn btn-sm mt6" type="button" data-act="bc-status">로그인 확인</button>
          </div>
        </div>
        <div class="row mt10" style="flex-wrap:nowrap">
          <input type="text" id="pcBcKeyword" placeholder="브랜드커넥트 상품 검색어 (예: 무선 가습기)" autocomplete="off">
          <button class="btn btn-sm" type="button" data-act="bc-search">검색</button>
        </div>
        <div class="row mt10">
          <button class="btn btn-sm" type="button" data-act="monitor">16곳 노출 점검</button>
          <span class="tiny muted" id="pcMonitorAt"></span>
        </div>
        <div id="pcQuickOut"></div>
      </div>
    </details>

    <!-- ④ 돈 되는 작업 -->
    <details class="pc-sec">
      <summary><span class="ic">💰</span>④ 돈 되는 작업</summary>
      <div class="pc-sec-body">
        <div class="pc-earn">
          <b>💰 커넥트 수익 상품 찾기</b>
          <div class="hint mt6">수수료 0원 상품을 처음부터 걸러 냅니다 — 가격·수수료율·리뷰 수로 조건을 겁니다.</div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcProfitKw" placeholder="상품 검색어 (예: 무선 가습기)" autocomplete="off">
          </div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcProfitMax" placeholder="최대 가격(원)" inputmode="numeric" autocomplete="off">
            <input type="text" id="pcProfitRate" placeholder="최소 수수료 %" inputmode="numeric" autocomplete="off">
            <input type="text" id="pcProfitRev" placeholder="최소 리뷰" inputmode="numeric" autocomplete="off">
          </div>
          <div class="row mt6">
            <button class="btn btn-sm btn-primary" type="button" data-act="profit-run">조건으로 찾기</button>
            <button class="btn btn-sm" type="button" data-act="profit-issue">상위 3개 링크 발급</button>
          </div>
          <div class="hint mt6">링크 발급은 노트북에 로그인된 브랜드 커넥트에서 실제로 발급합니다(1개당 10~20초).</div>
          <div id="pcProfitOut"></div>
        </div>

        <div class="pc-earn">
          <b>🖼️ 인스타 캐러셀 10장</b>
          <div class="hint mt6">주제만 넣으면 카드뉴스 PNG 10장 + 캡션·해시태그·고정댓글을 만듭니다.</div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcCarTopic" placeholder="주제·상품 (예: 창틀 외풍 막는 문풍지)" autocomplete="off">
          </div>
          <textarea id="pcCarPoints" rows="2" placeholder="핵심 포인트 (줄바꿈으로 구분)"></textarea>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcCarCta" placeholder="마지막 장 안내 (댓글 키워드)" autocomplete="off">
          </div>
          <div class="row mt6">
            <button class="btn btn-sm btn-primary" type="button" data-act="carousel-run">10장 만들기</button>
          </div>
          <div id="pcCarOut"></div>
        </div>

        <div class="pc-earn">
          <b>🪄 블로그 원고 (홈피드 / 검색)</b>
          <div class="hint mt6">홈피드는 첫 3줄로 스크롤을 잡는 경험담형, 검색형은 정보·키워드형입니다.</div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcBlogTopic" placeholder="주제 (예: 겨울 에어컨 난방 첫 가동)" autocomplete="off">
          </div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcBlogKw" placeholder="키워드 (예: 대전 에어컨청소)" autocomplete="off">
          </div>
          <div class="row mt6">
            <button class="btn btn-sm btn-primary" type="button" data-act="blog-home">홈피드형</button>
            <button class="btn btn-sm" type="button" data-act="blog-search">검색형</button>
            <button class="btn btn-sm btn-ghost" type="button" data-act="blog-draft">홈피드 + 임시저장</button>
          </div>
          <div id="pcBlogOut"></div>
        </div>

        <div class="pc-earn">
          <b>🏷️ 쇼츠 가격·할인 배지</b>
          <div class="hint mt6">조립한 쇼츠에 정가 취소선·할인가 배지·상단 2줄 후킹·끝 1초 &lsquo;여러분은?&rsquo;을 얹습니다.</div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcBadgeVideo" placeholder="영상 경로 (비우면 가장 최근 MP4)" autocomplete="off">
          </div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcBadgeList" placeholder="정가(원)" inputmode="numeric" autocomplete="off">
            <input type="text" id="pcBadgeSale" placeholder="할인가(원)" inputmode="numeric" autocomplete="off">
          </div>
          <div class="row mt6" style="flex-wrap:nowrap">
            <input type="text" id="pcBadgeHook1" placeholder="상단 후킹 1줄" autocomplete="off">
            <input type="text" id="pcBadgeHook2" placeholder="2줄" autocomplete="off">
          </div>
          <div class="row mt6">
            <button class="btn btn-sm btn-primary" type="button" data-act="badge-run">배지 얹기</button>
          </div>
          <div id="pcBadgeOut"></div>
        </div>
      </div>
    </details>

    <!-- ⑤ 최근 작업·로그 -->
    <details class="pc-sec" open>
      <summary><span class="ic">📜</span>⑤ 최근 작업 · 로그</summary>
      <div class="pc-sec-body">
        <div id="pcJobs"></div>
        <div class="pc-log" id="pcLog" aria-live="polite"></div>
      </div>
    </details>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="ic">🔑</div>
      <div>
        <h3>노트북 연결 설정</h3>
        <div class="desc">터널 주소와 열쇠는 이 폰 브라우저에만 저장됩니다 (공개 코드에는 없음)</div>
      </div>
    </div>
    <details id="pcCfg"{CFG_OPEN}>
      <summary><span class="ic">⚙️</span>주소·열쇠 넣기</summary>
      <div class="pc-sec-body">
        <div class="field">
          <label for="pcUrl">노트북 주소 (터널 URL)</label>
          <input type="url" id="pcUrl" placeholder="https://xxxx-xxxx.trycloudflare.com" autocomplete="off" spellcheck="false" autocapitalize="off">
        </div>
        <div class="field">
          <label for="pcToken">열쇠 (TOKEN)</label>
          <div class="keyrow">
            <input type="password" id="pcToken" placeholder="노트북 화면의 원격 토큰" autocomplete="off" spellcheck="false" autocapitalize="off">
            <button class="btn btn-sm btn-ghost" id="pcTokenEye" type="button">보기</button>
          </div>
          <div class="hint">노트북 [시작하기.bat] 검은 창과 화면 위쪽에 원격 주소·토큰이 있습니다. 노트북을 다시 켜면 주소가 바뀝니다(토큰은 그대로).</div>
        </div>
        <div class="row">
          <button class="btn btn-sm btn-primary" id="pcSave" type="button">저장하고 연결</button>
          <button class="btn btn-sm" id="pcTest" type="button">연결 테스트</button>
          <button class="btn btn-sm btn-ghost" id="pcForget" type="button">연결 해제</button>
        </div>
        <div class="hr"></div>
        <div class="row">
          <button class="btn btn-sm" id="pcMakeLink" type="button">📋 이 폰 자동 연결 링크 복사</button>
        </div>
        <div class="hint mt6">링크에는 주소·열쇠가 <code>#</code> 뒤에 붙습니다. 해시는 서버 기록·접속 로그에 남지 않아 가장 안전한 전달 방식입니다. 카톡 '나에게 보내기'로 폰에 보내 두면 다음에 눌러서 바로 연결됩니다.</div>
      </div>
    </details>
    <div class="hr"></div>
    <div class="md small">
      <h5>📲 홈 화면에 앱으로 깔기</h5>
      <ul>
        <li><b>Android 설치 파일(APK)</b> — <a href="${apkHref}" download="banjjak-pc-v1.7.0.apk" rel="noopener">📱 폰 앱 v1.7.0 받기</a> 를 누르면 내려받아 바로 설치할 수 있습니다 (앱 v1.6.0이 깔려 있으면 덮어 설치 · 641KB).</li>
        <li><b>Android Chrome</b> — 오른쪽 위 <b>⋮</b> → <b>앱 설치</b>(또는 홈 화면에 추가). 아이콘 이름은 <b>PC작업실</b>.</li>
        <li><b>iPhone Safari</b> — 아래 <b>공유</b> → <b>홈 화면에 추가</b>.</li>
      </ul>
    </div>
  </div>

  ${view.standalone ? '' : '<div id="hotdealRoot"></div><div id="aichatRoot"></div>'}

  <p class="tiny muted" style="text-align:center;margin:14px 0 6px">
    PC 작업실 원격 화면 · 연결 정보는 이 기기에만 저장 · 화면 v1.7.0<span id="pcAppVer"></span>
  </p>`
    .replace('{CFG_OPEN}', hasCfg() ? '' : ' open');
}

/* ---------------- 이벤트 ---------------- */
function bind() {
  const root = $('#pcRoot');
  if (!root || root.dataset.bound === '1') return;
  root.dataset.bound = '1';

  root.addEventListener('click', async (e) => {
    const act = e.target.closest('[data-act]');
    if (act) {
      e.preventDefault();
      await onAction(act.dataset.act, act);
      return;
    }
    if (e.target.closest('#pcRefresh')) { refresh({ quiet: false }); return; }
    if (e.target.closest('#pcSave')) { await saveAndTest(); return; }
    if (e.target.closest('#pcTest')) { await testOnly(); return; }
    if (e.target.closest('#pcForget')) { forget(); return; }
    if (e.target.closest('#pcTokenEye')) {
      const f = $('#pcToken');
      if (f) { f.type = f.type === 'password' ? 'text' : 'password'; }
      return;
    }
    if (e.target.closest('#pcMakeLink')) { await makeLink(); return; }
    if (e.target.closest('#pcQrScan')) { await quickQr(); return; }
    if (e.target.closest('#pcLanScan')) { await quickLan(); return; }
    if (e.target.closest('#pcPasteToggle')) { const b = $('#pcPasteBox'); if (b) b.hidden = !b.hidden; return; }
    if (e.target.closest('#pcOneLineGo')) { await quickCode($('#pcOneLine')?.value || ''); return; }
    if (e.target.closest('#pcPairGo')) { await quickPair(); return; }
    const rc = e.target.closest('[data-recent]');
    if (rc) { await useRecent(Number(rc.dataset.recent)); return; }
    if (e.target.closest('#pcRecentClear')) { forgetRecent(); renderRecent(); toast('최근 연결을 지웠습니다'); return; }
    const copyBtn = e.target.closest('[data-copytext]');
    if (copyBtn) { await copyText(copyBtn.dataset.copytext || '', '복사했습니다 ✅'); return; }
  });

  root.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    if (e.target.id === 'pcVideoUrl') { e.preventDefault(); onAction('video', $('#pcVideoGo')); }
    if (e.target.id === 'pcBcKeyword') { e.preventDefault(); onAction('bc-search', null); }
    if (e.target.id === 'pcOneLine') { e.preventDefault(); quickCode(e.target.value || ''); }
    if (e.target.id === 'pcPairCode') { e.preventDefault(); quickPair(); }
  });

  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && isActive() && hasCfg()) refresh({ quiet: true });
  });

  // 이미 열려 있는 상태에서 자동 연결 링크(#worker_url=…)를 탭한 경우
  window.addEventListener('hashchange', () => {
    if (capturePcLink()) {
      fillCfgInputs();
      toast('연결 정보를 받았습니다. 연결하는 중…');
      refresh({ quiet: false });
    }
  });
}

async function makeLink() {
  const cfg = loadCfg();
  if (!cfg.url || !cfg.token) { toast('먼저 주소·열쇠를 저장해 주세요'); return; }
  const link = autoLink();
  await copyText(link, '자동 연결 링크를 복사했습니다 ✅');
}

async function saveAndTest() {
  const url = $('#pcUrl')?.value || '';
  const token = $('#pcToken')?.value || '';
  if (!url.trim() || !token.trim()) { toast('주소와 열쇠를 둘 다 넣어 주세요'); return; }
  saveCfg(url, token);
  fillCfgInputs();
  toast('저장했습니다. 연결을 확인합니다…');
  await refresh({ quiet: false });
}

async function testOnly() {
  const url = $('#pcUrl')?.value || '';
  const token = $('#pcToken')?.value || '';
  if (url.trim() && token.trim()) saveCfg(url, token);
  fillCfgInputs();
  await refresh({ quiet: false });
}

function forget() {
  clearCfg();
  view.state = null; view.online = false; view.error = '';
  view.logLines = []; view.logAfter = -1;
  fillCfgInputs();
  renderAll();
  toast('연결 정보를 지웠습니다');
}

function fillCfgInputs() {
  const cfg = loadCfg();
  const u = $('#pcUrl'); const t = $('#pcToken');
  if (u && document.activeElement !== u) u.value = cfg.url;
  if (t && document.activeElement !== t) t.value = cfg.token;
}

/* ---------------- 새로고침 ---------------- */
function schedule(delay = null) {
  clearTimeout(view.timer);
  const wait = delay == null ? (view.busy ? TICK_BUSY : TICK_IDLE) : delay;
  view.timer = setTimeout(async () => {
    if (document.visibilityState === 'visible' && isActive() && hasCfg()) await refresh({ quiet: true });
    else if (!hasCfg()) renderAll();
    schedule();
  }, wait);
}

async function refresh({ quiet = true } = {}) {
  if (!hasCfg()) { view.online = false; view.error = ''; renderAll(); return; }
  if (!quiet) setConn('wait', '노트북에 물어보는 중…', '');
  try {
    const data = await fetchState();
    view.state = data;
    view.online = true;
    view.error = '';
    view.autoTried = false;
    view.lastAt = new Date().toISOString();
    const jobs = Array.isArray(data.jobs) ? data.jobs : [];
    if (!view.busy && jobs.some((j) => j.status === 'queued' || j.status === 'running')) {
      view.busy = ''; // 다른 피클이 돌리는 작업 — 표시만
    }
    renderAll();
    await pullLogs();
  } catch (err) {
    view.online = false;
    view.error = errText(err);
    view.state = null;
    // 주소가 바뀌었거나 다른 와이파이로 왔으면: 저장된 후보·같은 와이파이에서 자동 재연결 한 번
    if (err && err.kind === 'offline' && !view.reconnecting && !view.autoTried) {
      view.reconnecting = true;
      try {
        const hit = await autoReconnect({ timeout: 4000 });
        if (hit) { view.autoTried = false; view.reconnecting = false; fillCfgInputs(); renderRecent(); return refresh({ quiet: true }); }
      } catch (e) { /* 계속 아래 안내 */ }
      view.autoTried = true;
      view.reconnecting = false;
    }
    renderAll();
    if (!quiet) toast(errText(err));
  }
}

function errText(err) {
  if (!(err instanceof WorkerError)) return '알 수 없는 오류가 났습니다.';
  if (err.kind === 'noconfig') return '노트북 주소와 열쇠를 넣어 주세요.';
  if (err.kind === 'token') return '열쇠(TOKEN)가 맞지 않습니다.';
  if (err.kind === 'offline') {
    return '노트북에 닿지 못했습니다. ① 노트북 전원·[시작하기.bat] 창 ② 바뀐 터널 주소 ③ 프로그램이 최신 판인지(업데이트 후 [시작하기.bat] 다시 실행) 확인해 주세요.';
  }
  if (err.kind === 'oldver') return '노트북 프로그램이 예전 판입니다. 업데이트 후 [시작하기.bat]을 다시 실행해 주세요.';
  if (err.kind === 'timeout') return '노트북이 늦게 답합니다. 잠시 뒤 다시 눌러 주세요.';
  return err.message || '노트북이 오류를 돌려줬습니다.';
}

async function pullLogs() {
  if (!view.online) return;
  try {
    const res = await fetchLogs(view.logAfter);
    const rows = Array.isArray(res?.logs) ? res.logs : [];
    if (rows.length) {
      view.logLines = view.logLines.concat(rows).slice(-80);
      renderLogs();
    }
    if (typeof res?.last === 'number') view.logAfter = res.last;
  } catch (e) { /* 로그만 조용히 실패 */ }
}

/* ---------------- 그리기 ---------------- */
function renderAll() {
  if (!view.mounted) return;
  fillCfgInputs();
  renderRecent();
  renderConn();
  renderFlags();
  renderGauges();
  renderSocial();
  renderQuickLast();
  renderJobs();
  renderLogs();
  const ver = $('#pcAppVer');
  if (ver) ver.textContent = view.state?.version ? ` · 노트북 v${view.state.version}` : '';
}

function setConn(kind, text, sub) {
  const led = $('#pcLed');
  if (led) { led.className = `led ${kind}`; }
  const t = $('#pcConnText');
  if (t) t.textContent = text;
  if (sub !== undefined) { const s = $('#pcConnSub'); if (s) s.textContent = sub; }
}

function renderConn() {
  const help = $('#pcHelp');
  if (!hasCfg()) {
    setConn('off', '노트북 연결 전', '아래 [노트북 연결 설정]에 터널 주소와 열쇠를 넣어 주세요');
    if (help) { help.hidden = false; help.className = 'notice warn'; help.innerHTML = '<span>🔌</span><span>노트북 <b>PC 작업실</b>을 한 번 연결하면, 이 폰에서 영상 분석·블로그 소통·빠른 조회를 바로 시킬 수 있습니다.</span>'; }
    return;
  }
  if (!view.online) {
    setConn('off', '노트북에 닿지 않음', '주소가 바뀌었으면 아래 [노트북 연결 설정]에 새 주소를 넣어 주세요');
    const cfg = $('#pcCfg');
    if (cfg && hasCfg()) cfg.setAttribute('open', '');
    if (help) { help.hidden = false; help.className = 'notice bad'; help.innerHTML = `<span>⚠️</span><span>${esc(view.error || '노트북에 닿지 못했습니다.')}</span>`; }
    return;
  }
  const st = view.state || {};
  const login = st.login || {};
  const who = login.logged_in === true ? '네이버 로그인 유지' : login.logged_in === false ? '네이버 로그인 필요' : '로그인 미확인';
  const via = isLanUrl(loadCfg().url) ? '같은 와이파이(LAN)' : '원격(터널)';
  setConn(view.busy ? 'busy' : 'on', `노트북 연결됨 · v${esc(st.version || '?')}`, `${via} · ${esc(who)} · 확인 ${relDate(view.lastAt)}`);
  if (help) help.hidden = true;
}

function renderFlags() {
  const box = $('#pcFlags');
  if (!box) return;
  const st = view.state;
  if (!st) { box.innerHTML = ''; return; }
  const login = st.login || {};
  const tun = st.remote || {};
  const chips = [];
  chips.push(`<span class="pc-chip ${login.logged_in === true ? 'on' : login.logged_in === false ? 'bad' : ''}">${login.logged_in === true ? '🟢 네이버 로그인' : login.logged_in === false ? '🔴 네이버 로그인 필요' : '⚪ 로그인 미확인'}</span>`);
  chips.push(`<span class="pc-chip ${tun.running ? 'on' : ''}">${tun.running ? '🌐 원격 연결 켜짐' : '🌐 원격 연결 꺼짐'}</span>`);
  if (st.now) chips.push(`<span class="pc-chip">🕒 노트북 ${esc(String(st.now).slice(11, 16))}</span>`);
  box.innerHTML = chips.join('');
}

function renderGauges() {
  const st = view.state;
  const today = st?.today || {};
  const sum = st?.routine?.summary || {};
  const jobs = st?.jobs || [];
  const running = jobs.filter((j) => j.status === 'running' || j.status === 'queued').length;
  const set = (id, v) => { const el = $(id); if (el) el.textContent = v; };
  set('#pcGBlog', st ? fmtNum(today.blog || 0) : '-');
  set('#pcGPlace', st ? fmtNum(today.place || 0) : '-');
  set('#pcGRoutine', st ? `${sum.auto ?? '-'}/${sum.total ?? '-'}` : '-');
  set('#pcGRunning', st ? String(running) : '-');
}

function renderSocial() {
  const box = $('#pcSocialToday');
  if (!box) return;
  const s = view.state?.blog_social;
  if (!s) { box.innerHTML = '<span class="tiny muted">소통 기록을 불러오면 오늘 한도를 보여 드립니다.</span>'; return; }
  const t = s.today || {};
  const caps = s.caps?.safe || {};
  const row = (label, key) => {
    const used = Number(t[key] || 0);
    const cap = Number(caps[key] || 0);
    const pct = cap ? Math.min(100, Math.round((used / cap) * 100)) : 0;
    return `<div class="pc-bar"><span class="pc-bar-l">${label}</span>
      <span class="pc-bar-track"><i style="width:${pct}%"></i></span>
      <span class="pc-bar-v">${used}${cap ? ` / ${cap}` : ''}</span></div>`;
  };
  const total = s.total || {};
  box.innerHTML = `${row('내 글 대댓글', 'reply_my')}${row('이웃 댓글', 'neighbor_comment')}${row('이웃 신청', 'add_neighbor')}
    <div class="tiny muted mt6">누적 대댓글 ${fmtNum(total.replied || 0)} · 이웃 댓글 ${fmtNum(total.commented || 0)} · 이웃 ${fmtNum(total.neighbors || 0)}</div>`;
}

function renderQuickLast() {
  const st = view.state;
  const last = st?.last || {};
  const place = last.place;
  const soomgo = last.soomgo;
  const bc = last.bc;
  const fmt = (row) => row ? `${esc(String(row.at || ''))} · ${row.result?.ok === false ? '실패' : '완료'}` : '';
  const p = $('#pcPlaceLast'); if (p) p.textContent = place ? `${fmt(place)} ${place.result?.title ? `· ${place.result.title}` : ''}` : '최근 새소식 기록 없음';
  const s = $('#pcSoomgoLast'); if (s) s.textContent = soomgo ? `${fmt(soomgo)} · ${soomgo.result?.completion ?? ''}` : '점검 기록 없음';
  const b = $('#pcBcLast'); if (b) b.textContent = bc ? `${fmt(bc)} · ${bc.result?.logged_in ? '로그인됨' : bc.result?.message || ''}` : '로그인 확인 전';
  const m = $('#pcMonitorAt'); if (m) m.textContent = last.monitor ? `최근 점검 ${esc(String(last.monitor.at || ''))}` : '';
}

function renderJobs() {
  const box = $('#pcJobs');
  if (!box) return;
  const jobs = view.state?.jobs || [];
  if (!jobs.length) { box.innerHTML = '<div class="tiny muted">최근 작업이 없습니다.</div>'; return; }
  box.innerHTML = jobs.slice(0, 6).map((j) => {
    const cls = j.status === 'done' ? 'on' : j.status === 'error' ? 'bad' : 'busy';
    const label = j.status === 'done' ? '완료' : j.status === 'error' ? '실패' : j.status === 'running' ? '실행 중' : '대기';
    const msg = j.status === 'error' ? esc(j.error || '') : '';
    return `<div class="pc-job"><span class="pc-chip ${cls}">${label}</span>
      <span class="pc-job-t">${esc(j.title || j.kind || '작업')}</span>
      <span class="pc-job-s">${esc(j.started || '')}</span>
      ${msg ? `<div class="pc-job-e">${msg}</div>` : ''}</div>`;
  }).join('');
}

function renderLogs() {
  const box = $('#pcLog');
  if (!box) return;
  if (!view.logLines.length) { box.innerHTML = '<span class="tiny muted">로그를 기다리는 중…</span>'; return; }
  const near = view.logLines.slice(-40);
  box.innerHTML = near.map((l) => `<div class="ln ${l.level === 'error' ? 'e' : l.level === 'warn' ? 'w' : ''}"><span class="t">${esc(l.time || '')}</span><span class="m">${esc(l.msg || '')}</span></div>`).join('');
  box.scrollTop = box.scrollHeight;
}

/* ---------------- 실행 ---------------- */
async function onAction(act, btn) {
  if (!act) return;
  if (!hasCfg()) { toast('먼저 노트북 주소·열쇠를 넣어 주세요'); $('#pcCfg')?.setAttribute('open', ''); return; }
  if (!view.online) { toast('노트북에 먼저 연결해 주세요'); refresh({ quiet: false }); return; }
  try {
    if (act === 'video') return await runVideo(btn);
    if (act === 'social-dry') return await runSocial(true, btn);
    if (act === 'social-run') return await runSocial(false, btn);
    if (act === 'social-status') return await showSocialStatus(btn);
    if (act === 'soomgo-status') return await showSoomgo(btn);
    if (act === 'bc-status') return await runBcStatus(btn);
    if (act === 'bc-search') return await runBcSearch(btn);
    if (act === 'monitor') return await runMonitor(btn);
    if (act === 'place-last') return showPlaceLast();
    if (act === 'profit-run') return await runProfit(btn, false);
    if (act === 'profit-issue') return await runProfit(btn, true);
    if (act === 'carousel-run') return await runCarousel(btn);
    if (act === 'blog-home') return await runBlog(btn, '홈피드', false);
    if (act === 'blog-search') return await runBlog(btn, '검색', false);
    if (act === 'blog-draft') return await runBlog(btn, '홈피드', true);
    if (act === 'badge-run') return await runBadge(btn);
  } catch (err) {
    toast(errText(err), 3200);
    setBusy(false, btn);
  }
}

function setBusy(on, btn, text) {
  view.busy = on ? (text || '작업') : '';
  if (btn) {
    btn.disabled = on;
    if (on) { btn.dataset.label = btn.textContent; btn.textContent = '…'; }
    else if (btn.dataset.label) { btn.textContent = btn.dataset.label; delete btn.dataset.label; }
  }
  renderConn();
  schedule();
}

function out(id, html) {
  const el = $(id);
  if (!el) return;
  el.innerHTML = html;
  el.classList.add('show');
}

function progressHtml(title, job) {
  const line = job ? `${esc(job.status === 'running' ? '실행 중' : job.status === 'queued' ? '대기' : job.status)} · ${esc(job.started || '')}` : '시작하는 중…';
  return `<div class="notice mt10"><span class="spin"></span><span><b>${esc(title)}</b><br><span class="tiny muted">${line}</span></span></div>`;
}

async function jobFlow({ path, body, label, outSel, btn, render }) {
  setBusy(true, btn, label);
  out(outSel, progressHtml(label, null));
  try {
    const id = await startJob(path, body);
    const job = await waitJob(id, (j) => out(outSel, progressHtml(label, j)));
    const oc = jobOutcome(job);
    if (oc.status === 'error') {
      out(outSel, `<div class="notice bad mt10"><span>⚠️</span><span><b>${esc(label)} 실패</b><br>${esc(oc.error || '노트북이 이유를 알려주지 않았습니다.')}</span></div>`);
    } else {
      out(outSel, render(oc));
    }
    await refresh({ quiet: true });
    return oc;
  } finally {
    setBusy(false, btn);
  }
}

/* ① 영상 분석 */
async function runVideo(btn) {
  const url = ($('#pcVideoUrl')?.value || '').trim();
  if (!url) { toast('유튜브 주소를 넣어 주세요'); return; }
  await jobFlow({
    path: '/api/analyze/video', body: { url, thumbnail: true, cookies: true },
    label: '영상 분석', outSel: '#pcVideoOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      const a = r.analysis || {};
      const v = r.video || {};
      const hooks = a.hook || {};
      const beats = Array.isArray(a.structure) ? a.structure : [];
      const applies = Array.isArray(a.apply) ? a.apply : [];
      return `
      <div class="card mt10" style="background:var(--surface-2)">
        <div class="tiny muted">${esc(v.channel || '')} ${v.length ? `· ${esc(v.length)}` : ''} ${v.views ? `· 조회 ${fmtNum(v.views)}` : ''}</div>
        <h4 class="mt6">${esc(v.title || '분석 완료')}</h4>
        ${a.one_line ? `<div class="notice good mt10"><span>💡</span><span><b>한 줄 결론</b><br>${esc(a.one_line)}</span></div>` : ''}
        ${hooks.first_5s ? `<div class="mt10"><b class="small">첫 5초 훅</b><div class="tiny">${esc(hooks.first_5s)}</div>${hooks.why ? `<div class="tiny muted">${esc(hooks.why)}</div>` : ''}</div>` : ''}
        ${beats.length ? `<div class="mt10"><b class="small">구조</b><ul class="pc-list">${beats.slice(0, 8).map((b) => `<li><span class="pc-beat">${esc(b.time || '')}</span> ${esc(b.beat || '')} — ${esc(b.what || '')}</li>`).join('')}</ul></div>` : ''}
        ${applies.length ? `<div class="mt10"><b class="small">우리 채널 적용안</b><ul class="pc-list">${applies.slice(0, 6).map((x) => `<li><b>${esc(x.channel || '')}</b> — ${esc(x.what || '')}${x.how ? `<div class="tiny muted">${esc(x.how)}</div>` : ''}</li>`).join('')}</ul></div>` : ''}
        ${a.next_action ? `<div class="tiny mt10">다음 할 일: ${esc(a.next_action)}</div>` : ''}
        <div class="tiny muted mt10">결과 파일은 노트북 output 폴더에 저장됐습니다.</div>
      </div>`;
    }
  });
}

/* ② 블로그 소통 */
async function runSocial(dry, btn) {
  if (!dry) {
    const now = Date.now();
    if (!view.confirmSocial || now - view.confirmSocial > 8000) {
      view.confirmSocial = now;
      const b = $('#pcSocialRun');
      if (b) { b.textContent = '한 번 더 누르면 실제 실행'; }
      toast('실제로 댓글·이웃 신청을 남깁니다. 8초 안에 한 번 더 눌러 주세요.', 3600);
      setTimeout(() => { const x = $('#pcSocialRun'); if (x) x.textContent = '실제 실행'; }, 8200);
      return;
    }
    view.confirmSocial = 0;
    const b = $('#pcSocialRun'); if (b) b.textContent = '실제 실행';
  }
  await jobFlow({
    path: '/api/blog/social/run-all', body: { dry_run: !!dry },
    label: dry ? '블로그 소통 미리보기' : '블로그 소통 실행', outSel: '#pcSocialOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      const steps = Array.isArray(r.steps) ? r.steps : [];
      const label = { reply_my: '내 글 대댓글', neighbor_comment: '이웃 댓글', add_neighbor: '이웃 신청' };
      const errs = Array.isArray(r.errors) ? r.errors : [];
      const targetAll = steps.reduce((a, s) => a + (s.targets || 0), 0);
      const rows = steps.map((s) => `<div class="pc-job"><span class="pc-chip ${s.ok ? 'on' : 'bad'}">${s.ok ? '완료' : '실패'}</span>
        <span class="pc-job-t">${esc(label[s.kind] || s.kind || '작업')}${r.dry_run ? ` · 대상 ${fmtNum(s.targets || 0)}곳` : ` · 남김 ${fmtNum(s.posted || 0)} / 대상 ${fmtNum(s.targets || 0)}`}</span></div>`).join('');
      if (!steps.length) {
        return `<div class="notice mt10"><span>🤝</span><span>${esc(r.note || '노트북이 결과를 보내지 않았습니다.')}</span></div>`;
      }
      if (r.dry_run) {
        return `<div class="notice mt10"><span>👀</span><span><b>미리보기 — 실제로 누르지 않았습니다</b><br>대상 ${fmtNum(targetAll)}곳</span></div>${rows}`;
      }
      return `<div class="notice ${r.ok === false ? 'bad' : 'good'} mt10"><span>✅</span><span><b>${r.ok === false ? '일부 실패' : '실행했습니다'}</b><br>남긴 곳 ${fmtNum(r.posted || 0)} · 대상 ${fmtNum(targetAll)}${errs.length ? `<br><span class="tiny">오류: ${esc(String(errs[0]).slice(0, 160))}</span>` : ''}</span></div>${rows}`;
    }
  });
  renderSocial();
}

async function showSocialStatus(btn) {
  setBusy(true, btn, '현황');
  try {
    const s = await call('/api/blog/social/status', { timeout: 9000 });
    view.state = { ...(view.state || {}), blog_social: s };
    renderSocial();
    const recent = (s.recent || []).slice(0, 5);
    out('#pcSocialOut', `<div class="mt10">${recent.length ? recent.map((r) => `<div class="pc-job"><span class="pc-chip">${esc(r.kind || '')}</span><span class="pc-job-t">${esc(r.who || '')} ${esc(String(r.text || '').slice(0, 40))}</span><span class="pc-job-s">${esc(String(r.at || '').slice(5, 16))}</span></div>`).join('') : '<span class="tiny muted">최근 기록이 없습니다.</span>'}</div>`);
  } catch (err) {
    toast(errText(err), 3000);
  } finally {
    setBusy(false, btn);
  }
}

/* ③ 빠른 조회 */
async function showSoomgo(btn) {
  setBusy(true, btn, '숨고');
  try {
    const s = await call('/api/soomgo/status', { timeout: 12000 });
    const profile = s.profile || 'https://soomgo.com/profile/users/19067175';
    out('#pcQuickOut', `<div class="notice mt10"><span>🏷️</span><span><b>숨고 최근 점검</b><br>
      ${esc(s.message || s.note || '기록을 읽었습니다.')}${s.at ? ` <span class="tiny muted">· ${esc(s.at)}</span>` : ''}
      <br><a href="${esc(profile)}" target="_blank" rel="noopener">공개 프로필 열기</a></span></div>`);
  } catch (err) { toast(errText(err), 3000); }
  finally { setBusy(false, btn); }
}

async function runBcStatus(btn) {
  await jobFlow({
    path: '/api/affiliate/naver/status', body: {}, label: '브랜드커넥트 로그인 확인',
    outSel: '#pcQuickOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      return `<div class="notice ${r.ok === false ? 'bad' : 'good'} mt10"><span>🛍️</span><span><b>브랜드커넥트 ${r.logged_in ? '로그인됨' : '확인 필요'}</b><br>${esc(r.message || r.note || '')}</span></div>`;
    }
  });
}

async function runBcSearch(btn) {
  const keyword = ($('#pcBcKeyword')?.value || '').trim();
  if (!keyword) { toast('검색어를 넣어 주세요'); return; }
  await jobFlow({
    path: '/api/affiliate/naver/search', body: { keyword, limit: 10 },
    label: '브랜드커넥트 상품 검색', outSel: '#pcQuickOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      const items = Array.isArray(r.items) ? r.items : [];
      if (!items.length) return `<div class="notice mt10"><span>🔎</span><span>${esc(r.note || '검색 결과가 비었습니다.')}</span></div>`;
      return `<div class="mt10"><div class="tiny muted mb6">“${esc(r.keyword || keyword)}” ${fmtNum(r.count || items.length)}개</div>
        ${items.map((p) => `<div class="pc-prod"><b>${esc(p.name || '')}</b>
          <span class="pc-prod-p">${p.price ? `${fmtNum(p.price)}원` : ''}</span>
          <span class="tiny muted">${p.commission_rate ? `수수료 ${p.commission_rate}%` : ''}${p.expected_profit ? ` · 예상 ${fmtNum(p.expected_profit)}원` : ''}</span></div>`).join('')}</div>`;
    }
  });
}

async function runMonitor(btn) {
  await jobFlow({
    path: '/api/monitor/run', body: {}, label: '16곳 노출 점검', outSel: '#pcQuickOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      const rows = Array.isArray(r.rows) ? r.rows : [];
      const bad = rows.filter((x) => x.status && x.status !== '정상').length;
      return `<div class="mt10"><div class="tiny muted mb6">${rows.length}곳 확인 · 정상 ${rows.length - bad} · 주의 ${bad}</div>
        ${rows.slice(0, 16).map((x) => `<div class="pc-job"><span class="pc-chip ${x.status === '정상' ? 'on' : 'bad'}">${esc(x.status || '')}</span>
          <span class="pc-job-t">${esc(x.name || '')}<div class="tiny muted">${esc(String(x.detail || x.note || '').slice(0, 70))}</div></span></div>`).join('')}</div>`;
    }
  });
}

/* ④ 돈 되는 작업 — 수익 상품·캐러셀·원고·가격 배지 */
function fileUrl(path) {
  const cfg = loadCfg();
  if (!cfg.url || !path) return '';
  const base = normUrl(cfg.url).url.replace(/\/+$/, '');
  return `${base}/api/file?path=${encodeURIComponent(path)}&token=${encodeURIComponent(cfg.token)}`;
}

function earnFields(ids) {
  const out = {};
  ids.forEach((id) => {
    const el = $(`#${id}`);
    if (el) out[id] = (el.value || '').trim();
  });
  return out;
}

function copyRow(text, label) {
  if (!text) return '';
  return `<button class="btn btn-sm btn-ghost" type="button" data-copytext="${esc(text)}">${esc(label || '복사')}</button>`;
}

async function runProfit(btn, issue) {
  const kw = ($('#pcProfitKw')?.value || '').trim();
  if (!kw) { toast('상품 검색어를 넣어 주세요'); return; }
  const fields = {
    keyword: kw,
    max_price: ($('#pcProfitMax')?.value || '').trim(),
    min_rate: ($('#pcProfitRate')?.value || '').trim(),
    min_reviews: ($('#pcProfitRev')?.value || '').trim(),
    limit: '15',
    issue: issue ? '발급' : '미리보기',
    issue_count: '3'
  };
  await jobFlow({
    path: '/api/plugins/connect_profit/run', body: { fields },
    label: issue ? '수익 상품 링크 발급' : '수익 상품 찾기', outSel: '#pcProfitOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      const rows = Array.isArray(r.rows) ? r.rows : [];
      if (r.ok === false) {
        return `<div class="notice bad mt10"><span>🛍️</span><span>${esc(r.message || '결과를 받지 못했습니다.')}</span></div>`;
      }
      const head = `<div class="notice good mt10"><span>💰</span><span><b>${esc(r.keyword || kw)}</b><br>${esc(r.summary || r.message || '')}</span></div>`;
      if (!rows.length) return `${head}${r.note ? `<div class="hint mt6">${esc(r.note)}</div>` : ''}`;
      const list = rows.map((p) => `<div class="pc-prod"><b>${esc(p.name || '')}</b>
        <span class="pc-prod-p">${p.price ? `${fmtNum(p.price)}원` : ''}</span>
        <span class="tiny muted">${p.commission_rate ? `수수료 ${p.commission_rate}%` : ''}${p.profit ? ` · 예상 ${fmtNum(p.profit)}원` : ''}${p.reviews != null ? ` · 리뷰 ${fmtNum(p.reviews)}` : ''}</span>
        ${p.link ? `<div class="tiny mt6"><a href="${esc(p.link)}" target="_blank" rel="noopener">${esc(p.link)}</a></div>` : ''}</div>`).join('');
      const issued = Array.isArray(r.issued) ? r.issued : [];
      const issuedHtml = issued.length ? `<div class="mt10"><b class="small">발급한 링크</b>${issued.map((x) => `<div class="pc-job"><span class="pc-chip ${x.link ? 'on' : 'bad'}">${x.link ? '발급' : '실패'}</span><span class="pc-job-t">${esc((x.name || '').slice(0, 30))}${x.link ? `<div class="tiny"><a href="${esc(x.link)}" target="_blank" rel="noopener">${esc(x.link)}</a></div>` : `<div class="tiny muted">${esc(x.message || x.error || '')}</div>`}</span>${x.link ? copyRow(x.link, '복사') : ''}</div>`).join('')}</div>` : '';
      const tail = `${r.note ? `<div class="hint mt6">${esc(r.note)}</div>` : ''}
        <div class="hint mt6">${esc(r.issued_note || '')}${r.csv_path ? `<br>표 저장: ${esc(r.csv_path)}` : ''}</div>`;
      return `${head}<div class="mt10">${list}</div>${issuedHtml}${tail}`;
    }
  });
}

async function runCarousel(btn) {
  const topic = ($('#pcCarTopic')?.value || '').trim();
  if (!topic) { toast('주제나 상품 이름을 넣어 주세요'); return; }
  const fields = {
    topic,
    points: ($('#pcCarPoints')?.value || '').trim(),
    cta: ($('#pcCarCta')?.value || '').trim(),
    size: '1080x1350',
    brand: '반짝반짝홈케어'
  };
  await jobFlow({
    path: '/api/plugins/carousel_maker/run', body: { fields },
    label: '캐러셀 10장 만들기', outSel: '#pcCarOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      if (r.ok === false) {
        return `<div class="notice bad mt10"><span>🖼️</span><span>${esc(r.message || r.error || '만들지 못했습니다.')}</span></div>`;
      }
      const imgs = Array.isArray(r.images) ? r.images : [];
      const tags = Array.isArray(r.hashtags) ? r.hashtags : [];
      const grid = imgs.length ? `<div class="pc-car-grid">${imgs.map((p) => `<a href="${esc(fileUrl(p))}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(fileUrl(p))}" alt=""></a>`).join('')}</div>` : '';
      return `<div class="notice good mt10"><span>🖼️</span><span><b>${esc(r.message || '만들었습니다')}</b><br><span class="tiny">${esc(r.topic || topic)}</span></span></div>
        ${grid}
        <div class="row mt10">${r.zip ? `<a class="btn btn-sm" href="${esc(fileUrl(r.zip))}" target="_blank" rel="noopener">ZIP 내려받기</a>` : ''}${copyRow(r.caption_text || r.caption || '', '캡션 복사')}</div>
        ${r.caption ? `<div class="mt10"><b class="small">캡션</b><div class="tiny" style="white-space:pre-wrap">${esc(r.caption)}</div></div>` : ''}
        ${tags.length ? `<div class="mt10"><b class="small">해시태그 ${tags.length}개</b><div class="tiny muted">${esc(tags.map((t) => `#${t}`).join(' '))}</div></div>` : ''}
        ${r.pinned ? `<div class="mt10"><b class="small">고정댓글</b><div class="tiny">${esc(r.pinned)}</div>${copyRow(r.pinned, '댓글 복사')}</div>` : ''}`;
    }
  });
}

async function runBlog(btn, mode, save) {
  const topic = ($('#pcBlogTopic')?.value || '').trim();
  if (!topic) { toast('주제를 넣어 주세요'); return; }
  const fields = {
    topic,
    keywords: ($('#pcBlogKw')?.value || '').trim(),
    mode,
    save: save ? '임시저장' : '미리보기'
  };
  await jobFlow({
    path: '/api/plugins/blog_homefeed/run', body: { fields },
    label: save ? '홈피드 원고 + 임시저장' : `${mode} 원고`, outSel: '#pcBlogOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      if (r.ok === false || !r.body) {
        return `<div class="notice bad mt10"><span>✍️</span><span>${esc(r.message || r.error || '원고를 받지 못했습니다.')}</span></div>`;
      }
      const tags = Array.isArray(r.tags) ? r.tags : [];
      const notes = Array.isArray(r.photo_notes) ? r.photo_notes : [];
      return `<div class="notice good mt10"><span>✍️</span><span><b>${esc(r.title || '')}</b><br><span class="tiny">${esc(r.mode || mode)} · ${fmtNum(r.char_count || 0)}자${r.saved ? ' · 임시저장 완료' : ''}</span></span></div>
        ${r.first3 ? `<div class="mt10"><b class="small">첫 3줄</b><div class="tiny" style="white-space:pre-wrap">${esc(r.first3)}</div></div>` : ''}
        <div class="mt10"><b class="small">본문</b><div class="tiny" style="white-space:pre-wrap;max-height:260px;overflow:auto">${esc(r.body)}</div></div>
        ${tags.length ? `<div class="mt10"><b class="small">태그 ${tags.length}개</b><div class="tiny muted">${esc(tags.map((t) => `#${t}`).join(' '))}</div></div>` : ''}
        ${notes.length ? `<div class="mt10"><b class="small">사진 방향</b><ul class="pc-list">${notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul></div>` : ''}
        <div class="row mt10">${copyRow(r.title || '', '제목 복사')}${copyRow(r.body || '', '본문 복사')}${copyRow((r.tags || []).map((t) => `#${t}`).join(' '), '태그 복사')}</div>
        ${r.save_note ? `<div class="hint mt6">${esc(r.save_note)}</div>` : ''}`;
    }
  });
}

async function runBadge(btn) {
  const fields = {
    video: ($('#pcBadgeVideo')?.value || '').trim() || 'latest',
    list_price: ($('#pcBadgeList')?.value || '').trim(),
    sale_price: ($('#pcBadgeSale')?.value || '').trim(),
    hook1: ($('#pcBadgeHook1')?.value || '').trim(),
    hook2: ($('#pcBadgeHook2')?.value || '').trim(),
    ending: '여러분은 어떻게 생각하세요?'
  };
  if (!fields.sale_price) { toast('할인가를 넣어 주세요'); return; }
  await jobFlow({
    path: '/api/plugins/shorts_badge/run', body: { fields },
    label: '쇼츠 가격 배지 얹기', outSel: '#pcBadgeOut', btn,
    render: (oc) => {
      const r = oc.result || {};
      if (r.ok === false || !r.video) {
        return `<div class="notice bad mt10"><span>🏷️</span><span>${esc(r.message || r.error || '영상을 만들지 못했습니다.')}</span></div>`;
      }
      return `<div class="notice good mt10"><span>🏷️</span><span><b>${esc(r.message || '완성했습니다')}</b><br><span class="tiny">${esc(r.video || '')}</span></span></div>
        <div class="row mt10"><a class="btn btn-sm btn-primary" href="${esc(fileUrl(r.video))}" target="_blank" rel="noopener">결과 영상 열기</a>${copyRow(r.video || '', '경로 복사')}</div>`;
    }
  });
}

function showPlaceLast() {
  const place = view.state?.last?.place;
  if (!place) { out('#pcQuickOut', '<div class="notice mt10"><span>🏠</span><span>아직 새소식 실행 기록이 없습니다. 노트북 화면에서 실행하면 여기에 남습니다.</span></div>'); return; }
  const r = place.result || {};
  out('#pcQuickOut', `<div class="notice mt10"><span>🏠</span><span><b>스마트플레이스 최근 실행</b><br>
    ${esc(place.at || '')} · ${r.ok === false ? '실패' : '완료'}${r.title ? `<br>${esc(r.title)}` : ''}${r.error ? `<br><span class="tiny">${esc(String(r.error).slice(0, 200))}</span>` : ''}</span></div>`);
}


/* ---------------- 📱 간편 연결 (QR · 1줄 코드 · 같은 와이파이 · 최근 연결) ---------------- */
function qcNote(text, cls) {
  const el = $('#pcQuickHint');
  if (!el) return;
  el.textContent = text || '';
  el.style.color = cls === 'bad' ? '#e5484d' : (cls === 'good' ? '#22c55e' : '');
}

function renderRecent() {
  const box = $('#pcRecent');
  if (!box) return;
  const rows = listRecent();
  box.innerHTML = rows.length
    ? '<div class="tiny muted">최근 연결 (눌러서 바로 연결)</div>' + rows.map((r, i) => {
        const when = String(r.at || '').replace('T', ' ').slice(5, 16);
        const via = isLanUrl(r.url) ? '같은 와이파이' : '원격(터널)';
        const host = (() => { try { return new URL(r.url).host; } catch (e) { return r.url; } })();
        return `<div><button class="btn btn-sm" type="button" data-recent="${i}" style="text-align:left;width:100%;margin-top:4px">
            <b>${esc(r.name || host)}</b> <span class="tiny muted">· ${via} · ${when}</span></button></div>`;
      }).join('') + '<div class="row mt6"><button class="btn btn-sm btn-ghost" id="pcRecentClear" type="button">최근 연결 지우기</button></div>'
    : '<div class="tiny muted">아직 저장된 연결이 없습니다.</div>';
  const hint = $('#pcQuickHint');
  if (hint && !hint.textContent.trim()) {
    hint.textContent = hasNativeBridge()
      ? '앱(반짝반짝 PC작업실)입니다 — [📷 QR 스캔]으로 노트북 화면의 QR을 찍거나, 같은 와이파이면 [📡 PC 찾기] 뒤 6자리 코드를 넣으세요.'
      : '브라우저에서는 [📋 1줄 코드 붙여넣기] 또는 아래 [주소·열쇠]를 쓰세요. 같은 와이파이 자동 찾기·QR 스캔은 폰 앱(반짝반짝 PC작업실)에서 바로 됩니다.';
  }
  const qrBtn = $('#pcQrScan'); if (qrBtn) qrBtn.hidden = !hasNativeBridge();
}

async function applyConnResult(res, how) {
  view.autoTried = false;
  fillCfgInputs(); renderRecent();
  toast(`연결됐습니다 ✅ (${how || (isLanUrl(res.url) ? '같은 와이파이' : '원격')})`);
  await refresh({ quiet: true });
}

async function quickCode(text) {
  const raw = String(text || '').trim();
  if (!raw) { toast('1줄 연결코드를 붙여넣어 주세요'); const b = $('#pcPasteBox'); if (b) b.hidden = false; return; }
  qcNote('연결코드로 노트북을 찾는 중…');
  try {
    const res = await connectWithCode(raw);
    qcNote('연결됐습니다.', 'good');
    await applyConnResult(res, res.via === 'lan' ? '같은 와이파이' : '원격');
  } catch (err) { qcNote(errText(err), 'bad'); toast(errText(err), 3200); }
}

async function quickQr() {
  if (!hasNativeBridge()) { toast('QR 스캔은 폰 앱(반짝반짝 PC작업실)에서 됩니다'); return; }
  qcNote('카메라로 노트북 화면의 QR을 비춰 주세요…');
  const text = await nativeScanQr();
  if (!text) { qcNote('QR 스캔을 취소했습니다.'); return; }
  await quickCode(text);
}

async function quickLan() {
  if (!hasNativeBridge()) {
    qcNote('같은 와이파이 자동 찾기는 폰 앱에서 됩니다. 지금은 1줄 코드를 붙여넣어 주세요.', 'bad');
    const b = $('#pcPasteBox'); if (b) b.hidden = false;
    return;
  }
  qcNote('같은 와이파이에서 노트북을 찾는 중… (최대 15초)');
  const hosts = await nativeScanLan();
  if (!hosts.length) { qcNote('같은 와이파이에서 노트북을 찾지 못했습니다. 노트북 [시작하기.bat]이 켜져 있고 같은 와이파이인지 확인해 주세요.', 'bad'); return; }
  const rows = listRecent(); const cfg = loadCfg();
  const tokens = Array.from(new Set([cfg.token, ...rows.map((r) => r.token)].filter(Boolean)));
  for (const t of tokens) {
    for (const h of hosts) {
      const st = await probeUrl(h, t, 5000);
      if (st) { saveCfg(h, t, { lan: hosts, via: 'lan' }); await applyConnResult({ url: h }, '같은 와이파이'); return; }
    }
  }
  view.lanHosts = hosts;
  const box = $('#pcPairBox'); if (box) box.hidden = false;
  const ph = $('#pcPairHint'); if (ph) ph.textContent = `노트북 ${hosts.length}대를 찾았습니다 — 노트북 화면의 6자리 코드를 넣어 주세요.`;
  const inp = $('#pcPairCode'); if (inp) { inp.value = ''; inp.focus(); }
  qcNote('노트북을 찾았습니다. 6자리 짝짓기 코드를 넣어 주세요.');
}

async function quickPair() {
  const hosts = (view.lanHosts && view.lanHosts.length) ? view.lanHosts : [];
  const code = ($('#pcPairCode')?.value || '').replace(/[^0-9]/g, '');
  if (!hosts.length) { toast('먼저 [📡 같은 와이파이 PC 찾기]를 눌러 주세요'); return; }
  if (code.length !== 6) { toast('6자리 코드를 넣어 주세요'); return; }
  qcNote('짝짓기 코드를 확인하는 중…');
  let lastErr = null;
  for (const h of hosts) {
    try {
      const res = await pairWithCode(h, code);
      const box = $('#pcPairBox'); if (box) box.hidden = true;
      const inp = $('#pcPairCode'); if (inp) inp.value = '';
      qcNote('짝짓기 완료 — 연결됐습니다.', 'good');
      await applyConnResult(res, '같은 와이파이');
      return;
    } catch (e) { lastErr = e; }
  }
  qcNote(lastErr ? errText(lastErr) : '짝짓기에 실패했습니다.', 'bad');
  toast(lastErr ? errText(lastErr) : '짝짓기 실패', 3200);
}

async function useRecent(i) {
  const r = listRecent()[i];
  if (!r) return;
  qcNote('저장된 연결로 다시 연결하는 중…');
  const st = await probeUrl(r.url, r.token, 6000);
  if (st) { saveCfg(r.url, r.token, { lan: r.lan, name: r.name, via: isLanUrl(r.url) ? 'lan' : 'tunnel' }); await applyConnResult({ url: r.url }); return; }
  qcNote('저장된 주소에 닿지 못했습니다 — 같은 와이파이면 [📡 PC 찾기]를 눌러 보세요.', 'bad');
}
