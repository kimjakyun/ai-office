"""반짝반짝홈케어 PC 작업실 (로컬 대시보드 서버).

실행: python server.py  →  http://127.0.0.1:8787
모든 작업은 이 PC에서만 돕니다. 외부 서버로 아무것도 보내지 않습니다.
"""
import json
import os
import re
import secrets
import socket
import threading
import time
import uuid
from datetime import datetime

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.staticfiles import StaticFiles
import uvicorn

from modules import (
    browser,
    config,
    cors_allow,
    logs,
    paths,
    routine,
)
from modules import (
    ai_writer,
    applied_rules,
    benefit_apply,
    daangn,
    hotdeal_finder,
    inpock,
    link_analyzer,
    monitor,
    naver_adpost,
    naver_blog,
    naver_blog_social,
    naver_brand_connect,
    naver_clip,
    naver_login,
    naver_place,
    pickle_queue,
    plugin_loader,
    research,
    self_update,
    shorts_factory,
    shorts_maker,
    soomgo,
    thumbnail,
    threads_publer,
    tiktok_draft,
    tistory,
    tunnel,
    updater,
    video_analyzer,
    work_console,
    youtube_api,
)
from modules.version import VERSION as APP_VERSION
from scheduler import RoutineScheduler

app = FastAPI(title="반짝반짝홈케어 PC 작업실", version=APP_VERSION)

JOB_LOCK = threading.Lock()
JOBS: dict[str, dict] = {}
STATE_PATH = os.path.join(paths.BASE_DIR, "ui_state.json")
STATE_LOCK = threading.Lock()

LOGIN = {"logged_in": None, "checked_at": "", "note": "아직 확인하지 않았습니다"}
LAST = {}

# 노트북에서 직접 여는 주소(=로컬) 로 보는 호스트 이름들
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1", "0.0.0.0", "testclient"}


def _hostname(value: str) -> str:
    """Host 헤더에서 포트·대괄호를 떼고 호스트 이름만 남깁니다."""
    text = (value or "").strip().lower()
    if not text:
        return ""
    if text.startswith("["):                       # [::1]:8787
        end = text.find("]")
        return text[1:end] if end > 0 else text.strip("[]")
    if text.count(":") == 1:                       # 127.0.0.1:8787
        return text.rsplit(":", 1)[0]
    return text


def _is_remote(request: Request) -> bool:
    """터널(원격)을 거친 요청인지 판별합니다.

    - Cloudflare 가 붙이는 cf-connecting-ip / cf-ray, 프록시의 x-forwarded-for 가 있으면 원격
    - Host 가 127.0.0.1·localhost 가 아니면 원격
    - 접속한 클라이언트 주소가 루프백이 아니면 원격 (uvicorn 은 기본으로 127.0.0.1 만 엽니다)
    """
    headers = request.headers
    if headers.get("cf-connecting-ip") or headers.get("cf-ray") or headers.get("x-forwarded-for"):
        return True
    host = _hostname(headers.get("host", ""))
    if host and host not in LOCAL_HOSTNAMES:
        return True
    client = getattr(request, "client", None)
    addr = (getattr(client, "host", "") or "").lower()
    if addr and addr not in LOCAL_HOSTNAMES:
        try:
            if not socket.inet_aton(addr).startswith(b"\x7f"):
                return True
        except OSError:
            if not addr.startswith("127."):
                return True
    return False


def _request_token(request: Request) -> str:
    """X-Worker-Token 헤더 → Authorization: Bearer → ?token= 순서로 열쇠를 찾습니다."""
    token = (request.headers.get("x-worker-token") or "").strip()
    if token:
        return token
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.query_params.get("token") or "").strip()


@app.middleware("http")
async def remote_token_guard(request: Request, call_next):
    """원격(터널) 요청은 열쇠가 맞아야 통과합니다. 노트북에서 직접 여는 요청은 그대로 둡니다."""
    if request.method == "OPTIONS" or not _is_remote(request):
        return await call_next(request)
    expected = config.remote_token()
    given = _request_token(request)
    if expected and given and secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
        return await call_next(request)
    logs.log(f"🔒 토큰 없는 원격 요청을 막았습니다: {request.method} {request.url.path}", level="warn")
    return JSONResponse(
        status_code=401,
        content={"detail": "원격 접속에는 토큰이 필요합니다. X-Worker-Token 헤더에 설정의 remote_token 값을 넣어 주세요."},
        headers={"WWW-Authenticate": "Bearer"},
    )


# 공개 웹앱(AI 비서실 · PC작업실)에서 부를 수 있게 CORS 를 엽니다.
# 토큰 검사보다 바깥에 두어, 브라우저의 사전 확인(OPTIONS)에 바로 답하게 합니다.
cors_allow.install(app)


