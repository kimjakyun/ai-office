"""공개 웹앱(AI 비서실 · PC작업실)에서 이 PC 작업실을 부를 수 있게 CORS 를 엽니다.

- 모든 출처를 열지 않습니다. 아래 목록(사장님 사이트 · 노트북 로컬 화면)만 허용합니다.
- CORS 는 '브라우저가 남의 사이트에서 온 요청의 응답을 읽어도 되는지'만 정합니다.
  실제 실행 권한은 그대로 X-Worker-Token 검사가 맡습니다(허용 출처라도 열쇠가 없으면 401).
- PCW_CORS_ORIGINS 환경 변수(쉼표 구분)로 바꿀 수 있습니다.
"""
import os

from fastapi.middleware.cors import CORSMiddleware

# 브라우저는 한글 도메인을 punycode 로 보냅니다.
DEFAULT_ORIGINS = (
    "https://xn--vk1bx9yg7cgdn6juyjg7d.kr",          # 대전에어컨청소.kr
    "https://www.xn--vk1bx9yg7cgdn6juyjg7d.kr",
    "https://kimjakyun.github.io",                    # GitHub Pages 주소로 열었을 때
)
# 노트북에서 직접 여는 화면(http://127.0.0.1:8787)
LOCAL_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"


def origins() -> list[str]:
    raw = os.environ.get("PCW_CORS_ORIGINS")
    if raw is None:
        return list(DEFAULT_ORIGINS)
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def install(app) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins(),
        allow_origin_regex=LOCAL_ORIGIN_REGEX,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Worker-Token", "Authorization"],
        expose_headers=["Content-Type"],
        max_age=600,
    )
