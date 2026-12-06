"""유튜브 10채널 예약 업로드 + 첫 댓글 (YouTube Data API v3).

준비물(사장님이 1회):
1) Google Cloud 콘솔에서 OAuth 클라이언트(데스크톱 앱) JSON을 내려받아 설정 화면에 경로 지정
2) [구글 연결] 버튼 → 브라우저에서 계정 선택·동의 (계정별로 따로 연결: free087809 / free816623 / free260902 / free12310124)
3) 채널별 설정은 channels.json

토큰은 이 PC의 %LOCALAPPDATA%\\BanjjakPcWorker\\tokens 에만 저장합니다(저장소에 안 올라감).

정직하게: 댓글 '고정(pin)'은 YouTube API에 기능이 없습니다.
 - 댓글 등록(commentThreads.insert)은 API로 자동
 - 고정은 유튜브 스튜디오에서 사장님이 한 번 눌러야 합니다 → 그래서 이 항목은 '반자동'
"""
import json
import os
from datetime import datetime, timedelta, timezone

from . import config, logs, paths

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/youtube.readonly",
]

KST = timezone(timedelta(hours=9))


def _libs():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "유튜브 API 패키지가 설치되지 않았습니다. [설치하기.bat]를 다시 실행해 주세요. "
            f"(원인: {e})"
        )
    return Request, Credentials, InstalledAppFlow, build, MediaFileUpload


def token_path(account: str) -> str:
    safe = "".join(ch for ch in account if ch.isalnum() or ch in "-_") or "default"
    return os.path.join(paths.TOKEN_DIR, f"youtube_{safe}.json")


def load_channels() -> list[dict]:
    cfg_path = os.path.join(paths.APP_DIR, "channels.json")
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("channels", [])
    except Exception:
        return []


def accounts() -> list[str]:
    seen = []
    for ch in load_channels():
        acc = ch.get("account") or "default"
        if acc not in seen:
            seen.append(acc)
    return seen


def is_connected(account: str) -> bool:
    return os.path.exists(token_path(account))


def get_service(account: str):
    Request, Credentials, InstalledAppFlow, build, _ = _libs()
    tp = token_path(account)
    if not os.path.exists(tp):
        raise RuntimeError(f"'{account}' 계정의 구글 연결이 없습니다. [구글 연결]을 먼저 눌러 주세요.")
    creds = Credentials.from_authorized_user_file(tp, SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(tp, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def connect(account: str, client_secret_path: str = "") -> dict:
    """브라우저 동의 창을 띄워 토큰을 저장합니다. (사장님이 계정 선택·동의)"""
    _, _, InstalledAppFlow, _, _ = _libs()
    cfg = config.load_config()
    secret = client_secret_path or cfg.get("youtube", {}).get("client_secret_path", "")
    if not secret or not os.path.exists(secret):
        raise ValueError(
            "구글 OAuth 클라이언트 JSON 파일이 없습니다. 설정 화면에서 파일 경로를 지정해 주세요."
        )
    flow = InstalledAppFlow.from_client_secrets_file(secret, SCOPES)
    logs.log(f"🔑 구글 로그인 창을 엽니다 ({account}) — 사장님이 계정을 고르고 동의해 주세요.")
    creds = flow.run_local_server(port=0, open_browser=True, authorization_prompt_message="")
    os.makedirs(paths.TOKEN_DIR, exist_ok=True)
    with open(token_path(account), "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    logs.log(f"✅ 유튜브 연결 완료 ({account})")
    return {"ok": True, "account": account, "token": token_path(account)}


def _rfc3339_kst(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt.astimezone(KST).isoformat(timespec="seconds")


def preview_payload(meta: dict) -> dict:
    """업로드 요청 본문만 미리 만들어 봅니다(전송 없음). 화면 '미리보기'에 사용."""
    publish_at = ""
    if meta.get("publish_at"):
        try:
            publish_at = _rfc3339_kst(datetime.fromisoformat(meta["publish_at"]))
        except Exception:
            publish_at = meta["publish_at"]
    status = {
        "privacyStatus": "private" if publish_at else (meta.get("privacy") or "private"),
        "selfDeclaredMadeForKids": bool(meta.get("made_for_kids", False)),
        "containsSyntheticMedia": bool(meta.get("altered_content", True)),
    }
    if publish_at:
        status["publishAt"] = publish_at
    snippet = {
        "title": meta.get("title", "")[:100],
        "description": meta.get("description", "")[:5000],
        "tags": [t.lstrip("#") for t in (meta.get("tags") or [])][:30],
        "categoryId": str(meta.get("category_id") or "22"),
        "defaultLanguage": "ko",
    }
    return {"snippet": snippet, "status": status}


def upload(account: str, video_path: str, meta: dict, playlist_id: str = "") -> dict:
    if not video_path or not os.path.exists(video_path):
        raise ValueError("업로드할 영상 파일을 찾지 못했습니다.")
    _, _, _, _, MediaFileUpload = _libs()
    body = preview_payload(meta)
    if "publishAt" in body["status"]:
        when = datetime.fromisoformat(body["status"]["publishAt"])
        if when <= datetime.now(KST):
            raise ValueError("예약 시각이 이미 지났습니다. 미래 시각으로 정해 주세요.")
    logs.log(f"⬆️ 유튜브 업로드 시작: {body['snippet']['title']} ({account})")
    service = get_service(account)
    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True)
    request = service.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            logs.log(f"   업로드 {int(status.progress() * 100)}%")
    video_id = response.get("id")
    logs.log(f"✅ 업로드 완료: https://youtu.be/{video_id}")

    playlist_ok = None
    if playlist_id:
        try:
            service.playlistItems().insert(
                part="snippet",
                body={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            ).execute()
            playlist_ok = True
            logs.log(f"📚 재생목록에 추가: {playlist_id}")
        except Exception as e:
            playlist_ok = False
            logs.log(f"재생목록 추가 실패: {e}", level="warn")

    return {
        "ok": True,
        "video_id": video_id,
        "url": f"https://youtu.be/{video_id}",
        "publish_at": body["status"].get("publishAt", ""),
        "playlist_added": playlist_ok,
        "account": account,
    }


def add_comment(account: str, video_id: str, text: str) -> dict:
    if not video_id or not text.strip():
        raise ValueError("영상 ID와 댓글 내용을 입력해 주세요.")
    service = get_service(account)
    res = service.commentThreads().insert(
        part="snippet",
        body={"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}},
    ).execute()
    comment_id = res.get("id", "")
    logs.log(f"💬 댓글 등록 완료 ({video_id}) → {comment_id}")
    logs.log("📌 고정(pin)은 API에 없습니다. 유튜브 스튜디오에서 그 댓글의 ⋮ → '고정'을 한 번 눌러 주세요.")
    return {
        "ok": True,
        "comment_id": comment_id,
        "video_id": video_id,
        "pinned": False,
        "manual_pin_required": True,
        "studio_url": f"https://studio.youtube.com/video/{video_id}/comments",
    }


def channel_status() -> list[dict]:
    """채널 설정과 연결 여부만 정리해서 돌려줍니다(네트워크 호출 없음)."""
    out = []
    for ch in load_channels():
        acc = ch.get("account") or "default"
        out.append({**ch, "connected": is_connected(acc)})
    return out
