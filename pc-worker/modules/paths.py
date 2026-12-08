"""프로그램이 쓰는 폴더 경로를 한곳에서 정합니다.

- 설정·브라우저 프로필·유튜브 토큰: %LOCALAPPDATA%\\BanjjakPcWorker (윈도우)
- 로그·출력물·썸네일: 프로그램 폴더 안 logs/ · output/ (폴더에 쓸 수 없으면 위 폴더 아래로)
"""
import os

APP_NAME = "BanjjakPcWorker"

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _local_appdata() -> str:
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        root = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(root, APP_NAME)


BASE_DIR = _local_appdata()


def _writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except Exception:
        return False


def _work_dir(name: str) -> str:
    """프로그램 폴더 안 이름 폴더. 못 쓰면 LOCALAPPDATA 아래 같은 이름."""
    preferred = os.path.join(APP_DIR, name)
    if _writable(preferred):
        return preferred
    fallback = os.path.join(BASE_DIR, name)
    os.makedirs(fallback, exist_ok=True)
    return fallback


CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
PROFILE_DIR = os.path.join(BASE_DIR, "profile")
TOKEN_DIR = os.path.join(BASE_DIR, "tokens")
LOG_DIR = _work_dir("logs")
SCREENSHOT_DIR = os.path.join(LOG_DIR, "screenshots")
OUTPUT_DIR = _work_dir("output")
UPLOAD_DIR = _work_dir("uploads")
DATA_DIR = _work_dir("data")                       # 링크 분석 결과·플러그인 저장값 (업데이트 때 보존)
APPLIED_DIR = os.path.join(DATA_DIR, "applied_ideas")
VIDEO_DIR = os.path.join(DATA_DIR, "video_analysis")   # 영상 분석 결과(기본 정보·자막·AI 분석)
PLUGIN_DIR = os.path.join(APP_DIR, "plugins")      # 플러그인 .py 를 넣는 폴더
DAILY_COUNT_PATH = os.path.join(BASE_DIR, "daily_counts.json")


def ensure_dirs():
    for d in (BASE_DIR, PROFILE_DIR, TOKEN_DIR, LOG_DIR, SCREENSHOT_DIR, OUTPUT_DIR, UPLOAD_DIR,
              DATA_DIR, APPLIED_DIR, VIDEO_DIR):
        os.makedirs(d, exist_ok=True)


ensure_dirs()
