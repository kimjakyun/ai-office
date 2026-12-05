import os
import threading
import time
from datetime import datetime
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from apscheduler.schedulers.background import BackgroundScheduler
import uvicorn

from modules.ai_writer import (
    load_config,
    save_config,
    generate_blog_post,
    generate_shorts_script,
)
from modules.naver_blog import open_naver_login_window, post_naver_blog
from modules.shorts_factory import build_shorts_video

app = FastAPI(title="AI Office PC Worker")

LOGS: list[str] = []
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
SCHEDULER = BackgroundScheduler()


def add_log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    with LOCK:
        LOGS.append(line)
        if len(LOGS) > 200:
            LOGS.pop(0)
    print(line, flush=True)


class ConfigUpdate(BaseModel):
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    tts_voice: str = "ko-KR-InJoonNeural"
    blog_mode: str = "draft"
    schedule_enabled: bool = False
    schedule_blog_time: str = "06:00"
    schedule_shorts_time: str = "07:00"


class BlogRunReq(BaseModel):
    topic: str
    publish: bool = False


class ShortsRunReq(BaseModel):
    topic: str
    channel_type: str = "30s_issue"


def _run_blog_job(job_id: str, topic: str, publish: bool):
    try:
        JOBS[job_id]["status"] = "running"
        add_log(f"📝 블로그 자동 작성 시작: {topic}")
        post = generate_blog_post(topic, style="naver")
        add_log(f"✅ AI 원고 완성: {post['title']}")
        res = post_naver_blog(
            title=post["title"],
            body=post["body"],
            tags=post.get("tags", []),
            publish=publish,
            log_fn=add_log,
        )
        JOBS[job_id]["status"] = "done"
        JOBS[job_id]["result"] = {"title": post["title"], **res}
        add_log(f"🎉 네이버 블로그 작업 완료 ({res['status']})")
    except Exception as e:
        JOBS[job_id]["status"] = "error"
        JOBS[job_id]["error"] = str(e)
        add_log(f"❌ 블로그 오류: {e}")


def _run_shorts_job(job_id: str, topic: str, channel_type: str):
    try:
        JOBS[job_id]["status"] = "running"
        cfg = load_config()
        add_log(f"🎬 쇼츠 자동 제작 시작: {topic}")
        script = generate_shorts_script(topic, channel_type=channel_type)
        add_log(f"✅ 대본 완성: {script['title']} ({len(script.get('scenes', []))}장면)")
        mp4_path = build_shorts_video(
            script, voice=cfg.get("tts_voice", "ko-KR-InJoonNeural"), log_fn=add_log
        )
        JOBS[job_id]["status"] = "done"
        JOBS[job_id]["result"] = {"title": script["title"], "mp4": mp4_path}
        add_log(f"🎉 쇼츠 제작 완료: {mp4_path}")
    except Exception as e:
        JOBS[job_id]["status"] = "error"
        JOBS[job_id]["error"] = str(e)
        add_log(f"❌ 쇼츠 오류: {e}")


@app.get("/", response_class=HTMLResponse)
def index():
    return HTML_PAGE


@app.get("/api/status")
def status():
    return {"logs": LOGS[-60:], "jobs": list(JOBS.values())[-10:], "config": load_config()}


@app.post("/api/config")
def update_config(req: ConfigUpdate):
    save_config(req.model_dump())
    add_log("⚙️ 설정 저장 완료")
    _reload_schedule()
    return {"ok": True}


@app.post("/api/naver/login")
def naver_login(bg: BackgroundTasks):
    add_log("🔐 네이버 로그인 창을 여는 중입니다. 노트북 화면에서 직접 로그인해 주세요.")
    bg.add_task(open_naver_login_window)
    return {"ok": True}


@app.post("/api/run/blog")
def run_blog(req: BlogRunReq, bg: BackgroundTasks):
    if not req.topic.strip():
        raise HTTPException(400, "주제를 입력해 주세요.")
    job_id = f"blog_{int(time.time())}"
    JOBS[job_id] = {"id": job_id, "type": "blog", "topic": req.topic, "status": "queued"}
    bg.add_task(_run_blog_job, job_id, req.topic.strip(), req.publish)
    return {"job_id": job_id}


@app.post("/api/run/shorts")
def run_shorts(req: ShortsRunReq, bg: BackgroundTasks):
    if not req.topic.strip():
        raise HTTPException(400, "주제를 입력해 주세요.")
    job_id = f"shorts_{int(time.time())}"
    JOBS[job_id] = {"id": job_id, "type": "shorts", "topic": req.topic, "status": "queued"}
    bg.add_task(_run_shorts_job, job_id, req.topic.strip(), req.channel_type)
    return {"job_id": job_id}


def _reload_schedule():
    SCHEDULER.remove_all_jobs()
    cfg = load_config()
    if cfg.get("schedule_enabled"):
        bh, bm = cfg.get("schedule_blog_time", "06:00").split(":")
        SCHEDULER.add_job(
            lambda: _run_blog_job(
                f"sched_blog_{int(time.time())}",
                "대전 세종 에어컨 청소 전문가가 알려주는 겨울철 실내 공기 관리 팁",
                cfg.get("blog_mode") == "publish",
            ),
            "cron",
            hour=int(bh),
            minute=int(bm),
            id="daily_blog",
        )
        add_log(f"⏰ 매일 {bh}:{bm} 블로그 자동 예약 활성화됨")


@app.on_event("startup")
def on_startup():
    if not SCHEDULER.running:
        SCHEDULER.start()
    _reload_schedule()
    add_log("🚀 AI Office PC 자동화 공장 준비 완료! (http://127.0.0.1:8787)")