# ---------------------------------------------------------------- 보조
def ui_state() -> dict:
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_ui_state(data: dict):
    with STATE_LOCK:
        cur = ui_state()
        cur.update(data)
        try:
            with open(STATE_PATH, "w", encoding="utf-8") as f:
                json.dump(cur, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logs.log(f"화면 입력 저장 실패: {e}", level="warn")


def start_job(kind: str, title: str, fn) -> str:
    job_id = f"{kind}_{uuid.uuid4().hex[:8]}"
    JOBS[job_id] = {
        "id": job_id, "kind": kind, "title": title, "status": "queued",
        "started": datetime.now().strftime("%H:%M:%S"), "result": None, "error": "",
    }
    threading.Thread(target=_run_job, args=(job_id, fn), daemon=True).start()
    return job_id


def _run_job(job_id: str, fn):
    job = JOBS[job_id]
    with JOB_LOCK:  # 브라우저 작업이 겹치지 않게 순서대로
        job["status"] = "running"
        job["started"] = datetime.now().strftime("%H:%M:%S")
        try:
            job["result"] = fn()
            job["status"] = "done"
        except browser.NotLoggedIn as e:
            job["status"] = "error"
            job["error"] = str(e)
            logs.log(f"🔒 로그인 필요: {e}", level="error")
        except Exception as e:
            job["status"] = "error"
            job["error"] = str(e)
            logs.log(f"❌ {job['title']} 실패: {e}", level="error")
        finally:
            job["ended"] = datetime.now().strftime("%H:%M:%S")


def latest_jobs(kind: str = "", limit: int = 8) -> list[dict]:
    rows = [j for j in JOBS.values() if not kind or j["kind"] == kind]
    return rows[-limit:][::-1]


def _require(form: dict, *keys):
    missing = [k for k in keys if not str(form.get(k, "")).strip()]
    if missing:
        raise HTTPException(400, f"입력이 비었습니다: {', '.join(missing)}")


def _safe_social_status() -> dict:
    """화면용 이웃 소통 요약 — 이력 파일이 깨져도 화면은 뜨게 합니다."""
    try:
        return naver_blog_social.status()
    except Exception as e:
        logs.log(f"이웃 소통 이력을 읽지 못했습니다: {e}", level="warn")
        return {"total": {}, "today": {}, "caps": {}, "recent": [], "runs": []}


# ---------------------------------------------------------------- 화면
@app.get("/")
def index():
    return FileResponse(os.path.join(paths.APP_DIR, "ui", "index.html"))


@app.get("/preview.html")
def preview():
    return FileResponse(os.path.join(paths.APP_DIR, "preview.html"))


@app.get("/api/state")
def state(request: Request):
    cfg = config.load_config()
    remote = tunnel.status()
    from_remote = _is_remote(request)
    if from_remote:
        # 원격에서 읽은 화면에는 진짜 열쇠를 다시 내려보내지 않습니다.
        remote["token"] = ""
    else:
        remote["token"] = config.ensure_remote_token()
    remote["request_is_remote"] = from_remote
    items = []
    for it in routine.ITEMS:
        row = dict(it)
        row["running"] = any(
            j["status"] in ("queued", "running") and j["kind"] == it["id"] for j in JOBS.values()
        )
        row["last"] = LAST.get(it["id"])
        items.append(row)

    youtube_channels = []
    try:
        youtube_channels = youtube_api.channel_status()
    except Exception:
        pass

    return {
        "version": APP_VERSION,
        "now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "login": LOGIN,
        "config": config.public_view(cfg),
        "routine": {"items": items, "summary": routine.summary(items), "blocked": routine.BLOCKED_CAPABILITIES},
        "scheduler": SCHEDULER.status(),
        "today": logs.today_counts(),
        "logs": logs.recent(60),
        "jobs": latest_jobs(limit=10),
        "ui": ui_state(),
        "last": LAST,
        "youtube_channels": youtube_channels,
        "plugins": plugin_loader.public_list(),
        "plugin_errors": plugin_loader.errors(),
        "link_recent": link_analyzer.recent(6),
        "video_recent": video_analyzer.recent(6),
        "video_last": LAST.get("video"),
        "applied_rules": applied_rules.summary(),
        "blog_social": _safe_social_status(),
        "hotdeal": {"manual": hotdeal_finder.manual_deals()[:10],
                    "affiliate_ready": bool((cfg.get("affiliate") or {}).get("coupang_access_key") and
                                            (cfg.get("affiliate") or {}).get("coupang_secret_key")),
                    "kakao_openchat": (cfg.get("affiliate") or {}).get("kakao_openchat", "")},
        "remote": remote,
        "affiliate_links": {"naver": LAST.get("bc"), "inpock": LAST.get("inpock")},
        "system": {"version": APP_VERSION, "update_url": updater.VERSION_URL,
                   "zip_url": updater.ZIP_URL, "last_update": LAST.get("update")},
        "console": work_console.brief(limit=20),
        "queue": pickle_queue.brief(limit=8),
        "selfupdate": self_update.state(),
        "shorts_maker": LAST.get("shorts_maker"),
        "paths": {"log": paths.LOG_DIR, "output": paths.OUTPUT_DIR, "screenshot": paths.SCREENSHOT_DIR},
    }


@app.get("/api/logs")
def get_logs(after: int = -1):
    return {"logs": logs.recent(120, after_seq=after), "last": logs.last_seq()}


@app.post("/api/upload")
def upload(file: UploadFile = File(...)):
    os.makedirs(paths.UPLOAD_DIR, exist_ok=True)
    safe_name = os.path.basename(file.filename or "file")
    dest = os.path.join(paths.UPLOAD_DIR, f"{int(time.time())}_{safe_name}")
    with open(dest, "wb") as f:
        f.write(file.file.read())
    logs.log(f"📎 파일 받음: {safe_name}")
    return {"ok": True, "path": dest, "name": safe_name}


@app.get("/api/file")
def get_file(path: str):
    """output·uploads 안의 파일만 내보냅니다(다른 경로 차단)."""
    real = os.path.realpath(path)
    allowed = [os.path.realpath(paths.OUTPUT_DIR), os.path.realpath(paths.UPLOAD_DIR),
               os.path.realpath(paths.SCREENSHOT_DIR)]
    if not any(real.startswith(a + os.sep) or real == a for a in allowed):
        raise HTTPException(403, "허용되지 않은 경로입니다.")
    if not os.path.exists(real):
        raise HTTPException(404, "파일이 없습니다.")
    return FileResponse(real)


# ---------------------------------------------------------------- 설정·로그인
class ConfigBody(BaseModel):
    llm: dict | None = None
    tts_voice: str | None = None
    naver: dict | None = None
    youtube: dict | None = None
    limits: dict | None = None
    auto: dict | None = None
    routine: dict | None = None
    brand: dict | None = None
    tistory: dict | None = None
    publer: dict | None = None
    tiktok: dict | None = None
    benefit: dict | None = None
    daangn: dict | None = None
    affiliate: dict | None = None
    inpock: dict | None = None


@app.post("/api/config")
def set_config(body: ConfigBody):
    incoming = {k: v for k, v in body.model_dump().items() if v is not None}
    cfg = config.save_config(incoming)
    SCHEDULER.apply(cfg)
    logs.log("⚙️ 설정을 저장했습니다.")
    return {"ok": True, "config": config.public_view(cfg)}


@app.post("/api/llm/test")
def llm_test():
    job_id = start_job("llm_test", "AI 연결 확인", ai_writer.test_connection)
    return {"job_id": job_id}


@app.post("/api/naver/login")
def naver_login_start():
    def run():
        res = naver_login.open_login_window()
        LOGIN.update({"logged_in": bool(res.get("ok")), "checked_at": datetime.now().isoformat(timespec="seconds"),
                      "note": "" if res.get("ok") else res.get("reason", "")})
        return res
    return {"job_id": start_job("naver_login", "네이버 로그인 창", run)}


@app.post("/api/browser/open")
def browser_open():
    """틱톡·티스토리·Publer·당근·숨고 로그인용 전용 브라우저(사장님이 창을 닫을 때까지 유지)."""
    return {"job_id": start_job("manual_browser", "전용 브라우저 열기", naver_login.open_manual_browser)}


@app.post("/api/naver/check")
def naver_check():
    def run():
        res = naver_login.check_login()
        LOGIN.update({
            "logged_in": res.get("logged_in"),
            "checked_at": res.get("checked_at", ""),
            "note": res.get("error", ""),
        })
        return res
    return {"job_id": start_job("naver_check", "네이버 로그인 확인", run)}


# ---------------------------------------------------------------- 블로그
class BlogForm(BaseModel):
    title: str = ""
    body: str = ""
    tags: list[str] = []
    images: list[str] = []


@app.post("/api/blog/save")
def blog_save(form: BlogForm):
    save_ui_state({"blog_form": form.model_dump()})
    return {"ok": True}


class BlogGen(BaseModel):
    topic: str
    keywords: str = ""
    tone: str = "친근한 전문가"


@app.post("/api/blog/generate")
def blog_generate(req: BlogGen):
    def run():
        post = ai_writer.generate_blog_post(req.topic, req.keywords, req.tone)
        cur = ui_state().get("blog_form", {})
        cur.update({"title": post.get("title", ""), "body": post.get("body", ""),
                    "tags": post.get("tags", []), "photo_notes": post.get("photo_notes", []),
                    "topic": req.topic})
        save_ui_state({"blog_form": cur})
        return post
    return {"job_id": start_job("blog", "블로그 초안 생성", run)}


class BlogRun(BaseModel):
    mode: str = "draft"          # draft | manual | publish
    title: str | None = None
    body: str | None = None
    tags: list[str] | None = None
    images: list[str] | None = None
    confirm: bool = False


@app.post("/api/blog/draft")
def blog_run(req: BlogRun):
    form = ui_state().get("blog_form", {})
    title = (req.title if req.title is not None else form.get("title", "")).strip()
    body = (req.body if req.body is not None else form.get("body", "")).strip()
    tags = req.tags if req.tags is not None else form.get("tags", [])
    images = req.images if req.images is not None else form.get("images", [])
    _require({"t": title, "b": body}, "t", "b")
    cfg = config.load_config()
    if req.mode == "publish" and not (req.confirm and cfg.get("auto", {}).get("blog_draft")):
        raise HTTPException(400, "바로 발행은 '자동 발행'을 켜고 확인을 눌러야 동작합니다. 지금은 임시저장을 써 주세요.")
    if req.mode == "publish":
        logs.log("⚠️ 블로그 '바로 발행'이 요청되었습니다(자동 발행 켜짐).")

    def run():
        res = naver_blog.write_post(title, body, tags, images, mode=req.mode)
        LAST["blog"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("blog", "네이버 블로그", run)}


# ---------------------------------------------------------------- 블로그 이웃 소통
class SocialReplyReq(BaseModel):
    limit: int = 10
    max_posts: int = 12
    dry_run: bool = True
    blog_id: str = ""


class SocialNeighborReq(BaseModel):
    limit: int = 5
    dry_run: bool = True
    blog_id: str = ""
    max_age_days: int = 2


class SocialAddReq(BaseModel):
    keywords: list[str] = []
    limit: int = 3
    dry_run: bool = True
    mutual: bool = False
    greeting: str = ""
    blog_id: str = ""


class SocialRunAll(BaseModel):
    reply: int = 10
    neighbor: int = 5
    add: int = 3
    dry_run: bool = True
    keywords: list[str] = []
    mutual: bool = False
    greeting: str = ""


def _social_remember(kind: str, res: dict) -> dict:
    LAST[kind] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                  "result": {"ok": res.get("ok"), "dry_run": res.get("dry_run"),
                             "posted": res.get("posted", 0), "targets": len(res.get("targets") or []),
                             "errors": res.get("errors", []), "note": res.get("note", ""),
                             "reasons": res.get("reasons", {}), "failed": res.get("failed", []),
                             "login": res.get("login", {}),
                             "login_required": bool(res.get("login_required")),
                             "login_message": res.get("login_message", ""),
                             "stopped": res.get("stopped", "")}}
    return res


