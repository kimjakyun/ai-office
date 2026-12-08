"""설정 저장/불러오기.

- 실제 키·비밀번호는 이 PC의 %LOCALAPPDATA%\\BanjjakPcWorker\\config.json 에만 저장합니다.
- 저장소(깃허브)에는 어떤 키도 들어가지 않습니다.
- 화면에는 키를 마스킹해서 보여 줍니다. (예: sk-ab…7f2c)
"""
import copy
import json
import os
import secrets
import threading

from . import paths

LOCK = threading.RLock()

DEFAULTS = {
    # 원격 연결(터널)에서 쓰는 열쇠. 비어 있으면 서버가 처음 켤 때 새로 만들어 저장합니다.
    "remote_token": "",
    "llm": {
        "base_url": "https://api.apinex.bond/v1",
        "api_key": "",
        "model": "gpt-4o-mini",
    },
    "tts_voice": "ko-KR-InJoonNeural",
    "brand": {
        "name": "반짝반짝홈케어",
        "phone": "010-3430-6000",
        "region": "대전·세종",
    },
    "naver": {
        "blog_id": "free4253",
        "place_manager_id": "11782012",
        "place_id": "2047663721",
        "clip_url": "https://clipcreators.naver.com/web",
        "adpost_url": "https://adpost.naver.com/",
        # 브랜드 커넥트(쇼핑 커넥트) — 링크 발급은 노트북의 네이버 로그인 세션으로만 됩니다.
        "brandconnect_space": "1020977189976384",
        "brandconnect_url": "",
    },
    # 인포크링크(link.inpock.co.kr). 비밀번호는 이 PC의 config.json 에만 저장됩니다.
    "inpock": {
        "handle": "free816623",
        "username": "",
        "password": "",
    },
    "daangn": {"business_id": "3054118"},
    "tistory": {"blog": "gajeonbaekgwa", "publish": False},
    "publer": {"url": "https://app.publer.com/"},
    "tiktok": {"handle": "free816623", "url": "https://www.tiktok.com/messages?lang=ko-KR"},
    "benefit": {"site": "https://www.tqueens.com/"},
    "youtube": {
        "client_secret_path": "",
        "token_path": "",
        "default_category_id": "22",
    },
    "limits": {"blog_per_day": 1, "place_per_day": 1},
    # 블로그 이웃 소통(대댓글·이웃 댓글·이웃하기). 실제 상한은 모듈의 SAFE_CAPS 가 한 번 더 자릅니다.
    "blog_social": {
        "reply_limit": 10,
        "reply_posts": 12,
        "neighbor_comment_limit": 5,
        "add_neighbor_limit": 3,
        "keywords": ["대전", "유성구", "세종", "에어컨청소", "청소"],
        "mutual": False,
        "greeting": "",
        "max_age_days": 2,
    },
    # 제휴(파트너스) 수익 설정. 키는 이 PC의 config.json 에만 저장됩니다.
    "affiliate": {
        "coupang_access_key": "",
        "coupang_secret_key": "",
        "kakao_openchat": "",
        "disclosure": "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
    },
    "hotdeal": {"limit": 20},
    # 네이버 쓰기 작업은 기본 '미리보기 후 확인'입니다. 자동 실행은 항목별로 켭니다.
    "auto": {
        "blog_draft": False,
        "place_news": False,
        "daangn_news": False,
        "tistory_publish": False,
        "youtube_upload": False,
        "youtube_comment": False,
        "clip_upload": False,
        "publer_post": False,
        "tiktok_draft": False,
        "adpost_read": True,
        "monitor": True,
        "research": True,
        "thumbnail": True,
        "shorts_build": False,
        "benefit_apply": False,
        "blog_social": False,
    },
    "routine": {"enabled": False, "start_time": "05:00"},
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config() -> dict:
    with LOCK:
        raw = {}
        if os.path.exists(paths.CONFIG_PATH):
            try:
                with open(paths.CONFIG_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except Exception:
                raw = {}
        return _merge(DEFAULTS, raw)


def save_config(cfg: dict) -> dict:
    """받은 설정을 기본값과 합쳐 저장합니다. 빈 값/가림표시(•)는 기존 값 유지."""
    with LOCK:
        current = load_config()
        new = _merge(current, cfg or {})
        incoming_key = (cfg or {}).get("llm", {}).get("api_key", None)
        if incoming_key is not None and (incoming_key.strip() == "" or "•" in incoming_key):
            new["llm"]["api_key"] = current.get("llm", {}).get("api_key", "")
        aff_in = (cfg or {}).get("affiliate") or {}
        for key in ("coupang_access_key", "coupang_secret_key"):
            value = aff_in.get(key)
            if value is not None and (not str(value).strip() or "•" in str(value)):
                new["affiliate"][key] = current.get("affiliate", {}).get(key, "")
        inp_in = (cfg or {}).get("inpock") or {}
        pw = inp_in.get("password", None)
        if pw is not None and (not str(pw).strip() or "•" in str(pw)):
            new["inpock"]["password"] = current.get("inpock", {}).get("password", "")
        incoming_token = (cfg or {}).get("remote_token", None)
        if incoming_token is not None and (not str(incoming_token).strip() or "•" in str(incoming_token)):
            new["remote_token"] = current.get("remote_token", "")
        os.makedirs(os.path.dirname(paths.CONFIG_PATH), exist_ok=True)
        with open(paths.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(new, f, ensure_ascii=False, indent=2)
        return new


def ensure_remote_token() -> str:
    """원격 접속 열쇠를 읽고, 비어 있으면 새로 만들어 설정에 저장합니다."""
    with LOCK:
        token = str(load_config().get("remote_token") or "").strip()
        if token:
            return token
        token = secrets.token_urlsafe(24)
        save_config({"remote_token": token})
        return token


def remote_token() -> str:
    with LOCK:
        return str(load_config().get("remote_token") or "").strip()


def mask(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "•" * len(secret)
    return f"{secret[:4]}{'•' * 6}{secret[-4:]}"


def public_view(cfg: dict) -> dict:
    """화면으로 내보내는 설정. 실제 키는 절대 그대로 내보내지 않습니다."""
    view = copy.deepcopy(cfg)
    key = view.get("llm", {}).get("api_key", "")
    view["llm"]["api_key"] = mask(key)
    view["llm"]["has_key"] = bool(key)
    aff = view.get("affiliate") or {}
    ck = aff.get("coupang_access_key", "")
    cs = aff.get("coupang_secret_key", "")
    aff["coupang_access_key"] = mask(ck)
    aff["coupang_secret_key"] = mask(cs)
    aff["has_coupang"] = bool(ck and cs)
    view["affiliate"] = aff
    ip = view.get("inpock") or {}
    ip["password"] = mask(ip.get("password", ""))
    ip["has_password"] = bool((cfg.get("inpock") or {}).get("password"))
    view["inpock"] = ip
    # 화면으로는 가린 값만 보냅니다. 진짜 토큰은 로컬 요청의 /api/state remote 항목에서만 나갑니다.
    view["remote_token"] = mask(view.get("remote_token", ""))
    return view