HTML_PAGE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI 비서실 PC 자동화 공장</title>
<style>
  body { font-family: -apple-system, BlinkMacSystemFont, "Malgun Gothic", sans-serif; background:#0f172a; color:#f1f5f9; margin:0; padding:18px; }
  .wrap { max-width: 820px; margin: 0 auto; }
  h1 { font-size: 22px; margin: 0 0 6px; }
  .sub { color:#94a3b8; font-size: 13px; margin-bottom: 18px; }
  .card { background:#1e293b; border:1px solid #334155; border-radius: 14px; padding: 16px; margin-bottom: 14px; }
  .card h2 { font-size: 16px; margin: 0 0 12px; color:#38bdf8; }
  label { display:block; font-size: 12px; color:#cbd5e1; margin: 8px 0 4px; }
  input, select { width:100%; box-sizing:border-box; padding:10px 12px; border-radius:8px; border:1px solid #475569; background:#0f172a; color:#f8fafc; font-size:14px; }
  .row { display:flex; gap:8px; margin-top:10px; flex-wrap:wrap; }
  button { padding:11px 16px; border:none; border-radius:9px; font-weight:700; font-size:14px; cursor:pointer; }
  .btn-primary { background:#0ea5e9; color:#fff; }
  .btn-green { background:#10b981; color:#fff; }
  .btn-amber { background:#f59e0b; color:#111827; }
  .btn-gray { background:#475569; color:#fff; }
  .logs { background:#020617; border:1px solid #1e293b; border-radius:10px; padding:12px; height:220px; overflow-y:auto; font-family:monospace; font-size:12px; line-height:1.55; color:#a7f3d0; white-space:pre-wrap; }
</style>
</head>
<body>
<div class="wrap">
  <h1>🤖 AI 비서실 · 노트북 24시간 자동화 공장</h1>
  <div class="sub">버튼 한 번으로 블로그 작성/등록, 쇼츠 음성·영상 조립까지 무료로 자동 처리합니다.</div>

  <div class="card">
    <h2>1. 기본 연결 설정 (최초 1회)</h2>
    <label>AI API 주소 (APInex / OpenAI 호환)</label>
    <input id="baseUrl" placeholder="https://api.apinex.bond/v1">
    <label>AI API 키</label>
    <input id="apiKey" type="password" placeholder="API 키 입력">
    <label>모델명</label>
    <input id="model" placeholder="gpt-4o-mini">
    <label>무료 성우(TTS) 목소리</label>
    <select id="voice">
      <option value="ko-KR-InJoonNeural">남성 - 인준 (차분·신뢰감)</option>
      <option value="ko-KR-SunHiNeural">여성 - 선희 (또렷·밝음)</option>
    </select>
    <div class="row">
      <button class="btn-primary" onclick="saveCfg()">설정 저장</button>
      <button class="btn-amber" onclick="naverLogin()">🔐 네이버 로그인 연결 (최초 1회)</button>
    </div>
  </div>

  <div class="card">
    <h2>2. 네이버 블로그 원클릭 자동 작성</h2>
    <label>블로그 주제</label>
    <input id="blogTopic" placeholder="예: 대전 유성구 아파트 시스템에어컨 청소 시기 및 비용 총정리">
    <div class="row">
      <button class="btn-green" onclick="runBlog(false)">📝 글 생성 + 네이버 임시저장</button>
      <button class="btn-primary" onclick="runBlog(true)">🚀 글 생성 + 바로 발행</button>
    </div>
  </div>

  <div class="card">
    <h2>3. 유튜브 쇼츠 원클릭 공장 (대본 → 무료음성 → MP4 완성)</h2>
    <label>쇼츠 주제</label>
    <input id="shortsTopic" placeholder="예: 겨울철 난방비 아끼는 보일러 외출모드 진실">
    <div class="row">
      <button class="btn-green" onclick="runShorts()">🎬 쇼츠 1편 즉시 제작 (output 폴더 저장)</button>
    </div>
  </div>

  <div class="card">
    <h2>4. 실시간 작업 로그</h2>
    <div id="logs" class="logs">로딩 중...</div>
  </div>
</div>

<script>
async function loadStatus() {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    document.getElementById('logs').textContent = (d.logs || []).join('\\n');
    const l = document.getElementById('logs');
    l.scrollTop = l.scrollHeight;
    if (!window._cfgLoaded && d.config) {
      document.getElementById('baseUrl').value = d.config.llm_base_url || '';
      document.getElementById('apiKey').value = d.config.llm_api_key || '';
      document.getElementById('model').value = d.config.llm_model || '';
      document.getElementById('voice').value = d.config.tts_voice || 'ko-KR-InJoonNeural';
      window._cfgLoaded = true;
    }
  } catch (e) {}
}
async function saveCfg() {
  await fetch('/api/config', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({
      llm_base_url: document.getElementById('baseUrl').value,
      llm_api_key: document.getElementById('apiKey').value,
      llm_model: document.getElementById('model').value,
      tts_voice: document.getElementById('voice').value
    })
  });
  alert('설정이 저장되었습니다!');
}
async function naverLogin() {
  await fetch('/api/naver/login', {method:'POST'});
  alert('노트북 화면에 네이버 로그인 창이 열립니다. 로그인 후 창을 닫아주세요.');
}
async function runBlog(publish) {
  const topic = document.getElementById('blogTopic').value;
  if (!topic) return alert('블로그 주제를 입력해 주세요.');
  await fetch('/api/run/blog', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({topic, publish})
  });
}
async function runShorts() {
  const topic = document.getElementById('shortsTopic').value;
  if (!topic) return alert('쇼츠 주제를 입력해 주세요.');
  await fetch('/api/run/shorts', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({topic})
  });
}
loadStatus();
setInterval(loadStatus, 2000);
</script>
</body>
</html>
"""

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8787)