@app.get("/api/blog/social/status")
def blog_social_status():
    return naver_blog_social.status()


@app.post("/api/blog/social/login-check")
def blog_social_login_check():
    """소통 전에 네이버 로그인 상태를 실제 화면으로 확인합니다(글은 쓰지 않음)."""
    def run():
        res = naver_blog_social.login_check()
        LAST["blog_social_login"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("blog_social", "네이버 로그인 확인", run)}


@app.get("/api/blog/social/history")
def blog_social_history():
    data = naver_blog_social.load_history()
    return {"counts": {"replied": len(data.get("replied") or {}),
                       "commented": len(data.get("commented") or {}),
                       "neighbors": len(data.get("neighbors") or {})},
            "today": naver_blog_social.status().get("today"),
            "replied": list((data.get("replied") or {}).items())[-30:],
            "commented": list((data.get("commented") or {}).items())[-30:],
            "neighbors": list((data.get("neighbors") or {}).items())[-30:],
            "runs": (data.get("runs") or [])[-10:]}


@app.post("/api/blog/social/reply-my")
def blog_social_reply(req: SocialReplyReq):
    cfg = config.load_config()
    limits = cfg.get("blog_social") or {}
    limit = req.limit if req.limit else int(limits.get("reply_limit", 10))
    posts = req.max_posts if req.max_posts else int(limits.get("reply_posts", 12))

    def run():
        res = naver_blog_social.reply_my_comments(limit=limit, max_posts=posts,
                                                  dry_run=req.dry_run, blog_id=req.blog_id)
        return _social_remember("blog_social_reply", res)
    title = "블로그 대댓글 " + ("미리보기" if req.dry_run else "달기")
    return {"job_id": start_job("blog_social", title, run)}


@app.post("/api/blog/social/neighbor-comment")
def blog_social_neighbor_comment(req: SocialNeighborReq):
    cfg = config.load_config()
    limits = cfg.get("blog_social") or {}
    limit = req.limit if req.limit else int(limits.get("neighbor_comment_limit", 5))

    def run():
        res = naver_blog_social.comment_neighbor_posts(
            limit=limit, dry_run=req.dry_run, blog_id=req.blog_id,
            max_age_days=req.max_age_days or int(limits.get("max_age_days", 2)))
        return _social_remember("blog_social_neighbor", res)
    title = "이웃 새글 댓글 " + ("미리보기" if req.dry_run else "달기")
    return {"job_id": start_job("blog_social", title, run)}


@app.post("/api/blog/social/add-neighbor")
def blog_social_add_neighbor(req: SocialAddReq):
    cfg = config.load_config()
    limits = cfg.get("blog_social") or {}
    limit = req.limit if req.limit else int(limits.get("add_neighbor_limit", 3))
    keywords = req.keywords or list(limits.get("keywords") or [])

    def run():
        res = naver_blog_social.add_neighbors(keywords=keywords, limit=limit, dry_run=req.dry_run,
                                              mutual=req.mutual, greeting=req.greeting or "",
                                              blog_id=req.blog_id)
        return _social_remember("blog_social_add", res)
    title = "키워드 이웃하기 " + ("미리보기" if req.dry_run else "신청")
    return {"job_id": start_job("blog_social", title, run)}


@app.post("/api/blog/social/run-all")
def blog_social_run_all(req: SocialRunAll):
    cfg = config.load_config()
    limits = cfg.get("blog_social") or {}
    keywords = req.keywords or list(limits.get("keywords") or [])

    def run():
        res = naver_blog_social.run_all(reply=req.reply or int(limits.get("reply_limit", 10)),
                                        neighbor=req.neighbor or int(limits.get("neighbor_comment_limit", 5)),
                                        add=req.add if req.add is not None else int(limits.get("add_neighbor_limit", 3)),
                                        dry_run=req.dry_run, keywords=keywords,
                                        mutual=req.mutual, greeting=req.greeting or "")
        return _social_remember("blog_social_all", res)
    title = "블로그 소통 한 번에 " + ("미리보기" if req.dry_run else "실행")
    return {"job_id": start_job("blog_social", title, run)}


# ---------------------------------------------------------------- 플레이스
class PlaceRun(BaseModel):
    title: str | None = None
    body: str | None = None
    images: list[str] | None = None
    mode: str = "auto"           # auto | manual
    generate: bool = False
    topic: str = ""


@app.post("/api/place/post")
def place_post(req: PlaceRun):
    form = ui_state().get("place_form", {})
    title = (req.title if req.title is not None else form.get("title", "")).strip()
    body = (req.body if req.body is not None else form.get("body", "")).strip()
    images = req.images if req.images is not None else form.get("images", [])

    def run():
        nonlocal title, body
        if req.generate or not title or not body:
            try:
                data = ai_writer.generate_place_news(req.topic or "겨울철 난방기 첫 가동 분해세척")
                title = title or data.get("title", "")
                body = body or data.get("body", "")
                save_ui_state({"place_form": {"title": title, "body": body, "tags": data.get("tags", [])}})
            except Exception as e:
                logs.log(f"새소식 초안 생성 실패(AI 키 확인): {e}", level="warn")
        if not title or not body:
            raise ValueError("새소식 제목·내용이 없습니다. 직접 입력하거나 AI 초안을 만들어 주세요.")
        res = naver_place.post_news(title, body, images, mode=req.mode)
        LAST["place"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("place", "스마트플레이스 새소식", run)}


@app.post("/api/place/save")
def place_save(form: BlogForm):
    save_ui_state({"place_form": form.model_dump()})
    return {"ok": True}


# ---------------------------------------------------------------- 클립
@app.post("/api/clip/upload")
def clip_upload(video: UploadFile = File(None), video_path: str = Form(""),
                title: str = Form(""), description: str = Form(""), tags: str = Form(""),
                mode: str = Form("auto")):
    saved = video_path
    if video is not None and video.filename:
        os.makedirs(paths.UPLOAD_DIR, exist_ok=True)
        saved = os.path.join(paths.UPLOAD_DIR, f"{int(time.time())}_{os.path.basename(video.filename)}")
        with open(saved, "wb") as f:
            f.write(video.file.read())

    def run():
        res = naver_clip.upload_clip(saved, title, description, [t for t in tags.split(",") if t.strip()], mode=mode)
        LAST["clip"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("clip", "네이버 클립 업로드", run)}


# ---------------------------------------------------------------- 애드포스트
@app.post("/api/adpost/read")
def adpost_read():
    def run():
        res = naver_adpost.read_adpost()
        LAST["adpost"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("adpost", "애드포스트 읽기", run)}


# ---------------------------------------------------------------- 유튜브
@app.post("/api/youtube/connect")
def yt_connect(account: str = Form(...)):
    def run():
        return youtube_api.connect(account)
    return {"job_id": start_job("youtube", f"구글 연결 ({account})", run)}


