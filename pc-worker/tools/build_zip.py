"""pc-worker.zip 만들기 — 배포용 압축 파일을 같은 규칙으로 다시 만듭니다.

실행(저장소 루트 work/ai-office 에서):
    python pc-worker/tools/build_zip.py

- 압축 안 경로는 `work/ai-office/pc-worker/...` 로 통일합니다(지금까지 배포해 온 zip 과 동일).
- 사장님 것(설정·로그·결과물·브라우저 로그인 프로필·.venv·data)은 넣지 않습니다.
"""
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))          # …/pc-worker/tools
APP = os.path.dirname(HERE)                                # …/pc-worker
REPO = os.path.dirname(APP)                                # …/ai-office
WORKSPACE = os.path.dirname(os.path.dirname(REPO))         # /workspace (work/ai-office 아래)
OUT = os.path.join(REPO, "pc-worker.zip")
# 압축 안 경로는 지금까지 배포해 온 zip 과 같게 'work/ai-office/pc-worker/…'
ARC_ROOT = os.path.relpath(APP, WORKSPACE).replace(os.sep, "/")

SKIP_DIRS = {"__pycache__", ".venv", "venv", "data", "logs", "output", "uploads",
             "browser_profile", "profile", "tokens", ".git"}
SKIP_FILES = {"config.json", "ui_state.json", "daily_counts.json", "channel_ids.json", ".env"}


def wanted(path: str) -> bool:
    rel = os.path.relpath(path, APP).replace(os.sep, "/")
    parts = rel.split("/")
    if any(p in SKIP_DIRS for p in parts[:-1]):
        return False
    if parts[-1] in SKIP_FILES or parts[-1].endswith((".pyc", ".log")):
        return False
    if parts[0] == "tools" and parts[-1].startswith(("cloudflared", ".write_test")):
        return False
    return True


def main() -> int:
    files = []
    for base, dirs, names in os.walk(APP):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in sorted(names):
            full = os.path.join(base, name)
            if wanted(full):
                files.append(full)
    files.sort(key=lambda p: os.path.relpath(p, APP).replace(os.sep, "/"))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for full in files:
            arc = ARC_ROOT + "/" + os.path.relpath(full, APP).replace(os.sep, "/")
            z.write(full, arc)
    print(f"{OUT}  {os.path.getsize(OUT):,} bytes  {len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