@app.post("/api/youtube/upload")
def yt_upload(video: UploadFile = File(None), video_path: str = Form(""), account: str = Form(""),
              meta_json: str = Form("{}"), playlist_id: str = Form("")):
    saved = video_path
    if video is not None and video.filename:
        os.makedirs(paths.UPLOAD_DIR, exist_ok=True)
        saved = os.path.join(paths.UPLOAD_DIR, f"{int(time.time())}_{os.path.basename(video.filename)}")
        with open(saved, "wb") as f:
            f.write(video.file.read())
    meta = json.loads(meta_json or "{}")

    def run():
        res = youtube_api.upload(account, saved, meta, playlist_id)
        LAST["yt_upload"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("yt_upload", "유튜브 예약 업로드", run)}


@app.post("/api/youtube/preview")
def yt_preview(meta_json: str = Form("{}")):
    return {"payload": youtube_api.preview_payload(json.loads(meta_json or "{}"))}


class CommentReq(BaseModel):
    account: str
    video_id: str
    text: str


@app.post("/api/youtube/comment")
def yt_comment(req: CommentReq):
    def run():
        res = youtube_api.add_comment(req.account, req.video_id, req.text)
        LAST["yt_comment"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("yt_comment", "유튜브 댓글", run)}


# ---------------------------------------------------------------- 썸네일·쇼츠
class ThumbReq(BaseModel):
    text: str
    photo_path: str = ""
    ratio: str = "1:1"
    brand: str = ""


@app.post("/api/thumbnail")
def make_thumb(req: ThumbReq):
    def run():
        out = thumbnail.make_thumbnail(req.photo_path, req.text, ratio=req.ratio, brand=req.brand or "반짝반짝홈케어")
        res = {"ok": True, "path": out}
        LAST["thumbnail"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("thumbnail", "썸네일 생성", run)}


class ShortsReq(BaseModel):
    topic: str = ""
    script: dict | None = None
    voice: str = ""


@app.post("/api/shorts")
def make_shorts(req: ShortsReq):
    cfg = config.load_config()

    def run():
        script = req.script
        if not script:
            if not req.topic.strip():
                raise ValueError("주제를 입력하거나 대본을 붙여 넣어 주세요.")
            script = ai_writer.generate_shorts_script(req.topic)
        mp4 = shorts_factory.build_shorts_video(script, voice=req.voice or cfg.get("tts_voice", "ko-KR-InJoonNeural"))
        res = {"ok": True, "mp4": mp4, "title": script.get("title", "")}
        LAST["shorts"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("shorts", "쇼츠 조립", run)}


# ------------------------------------------------- 쇼츠 자동 조립(v2.8)
class ShortsScanReq(BaseModel):
    folder: str = ""


class ShortsAssembleReq(BaseModel):
    clips: list[str] = []
    folder: str = ""
    hook: str = ""
    script: str = ""
    voice: str = ""
    rate: str = "+0%"
    audio_path: str = ""
    bgm_path: str = ""
    bgm_db: int = -19


@app.get("/api/shorts/info")
def shorts_maker_info():
    return shorts_maker.capabilities()


class ShortsAiReq(BaseModel):
    topic: str = ""             # 주제·상품명
    points: str = ""            # 핵심 포인트(사장님 메모)
    channel: str = ""           # 올릴 채널(선택)


@app.post("/api/shorts/ai-draft")
def shorts_ai_draft(req: ShortsAiReq):
    """✨ AI로 후킹·대본 자동 작성 — 저장된 AI 키로 2줄 후킹 + 4~6줄 대본.

    data/applied_rules.json(영상 분석에서 [쇼츠 조립에 바로 적용]한 규칙)을 자동 반영합니다.
    """
    try:
        res = ai_writer.generate_maker_script(req.topic, req.points, req.channel)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logs.log(f"쇼츠 AI 대본 생성 실패: {str(e)[:160]}", level="warn")
        raise HTTPException(502, f"AI 호출에 실패했습니다: {str(e)[:200]}")
    LAST["shorts_ai"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                        "result": {"hook": res.get("hook"), "script": res.get("script"),
                                   "rules_used": res.get("rules_used", 0)}}
    return {"ok": True, **res}


@app.post("/api/shorts/scan")
def shorts_maker_scan(req: ShortsScanReq):
    try:
        return shorts_maker.scan_folder(req.folder)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/shorts/assemble")
def shorts_maker_assemble(req: ShortsAssembleReq):
    clips = [p for p in req.clips if str(p).strip()]
    folder = (req.folder or "").strip()
    rate = (req.rate or "+0%").strip()
    if not re.match(r"^[+-]\d{1,3}%$", rate):
        rate = "+0%"
    bgm_db = max(-30, min(-6, int(req.bgm_db or -19)))

    def run():
        local = list(clips)
        if folder:
            local += [f["path"] for f in shorts_maker.scan_folder(folder)["files"]]
        res = shorts_maker.assemble(
            clips=local, hook=req.hook, script=req.script,
            voice=req.voice or config.load_config().get("tts_voice", "ko-KR-SunHiNeural"),
            rate=rate, audio_path=req.audio_path, bgm_path=req.bgm_path, bgm_db=bgm_db,
            on_progress=lambda m: logs.log("🎬 " + m),
        )
        LAST["shorts_maker"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("shorts_maker", "쇼츠 자동 조립", run)}


# ---------------------------------------------------------------- 티스토리·픽블러·틱톡·체험단
class TistoryReq(BaseModel):
    title: str = ""
    body: str = ""
    tags: list[str] = []
    images: list[str] = []
    generate_topic: str = ""
    mode: str = "semi"


@app.post("/api/tistory/publish")
def tistory_publish(req: TistoryReq):
    def run():
        title, body = req.title.strip(), req.body.strip()
        if req.generate_topic:
            data = ai_writer.generate_tistory_post(req.generate_topic)
            title, body = data.get("title", title), data.get("body", body)
        if not title or not body:
            raise ValueError("티스토리 원고가 없습니다. AI로 생성하거나 직접 입력해 주세요.")
        res = tistory.publish_post(title, body, req.tags, req.images, mode=req.mode)
        LAST["tistory"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("tistory", "티스토리", run)}


class PublerReq(BaseModel):
    text: str
    media: list[str] = []
    targets: list[str] = ["인스타그램", "스레드"]


@app.post("/api/publer/post")
def publer_post(req: PublerReq):
    def run():
        res = threads_publer.prepare_post(req.text, req.media, req.targets)
        LAST["publer"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("publer", "Publer 준비", run)}


class ThreadReq(BaseModel):
    topic: str
    keywords: str = ""


@app.post("/api/social/thread")
def thread_draft(req: ThreadReq):
    def run():
        data = ai_writer.generate_thread_post(req.topic, req.keywords)
        LAST["thread"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                          "result": {"ok": True, "hook": data.get("hook", "")}}
        return data
    return {"job_id": start_job("thread", "스레드 문구 초안", run)}


class TikTokReq(BaseModel):
    video_path: str
    caption: str = ""


@app.post("/api/tiktok/draft")
def tiktok_send(req: TikTokReq):
    def run():
        res = tiktok_draft.send_draft(req.video_path, req.caption)
        LAST["tiktok"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("tiktok", "틱톡 초안", run)}


class BenefitReq(BaseModel):
    url: str = ""
    name: str = ""
    phone: str = ""
    address: str = ""
    blog: str = ""


@app.post("/api/benefit/apply")
def benefit(req: BenefitReq):
    def run():
        profile = {k: v for k, v in {"name": req.name, "phone": req.phone,
                                     "address": req.address, "blog": req.blog}.items() if v}
        res = benefit_apply.fill_application(req.url, profile or None)
        LAST["benefit"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("benefit", "체험단 신청 준비", run)}


# ---------------------------------------------------------------- 점검·리서치
@app.post("/api/monitor/run")
def monitor_run():
    def run():
        res = monitor.run_all()
        LAST["monitor"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("monitor", "노출 점검", run)}


@app.post("/api/research/run")
def research_run():
    def run():
        res = research.run()
        LAST["research"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("research", "키워드 리서치", run)}


@app.post("/api/daangn/post")
def daangn_post(req: PlaceRun):
    form = ui_state().get("daangn_form", {})
    title = (req.title if req.title is not None else form.get("title", "")).strip()
    body = (req.body if req.body is not None else form.get("body", "")).strip()

    def run():
        nonlocal title, body
        if not title or not body:
            try:
                data = ai_writer.generate_place_news(req.topic or "겨울철 난방기 분해세척")
                title = title or data.get("title", "")
                body = body or data.get("body", "")
                save_ui_state({"daangn_form": {"title": title, "body": body}})
            except Exception as e:
                logs.log(f"당근 소식 초안 생성 실패: {e}", level="warn")
        if not title or not body:
            raise ValueError("당근 소식 제목·내용이 없습니다.")
        res = daangn.post_news(title, body, req.images or [], mode="auto" if req.mode == "auto" else "manual")
        LAST["daangn"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("daangn", "당근 소식", run)}


# ---------------------------------------------------------------- 루틴 실행
def execute_item(item_id: str, mode: str = "auto"):
    """스케줄러·화면의 [실행] 버튼이 같이 쓰는 진입점."""
    cfg = config.load_config()
    item = next((i for i in routine.ITEMS if i["id"] == item_id), None)
    if not item:
        raise ValueError(f"알 수 없는 항목입니다: {item_id}")
    semi = mode in ("prepare", "manual") or item["status"] != "auto"
    blog_mode = "manual" if semi else "publish"
    result = None

    if item_id == "blog":
        form = ui_state().get("blog_form", {})
        if not form.get("title"):
            data = ai_writer.generate_blog_post("겨울철 난방기 첫 가동, 곰팡이·분진 냄새")
            form.update({"title": data["title"], "body": data["body"], "tags": data["tags"]})
            save_ui_state({"blog_form": form})
        result = naver_blog.write_post(form["title"], form["body"], form.get("tags", []),
                                       form.get("images", []), mode="draft" if semi else "publish")
    elif item_id == "place":
        form = ui_state().get("place_form", {})
        if not form.get("title"):
            data = ai_writer.generate_place_news("겨울철 난방기 첫 가동, 곰팡이·분진 냄새")
            form.update({"title": data["title"], "body": data["body"]})
            save_ui_state({"place_form": form})
        result = naver_place.post_news(form["title"], form["body"], form.get("images", []),
                                       mode="manual" if semi else "auto")
    elif item_id == "daangn":
        form = ui_state().get("daangn_form", {})
        if not form.get("title"):
            data = ai_writer.generate_place_news("겨울철 난방기 분해세척")
            form.update({"title": data["title"], "body": data["body"]})
            save_ui_state({"daangn_form": form})
        result = daangn.post_news(form["title"], form["body"], form.get("images", []),
                                  mode="manual" if semi else "auto")
    elif item_id == "clip":
        form = ui_state().get("clip_form", {})
        if not form.get("video_path"):
            raise ValueError("클립에 올릴 영상이 아직 없습니다. [클립] 탭에서 영상을 골라 주세요.")
        result = naver_clip.upload_clip(form["video_path"], form.get("title", ""),
                                        form.get("description", ""), form.get("tags", []),
                                        mode="manual" if semi else "auto")
    elif item_id == "adpost":
        result = naver_adpost.read_adpost()
    elif item_id == "monitor":
        result = monitor.run_all()
    elif item_id == "research":
        result = research.run()
    elif item_id == "thumbnail":
        form = ui_state().get("thumb_form", {})
        out = thumbnail.make_thumbnail(form.get("photo_path", ""), form.get("text", "겨울 난방기 세척"),
                                       brand=cfg.get("brand", {}).get("name", ""))
        result = {"ok": True, "path": out}
    elif item_id == "shorts":
        form = ui_state().get("shorts_form", {})
        script = form.get("script")
        if not script:
            if not form.get("topic"):
                raise ValueError("쇼츠 주제나 대본이 없습니다. [썸네일·쇼츠] 탭에서 준비해 주세요.")
            script = ai_writer.generate_shorts_script(form["topic"])
        result = {"ok": True, "mp4": shorts_factory.build_shorts_video(script, cfg.get("tts_voice"))}
    elif item_id == "tistory":
        form = ui_state().get("tistory_form", {})
        title, body = form.get("title", ""), form.get("body", "")
        if not title:
            data = ai_writer.generate_tistory_post("겨울철 에어컨·난방기 전기세 절약")
            title, body = data["title"], data["body"]
            save_ui_state({"tistory_form": {"title": title, "body": body}})
        result = tistory.publish_post(title, body, form.get("tags", []), form.get("images", []), mode="semi")
    elif item_id == "publer":
        form = ui_state().get("publer_form", {})
        if not form.get("text"):
            raise ValueError("Publer에 올릴 문구가 없습니다. [인스타·틱톡] 탭에서 준비해 주세요.")
        result = threads_publer.prepare_post(form["text"], form.get("media", []))
    elif item_id == "tiktok":
        form = ui_state().get("tiktok_form", {})
        if not form.get("video_path"):
            raise ValueError("틱톡으로 보낼 영상이 없습니다.")
        result = tiktok_draft.send_draft(form["video_path"], form.get("caption", ""))
    elif item_id == "benefit":
        result = benefit_apply.fill_application()
    elif item_id == "yt_upload":
        form = ui_state().get("yt_form", {})
        if not form.get("video_path"):
            raise ValueError("업로드할 영상이 없습니다.")
        if not form.get("account"):
            raise ValueError("구글 연결 계정을 골라 주세요.")
        result = youtube_api.upload(form["account"], form["video_path"], form.get("meta", {}),
                                    form.get("playlist_id", ""))
    elif item_id == "yt_comment":
        form = ui_state().get("yt_comment", {})
        if not (form.get("video_id") and form.get("text")):
            raise ValueError("댓글을 달 영상 ID와 문구가 없습니다.")
        result = youtube_api.add_comment(form.get("account", ""), form["video_id"], form["text"])
    elif item_id == "blog_social":
        sc = (ui_state().get("blog_social_form") or {})
        limits = cfg.get("blog_social") or {}
        result = naver_blog_social.run_all(
            reply=int(sc.get("reply") or limits.get("reply_limit", 10)),
            neighbor=int(sc.get("neighbor") or limits.get("neighbor_comment_limit", 5)),
            add=int(sc.get("add") if sc.get("add") is not None else limits.get("add_neighbor_limit", 3)),
            dry_run=False,          # 루틴/실행 버튼은 사장님이 직접 누른 것이므로 실제로 답니다.
            keywords=sc.get("keywords") or limits.get("keywords"),
            mutual=bool(sc.get("mutual")),
            greeting=sc.get("greeting", ""),
        )

    LAST[item_id] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": result}
    return result


# ---------------------------------------------------------------- 작업 대화(하루 작업을 말로 시키기)
def _console_runner(action: dict, mode: str = "auto", text: str = ""):
    """작업 대화가 부르는 실행기 — work_console 이 프로그램을 직접 부르지 않게 여기서 이어 줍니다."""
    kind = action.get("kind", "routine")

    if kind == "routine":
        return execute_item(action["item"], mode or "auto")

    if kind == "blog_publish":
        from modules import blog_publish
        form = ui_state().get("blog_form", {})
        title = (form.get("title") or "").strip()
        if not title:
            draft = execute_item("blog", "prepare")
            return {"ok": True, "note": "임시저장된 글이 없어 초안을 먼저 만들었습니다. 확인하신 뒤 '블로그 발행'을 다시 시켜 주세요.",
                    "draft": draft}
        return blog_publish.run_action("publish", title=title, tags=form.get("tags", []) or [])

    if kind == "soomgo":
        return soomgo.inspect_and_remember(include_public=True)

    if kind == "hotdeal":
        return {"deals": hotdeal_finder.fetch_deals(limit=10)}

    if kind == "status":
        picks = []
        for it in routine.ITEMS:
            last = LAST.get(it["id"])
            if last:
                picks.append({"name": it["name"], "at": last.get("at", "")})
        return {"today": logs.today_counts(), "routine": routine.summary(),
                "login": LOGIN, "done_today": picks,
                "jobs": [{"title": j["title"], "status": j["status"]} for j in latest_jobs(limit=5)],
                "queue": pickle_queue.counts(), "version": APP_VERSION}

    if kind == "queue":
        msg = pickle_queue.put("outbox", to=action.get("to") or "피클(메인)",
                               subject=(text or "")[:60], body=text or "",
                               sender="사장님", kind="request")
        return {"ok": True, "queue_id": msg["id"],
                "note": f"피클 큐에 남겼습니다({msg['id']}). 피클이 깨어날 때 전달됩니다."}

    if kind == "selfupdate":
        res = self_update.propose(text or "")
        LAST["selfupdate"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res

    raise ValueError(f"작업 대화가 모르는 일입니다: {kind}")


class ConsoleSay(BaseModel):
    text: str = ""


@app.post("/api/console/say")
def console_say(req: ConsoleSay):
    """말로 시킨 일 → 분류 → (확인 필요하면 대기, 아니면 바로 실행)."""
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(400, "할 일을 한 줄로 적어 주세요.")
    work_console.add_message("user", text)
    plan = work_console.make_plan(text)
    reply = {"ok": True, "text": work_console.plan_text(plan), "plan": plan,
             "needs_confirm": bool(plan.get("needs_confirm")),
             "suggestions": work_console.SUGGESTIONS}
    work_console.add_message("console", reply["text"], plan_id=plan.get("id", ""))
    if plan.get("actions") and not plan.get("needs_confirm"):
        reply["job_id"] = start_job(
            "console", f"작업 대화: {text[:24]}",
            lambda: work_console.run_plan(plan, lambda a, m: _console_runner(a, m, text)))
    return reply


class ConsolePlan(BaseModel):
    plan_id: str


@app.post("/api/console/run")
def console_run(req: ConsolePlan):
    plan = work_console.plan_get(req.plan_id)
    if not plan:
        raise HTTPException(404, "그 계획을 찾지 못했습니다.")
    if plan.get("state") != "waiting":
        raise HTTPException(400, f"이미 처리된 계획입니다({plan.get('state')}).")
    text = plan.get("text", "")
    return {"ok": True, "job_id": start_job(
        "console", f"작업 대화: {text[:24]}",
        lambda: work_console.run_plan(plan, lambda a, m: _console_runner(a, m, text)))}


@app.post("/api/console/cancel")
def console_cancel(req: ConsolePlan):
    return {"ok": True, "plan": work_console.cancel_plan(req.plan_id)}


@app.get("/api/console/history")
def console_history(date: str = "", limit: int = 40):
    return {"messages": work_console.messages(date=date, limit=limit),
            "pending_plans": work_console.pending_plans(),
            "suggestions": work_console.SUGGESTIONS,
            "daily_path": os.path.join(paths.DAILY_DIR, f"{datetime.now():%Y-%m-%d}.md")}


# ---------------------------------------------------------------- 피클 메시지 큐
class QueueAdd(BaseModel):
    to: str = "피클(메인)"
    subject: str = ""
    body: str = ""
    kind: str = "message"
    priority: str = "보통"
    direction: str = "outbox"
    sender: str = ""


@app.get("/api/queue")
def queue_state(limit: int = 20):
    return pickle_queue.brief(limit=limit)


@app.post("/api/queue/add")
def queue_add(req: QueueAdd):
    sender = req.sender or ("피클(메인)" if str(req.direction).lower().startswith("in") else "사장님")
    msg = pickle_queue.put(req.direction, to=req.to, subject=req.subject, body=req.body,
                           sender=sender, kind=req.kind, priority=req.priority)
    logs.log(f"🐍 피클 큐에 남김: {msg['subject']} → {msg['to']}")
    return {"ok": True, "message": msg}


class QueueStatus(BaseModel):
    id: str
    status: str = ""
    note: str = ""


@app.post("/api/queue/status")
def queue_status(req: QueueStatus):
    return {"ok": True, "message": pickle_queue.update(req.id, status=req.status, note=req.note)}


class QueueReply(BaseModel):
    id: str
    body: str
    sender: str = "피클(메인)"


@app.post("/api/queue/reply")
def queue_reply(req: QueueReply):
    return {"ok": True, "message": pickle_queue.reply_to(req.id, req.body, sender=req.sender)}


# ---------------------------------------------------------------- 자가 수정(셀프 업데이트)
class SuPropose(BaseModel):
    request: str = ""


@app.post("/api/selfupdate/propose")
def su_propose(req: SuPropose):
    def run():
        res = self_update.propose(req.request)
        LAST["selfupdate"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"ok": True, "job_id": start_job("selfupdate", "수정 미리보기", run)}


class SuSubmit(BaseModel):
    summary: str = ""
    edits: list[dict] = []
    risk: str = ""
    source: str = "manual"


@app.post("/api/selfupdate/submit")
def su_submit(req: SuSubmit):
    """수정안을 직접 올립니다(피클·사장님이 만든 find/replace)."""
    return {"ok": True, "proposal": self_update.submit(req.summary, req.edits,
                                                        source=req.source or "manual", risk=req.risk)}


class SuApply(BaseModel):
    proposal_id: str = ""
    confirm: bool = False


@app.post("/api/selfupdate/apply")
def su_apply(req: SuApply):
    def run():
        res = self_update.apply(req.proposal_id, confirm=req.confirm)
        LAST["selfupdate"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"ok": True, "job_id": start_job("selfupdate", "수정 적용", run)}


@app.post("/api/selfupdate/rollback")
def su_rollback(req: SuApply):
    return {"ok": True, "rollback": self_update.rollback(req.proposal_id)}


@app.get("/api/selfupdate/state")
def su_state():
    return self_update.state()


@app.post("/api/selfupdate/restart")
def su_restart():
    return self_update.restart()


# ---------------------------------------------------------------- 프로그램 업데이트
class ItemRun(BaseModel):
    item_id: str
    mode: str = "auto"


@app.post("/api/routine/run")
def routine_run(req: ItemRun):
    return {"job_id": start_job(req.item_id, f"루틴: {req.item_id}", lambda: execute_item(req.item_id, req.mode))}


class RoutineToggle(BaseModel):
    enabled: bool


@app.post("/api/routine/toggle")
def routine_toggle(req: RoutineToggle):
    cfg = config.load_config()
    cfg.setdefault("routine", {})["enabled"] = req.enabled
    config.save_config({"routine": cfg["routine"]})
    res = SCHEDULER.apply(config.load_config())
    logs.log(("▶️" if req.enabled else "⏸️") + f" 하루 루틴 자동 실행 {'켜짐' if req.enabled else '꺼짐'}")
    return res


# ---------------------------------------------------------------- 핫딜·제휴 수익
@app.get("/api/hotdeal/list")
def hotdeal_list(limit: int = 20):
    return hotdeal_finder.fetch_deals(limit=max(1, min(60, limit)))


@app.get("/api/hotdeal/manual")
def hotdeal_manual_list():
    return {"deals": hotdeal_finder.manual_deals()}


class ManualDeal(BaseModel):
    name: str
    url: str
    price: int = 0
    list_price: int = 0
    mall: str = ""
    desc: str = ""


@app.post("/api/hotdeal/manual")
def hotdeal_manual_add(req: ManualDeal):
    try:
        deal = hotdeal_finder.add_manual(req.model_dump())
    except Exception as e:
        raise HTTPException(400, str(e))
    LAST["hotdeal"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                       "result": {"ok": True, "name": deal.get("name")}}
    return {"ok": True, "deal": deal}


class AffiliateReq(BaseModel):
    url: str


@app.post("/api/hotdeal/affiliate")
def hotdeal_affiliate(req: AffiliateReq):
    try:
        res = hotdeal_finder.affiliate_link(req.url)
    except Exception as e:
        raise HTTPException(400, str(e))
    LAST["affiliate"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                         "result": {"ok": res.get("ok"), "mode": res.get("mode")}}
    return res


class DealCopyReq(BaseModel):
    deal: dict = {}
    link: str = ""
    kakao: str = ""


@app.post("/api/hotdeal/copies")
def hotdeal_copies(req: DealCopyReq):
    if not req.deal:
        raise HTTPException(400, "상품을 먼저 골라 주세요.")
    res = hotdeal_finder.make_copies(req.deal, req.link, req.kakao)
    LAST["hotdeal_copies"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                              "result": {"ok": True, "name": (req.deal or {}).get("name", "")}}
    return res


# ---------------------------------------------------------------- 링크 분석·적용 회의
class LinkReq(BaseModel):
    url: str
    memo: str = ""


@app.post("/api/link/analyze")
def link_analyze(req: LinkReq):
    def run():
        res = link_analyzer.analyze(req.url, req.memo)
        LAST["link"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                        "result": {"ok": res.get("ok"), "mode": res.get("mode"),
                                   "title": (res.get("extract") or {}).get("title", "")}}
        return res
    return {"job_id": start_job("link", "링크 분석·적용 회의", run)}


@app.get("/api/link/recent")
def link_recent():
    return {"items": link_analyzer.recent(10)}


@app.get("/api/link/item")
def link_item(id: str):
    try:
        return link_analyzer.load_item(id)
    except Exception as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- 영상 분석 (유튜브 하나 뜯어보기)
class VideoReq(BaseModel):
    url: str
    memo: str = ""
    channel: str = ""
    thumbnail: bool = True       # 썸네일 이미지를 AI에게 직접 보여 줄지
    cookies: bool = True         # 유튜브가 막으면 브라우저 로그인 쿠키로 한 번 더 시도할지


@app.post("/api/analyze/video")
def analyze_video(req: VideoReq):
    def run():
        res = video_analyzer.analyze(req.url, req.memo, req.channel,
                                     want_thumbnail=req.thumbnail, use_cookies=req.cookies)
        LAST["video"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                         "result": {"ok": res.get("ok"), "mode": res.get("mode"),
                                    "title": (res.get("video") or {}).get("title", ""),
                                    "platform": (res.get("video") or {}).get("platform", ""),
                                    "one_line": (res.get("analysis") or {}).get("one_line", "")}}
        return res
    title = {"tiktok": "틱톡 영상 분석", "instagram": "인스타 영상 분석",
             "local": "올린 영상 분석", "youtube": "유튜브 영상 분석"}.get(
                 video_analyzer.detect(req.url).get("platform", ""), "영상 분석")
    return {"job_id": start_job("video", title, run)}


class VideoApplyReq(BaseModel):
    id: str = ""                 # 저장된 분석 폴더 이름(최근 목록에서 연 경우)


@app.post("/api/analyze/video/apply")
def video_apply_shorts(req: VideoApplyReq):
    """[쇼츠 조립에 바로 적용] — 분석에서 뽑은 후킹·자막·편집 규칙을 저장합니다."""
    try:
        res = video_analyzer.apply_to_shorts(req.id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    LAST["video_apply"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
    return res


@app.get("/api/analyze/video/rules")
def video_rules():
    return applied_rules.summary()


@app.post("/api/analyze/video/rules/clear")
def video_rules_clear():
    res = applied_rules.clear()
    LAST.pop("video_apply", None)
    return res


@app.get("/api/analyze/video/frame")
def video_frame(id: str, name: str):
    """분석 폴더 안의 프레임·썸네일 이미지(화면에서 보여 줄 때)."""
    if not re.fullmatch(r"[0-9A-Za-z가-힣_.\-]{1,140}", id or ""):
        raise HTTPException(400, "잘못된 항목 이름입니다.")
    if not re.fullmatch(r"[0-9A-Za-z가-힣_.\-]{1,80}", name or ""):
        raise HTTPException(400, "잘못된 파일 이름입니다.")
    path = os.path.join(paths.VIDEO_DIR, id, name)
    real = os.path.realpath(path)
    base = os.path.realpath(os.path.join(paths.VIDEO_DIR, id))
    if not real.startswith(base + os.sep) or not os.path.exists(real):
        raise HTTPException(404, "이미지가 없습니다.")
    return FileResponse(real)


@app.get("/api/analyze/video/recent")
def video_recent():
    return {"items": video_analyzer.recent(10)}


@app.get("/api/analyze/video/item")
def video_item(id: str):
    try:
        return video_analyzer.load_item(id)
    except Exception as e:
        raise HTTPException(400, str(e))


# ---------------------------------------------------------------- 플러그인(확장 기능)
@app.get("/api/plugins")
def plugins_list():
    return {"plugins": plugin_loader.public_list(), "errors": plugin_loader.errors()}


@app.post("/api/plugins/reload")
def plugins_reload():
    res = plugin_loader.load()
    logs.log(f"🧩 플러그인 다시 읽기: {len(res['plugins'])}개 · 실패 {len(res['errors'])}개")
    return res


@app.get("/api/plugins/{plugin_id}/state")
def plugin_state(plugin_id: str):
    return plugin_loader.state(plugin_id)


class PluginRun(BaseModel):
    fields: dict = {}


@app.post("/api/plugins/{plugin_id}/run")
def plugin_run(plugin_id: str, req: PluginRun):
    try:
        meta = plugin_loader.get(plugin_id)["meta"]
    except Exception as e:
        raise HTTPException(404, str(e))
    return {"job_id": start_job(f"plugin_{plugin_id}", f"플러그인: {meta['name']}",
                                lambda: plugin_loader.run(plugin_id, req.fields))}


class FeatureReq(BaseModel):
    request: str
    plugin_id: str = ""
    dry_run: bool = False


@app.post("/api/feature/request")
def feature_request(req: FeatureReq):
    try:
        res = plugin_loader.make_skeleton(req.request, req.plugin_id, req.dry_run)
    except Exception as e:
        raise HTTPException(400, str(e))
    if not req.dry_run:
        LAST["feature"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                           "result": {"id": res.get("id"), "file": res.get("file")}}
    return res


# ---------------------------------------------------------------- 숨고 고수 프로필
class SoomgoInspect(BaseModel):
    click_text: str = ""        # 관리 화면에서 먼저 눌러 볼 버튼 글자(선택)
    url: str = ""               # 다른 관리 주소를 열어 볼 때(선택)
    include_public: bool = True  # 고객에게 보이는 공개 프로필도 같이 읽기


class SoomgoUpdate(BaseModel):
    headline: str = ""          # 한줄소개
    description: str = ""       # 서비스 상세설명
    open_first: str = ""        # 편집칸을 열어야 하는 화면이면 그 버튼 글자
    save: list[str] | None = None


@app.get("/api/soomgo/status")
def soomgo_status():
    return soomgo.status()


@app.post("/api/soomgo/inspect")
def soomgo_inspect(req: SoomgoInspect | None = None):
    req = req or SoomgoInspect()

    def run():
        res = soomgo.inspect_and_remember(click_text=req.click_text, url=req.url,
                                          include_public=req.include_public)
        LAST["soomgo"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": {
            "ok": res.get("ok"), "completion": res.get("completion"),
            "screenshots": res.get("screenshots")}}
        return res
    return {"job_id": start_job("soomgo", "숨고 프로필 점검", run)}


@app.post("/api/soomgo/update")
def soomgo_update(req: SoomgoUpdate):
    payload = {"headline": req.headline, "description": req.description,
               "open_first": req.open_first}
    if req.save:
        payload["save"] = req.save

    def run():
        res = soomgo.update_and_remember(payload)
        LAST["soomgo"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("soomgo", "숨고 프로필 수정", run)}


# ---------------------------------------------------------------- 제휴 링크 (네이버 브랜드 커넥트 · 인포크링크)
class BrandSearchReq(BaseModel):
    keyword: str
    limit: int = 10


class BrandLinkReq(BaseModel):
    keyword: str = ""
    product_id: str = ""
    index: int = 0
    dry_run: bool = True      # 기본은 누르지 않고 미리보기


@app.get("/api/affiliate/naver/status")
def bc_status():
    def run():
        res = naver_brand_connect.status()
        LAST["bc"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                      "result": {"ok": res.get("ok"), "logged_in": res.get("logged_in"),
                                 "message": res.get("message", "")}}
        return res
    return {"job_id": start_job("bc", "브랜드 커넥트 로그인 확인", run)}


@app.post("/api/affiliate/naver/search")
def bc_search(req: BrandSearchReq):
    if not (req.keyword or "").strip():
        raise HTTPException(400, "검색할 상품명·키워드를 넣어 주세요.")

    def run():
        res = naver_brand_connect.search(req.keyword, limit=max(1, min(40, req.limit)))
        LAST["bc"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                      "result": {"ok": res.get("ok"), "keyword": req.keyword,
                                 "count": res.get("count"), "source": res.get("source", "")}}
        return res
    return {"job_id": start_job("bc", "브랜드 커넥트 상품 검색", run)}


@app.post("/api/affiliate/naver/link")
def bc_link(req: BrandLinkReq):
    def run():
        res = naver_brand_connect.issue_link(keyword=req.keyword, product_id=req.product_id,
                                             index=max(0, req.index), dry_run=req.dry_run)
        LAST["bc"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                      "result": {"ok": res.get("ok"), "link": res.get("link", ""),
                                 "dry_run": req.dry_run,
                                 "name": (res.get("product") or {}).get("name", "")}}
        return res
    return {"job_id": start_job("bc", "브랜드 커넥트 링크 발급", run)}


@app.get("/api/affiliate/naver/links")
def bc_links(limit: int = 20):
    def run():
        return naver_brand_connect.links(limit=max(1, min(50, limit)))
    return {"job_id": start_job("bc", "브랜드 커넥트 발급 목록", run)}


@app.get("/api/inpock/blocks")
def inpock_blocks():
    res = inpock.blocks()
    LAST["inpock"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                      "result": {"ok": res.get("ok"), "count": res.get("count")}}
    return res


@app.get("/api/inpock/status")
def inpock_status():
    def run():
        return inpock.status()
    return {"job_id": start_job("inpock", "인포크 로그인 확인", run)}


class InpockLoginReq(BaseModel):
    wait_min: int = 0          # 0 이면 설정의 아이디·비밀번호로 시도, >0 이면 직접 로그인 기다림
    username: str = ""
    password: str = ""


@app.post("/api/inpock/login")
def inpock_login(req: InpockLoginReq):
    if req.username or req.password:
        # 화면에서 받은 아이디·비밀번호는 이 PC 설정에만 저장합니다(화면에는 가려서 표시).
        config.save_config({"inpock": {"username": req.username, "password": req.password}})

    def run():
        if req.wait_min and req.wait_min > 0:
            return inpock.login(wait_min=max(1, min(30, req.wait_min)))
        return inpock.login(wait_min=0)
    return {"job_id": start_job("inpock", "인포크 로그인", run)}


class InpockAddReq(BaseModel):
    title: str
    url: str
    image_path: str = ""      # 이 PC의 파일 경로 또는 이미지 주소
    style: str = ""
    dry_run: bool = True
    wait_min: int = 0


@app.post("/api/inpock/add")
def inpock_add(req: InpockAddReq):
    if not (req.title or "").strip():
        raise HTTPException(400, "블록 제목을 넣어 주세요.")
    if not re.match(r"^https?://", (req.url or "").strip()):
        raise HTTPException(400, "연결할 주소는 http:// 또는 https:// 로 시작해야 합니다.")

    def run():
        res = inpock.add(req.title, req.url, image_path=req.image_path, style=req.style,
                         dry_run=req.dry_run, wait_min=req.wait_min)
        LAST["inpock"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                          "result": {"ok": res.get("ok"), "saved": res.get("saved", False),
                                     "title": req.title}}
        return res
    return {"job_id": start_job("inpock", "인포크 블록 추가", run)}


class InpockUpdateReq(BaseModel):
    number: str = ""
    link_id: str = ""
    url: str = ""
    title: str = ""
    image_path: str = ""
    dry_run: bool = True
    wait_min: int = 0


@app.post("/api/inpock/update")
def inpock_update(req: InpockUpdateReq):
    if not (req.number or "").strip() and not (req.link_id or "").strip():
        raise HTTPException(400, "바꿀 블록 번호(또는 블록 id)를 넣어 주세요.")
    if not (req.url or "").strip() and not (req.title or "").strip() and not (req.image_path or "").strip():
        raise HTTPException(400, "바꿀 값(주소·제목·이미지)을 하나 이상 넣어 주세요.")
    if (req.url or "").strip() and not re.match(r"^https?://", req.url.strip()):
        raise HTTPException(400, "연결할 주소는 http:// 또는 https:// 로 시작해야 합니다.")

    def run():
        res = inpock.update(number=req.number, link_id=req.link_id, url=req.url, title=req.title,
                            image_path=req.image_path, dry_run=req.dry_run, wait_min=req.wait_min)
        LAST["inpock"] = {"at": datetime.now().strftime("%m-%d %H:%M"),
                          "result": {"ok": res.get("ok"), "saved": res.get("saved", False),
                                     "number": req.number or req.link_id}}
        return res
    return {"job_id": start_job("inpock", "인포크 블록 수정", run)}


# ---------------------------------------------------------------- 프로그램 업데이트
@app.get("/api/system/update/check")
def update_check():
    res = updater.check()
    return res


@app.post("/api/system/update")
def update_apply():
    def run():
        res = updater.apply()
        LAST["update"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
        return res
    return {"job_id": start_job("update", "프로그램 업데이트", run)}


# ---------------------------------------------------------------- 원격 연결(터널)
@app.get("/api/tunnel/status")
def tunnel_status():
    return tunnel.status()


@app.post("/api/tunnel/start")
def tunnel_start():
    def run():
        res = tunnel.start_tunnel()
        if res.get("running"):
            logs.log(f"✅ 원격 연결 켜짐: {res.get('url')}")
        else:
            logs.log(f"❌ 원격 연결 실패: {res.get('error', '알 수 없는 오류')}", level="error")
        return res
    return {"job_id": start_job("tunnel", "원격 연결 켜기", run)}


@app.post("/api/tunnel/stop")
def tunnel_stop():
    res = tunnel.stop_tunnel()
    LAST["tunnel"] = {"at": datetime.now().strftime("%m-%d %H:%M"), "result": res}
    return res


@app.get("/api/job/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "작업을 찾지 못했습니다.")
    return job


# ---------------------------------------------------------------- 시작
SCHEDULER = RoutineScheduler(execute_item)


@app.on_event("startup")
def on_startup():
    logs.log(f"🚀 반짝반짝홈케어 PC 작업실 v{APP_VERSION} 시작 (http://127.0.0.1:8787)")
    logs.log(f"📁 로그: {paths.LOG_DIR}")
    try:
        plugin_loader.load()
    except Exception as e:
        logs.log(f"플러그인을 읽지 못했습니다: {e}", level="warn")
    try:
        SCHEDULER.apply()
    except Exception as e:
        logs.log(f"스케줄러 시작 실패: {e}", level="warn")

    def _auto_login_check():
        time.sleep(2)
        try:
            res = naver_login.check_login()
            LOGIN.update({"logged_in": res.get("logged_in"),
                          "checked_at": res.get("checked_at", ""),
                          "note": res.get("error", "")})
        except Exception as e:
            LOGIN["note"] = str(e)
    threading.Thread(target=_auto_login_check, daemon=True).start()
    try:
        if not config.remote_token():
            config.ensure_remote_token()
            logs.log("🔑 원격 접속 열쇠(remote_token)를 새로 만들었습니다. [설정] → 원격 연결 에서 확인하세요.")
    except Exception as e:
        logs.log(f"원격 접속 열쇠를 준비하지 못했습니다: {e}", level="warn")


@app.on_event("shutdown")
def on_shutdown():
    try:
        tunnel.stop_tunnel()
    except Exception:
        pass


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8787, log_level="warning")
