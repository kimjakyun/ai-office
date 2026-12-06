"""대시보드 화면(ui/index.html)과 미리보기(preview.html)를 같은 코드에서 만듭니다.

- 루틴 목록은 modules/routine.py 에서 그대로 가져옵니다(화면과 코드가 어긋나지 않게).
- preview.html 은 같은 HTML 에 PREVIEW=true 만 바꾼 것이라 디자인이 100% 같습니다.

실행: python tools/make_preview.py
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import routine  # noqa: E402

DEMO = {
    "version": "2.0",
    "now": "2026-12-06 (일) 17:53",
    "preview": True,
    "login": {
        "logged_in": False,
        "checked_at": "12-06 17:52",
        "note": "노트북에서 아직 네이버 로그인을 하지 않았습니다",
    },
    "config": {
        "llm": {"base_url": "https://api.apinex.bond/v1", "model": "gpt-4o-mini",
                "api_key": "sk-ab••••••7f2c", "has_key": True},
        "brand": {"name": "반짝반짝홈케어", "phone": "010-3430-6000", "region": "대전·세종"},
        "naver": {"blog_id": "free4253", "place_manager_id": "11782012", "place_id": "2047663721"},
        "daangn": {"business_id": "3054118"},
        "limits": {"blog_per_day": 1, "place_per_day": 1},
        "youtube": {"client_secret_path": ""},
        "auto": {
            "blog_draft": False, "place_news": False, "daangn_news": False, "tistory_publish": False,
            "youtube_upload": False, "youtube_comment": False, "clip_upload": False, "publer_post": False,
            "tiktok_draft": False, "adpost_read": True, "monitor": True, "research": True,
            "thumbnail": True, "shorts_build": False, "benefit_apply": False,
        },
    },
    "routine": {
        "items": [],
        "summary": routine.summary(),
        "blocked": routine.BLOCKED_CAPABILITIES,
    },
    "scheduler": {"enabled": False, "start_time": "05:00", "last": {}},
    "today": {"blog": 1, "place": 1, "clip": 0, "daangn": 0, "yt_upload": 0},
    "logs": [
        {"seq": 0, "time": "05:00", "level": "info", "msg": "🌅 하루 루틴 시작 — 자동 2개(읽기), 확인 대기 13개"},
        {"seq": 1, "time": "05:02", "level": "info", "msg": "✍️ 블로그 초안 생성: 난방기 첫 가동 전, 곰팡이 냄새 없애는 분해세척 순서 (공백 제외 1,487자)"},
        {"seq": 2, "time": "05:06", "level": "info", "msg": "💾 네이버 블로그에 임시저장했습니다. 폰에서 확인 후 발행하세요."},
        {"seq": 3, "time": "05:21", "level": "info", "msg": "📣 스마트플레이스 새소식을 올렸습니다."},
        {"seq": 4, "time": "05:30", "level": "warn", "msg": "⚠️ 당근 로그인 세션이 만료되었습니다. 반자동으로 전환합니다."},
        {"seq": 5, "time": "07:02", "level": "info", "msg": "💰 애드포스트 읽기 완료 · 검수중"},
        {"seq": 6, "time": "09:12", "level": "info", "msg": "🔎 노출 점검 16곳: 정상 14 · 주의 0 · 확인 불가 2"},
        {"seq": 7, "time": "09:12", "level": "warn", "msg": "카카오맵: 카카오가 자동 접속을 막습니다(HTTP 403) — 브라우저 점검 필요"},
    ],
    "jobs": [],
    "ui": {
        "blog_form": {
            "topic": "주거/인테리어 — 난방기 첫 가동 냄새",
            "title": "난방기 첫 가동 전, 곰팡이 냄새 없애는 분해세척 순서",
            "body": (
                "12월 들어 난방기를 처음 켰더니 퀴퀴한 냄새가 났다는 연락이 늘었습니다.\n"
                "대전 유성구 아파트에서 4way 난방기를 분해해 보면, 필터는 깨끗한데 열교환기 핀 사이에 먼지가 눌러붙어 있는 경우가 많습니다.\n"
                "\n"
                "[사진 1]\n"
                "\n"
                "먼지는 난방을 켤 때마다 타면서 냄새가 됩니다.\n"
                "겉만 닦으면 다음 달에 또 같은 냄새가 돌아옵니다.\n"
                "\n"
                "[사진 2]\n"
                "\n"
                "분해세척은 송풍팬과 열교환기를 떼어내 100bar 고압수로 씻고, 피톤치드 연막살균까지 하는 작업입니다.\n"
                "2in1은 17~20만 원, 벽걸이는 8만 원부터, 스탠드는 13만 원, 4way는 15만 원 선입니다.\n"
                "\n"
                "[사진 3]\n"
                "\n"
                "대전·세종 출장은 010-3430-6000으로 연락 주시면 됩니다."
            ),
            "tags": ["대전에어컨청소", "난방기청소", "시스템에어컨청소", "4way청소", "세종에어컨청소",
                     "에어컨분해세척", "곰팡이냄새", "유성구에어컨청소", "겨울철가전관리", "반짝반짝홈케어"],
            "images": [],
        },
        "place_form": {
            "title": "난방기 첫 가동, 곰팡이·분진 냄새는 분해세척으로",
            "body": ("난방기를 처음 켜면 먼지가 타면서 곰팡이·분진 냄새가 납니다. 겉만 닦으면 다음 달에 다시 돌아옵니다.\n"
                     "반짝반짝홈케어는 대전·세종 출장으로 송풍팬·열교환기를 분해해 100bar 고압세척하고 피톤치드 연막살균까지 합니다.\n"
                     "상담 010-3430-6000"),
            "images": [],
        },
        "thumb_form": {"text": "난방기 곰팡이", "photo_path": ""},
        "shorts_form": {"topic": "겨울철 난방기 냄새, 필터만 닦으면 안 되는 이유"},
        "clip_form": {"title": "", "video_path": ""},
    },
    "last": {
        "blog": {"at": "12-06 05:06", "result": {"ok": True, "status": "draft_saved", "title": "난방기 첫 가동 전, 곰팡이 냄새 없애는 분해세척 순서"}},
        "place": {"at": "12-06 05:21", "result": {"ok": True, "status": "posted", "title": "난방기 첫 가동, 곰팡이·분진 냄새는 분해세척으로"}},
        "adpost": {"at": "12-06 07:02", "result": {"ok": True, "검수상태": "검수중 (12-01 재검수 신청)", "금액후보": ["0원", "예시 12,340원"], "security_block": False, "checked_at": "12-06 07:02"}},
        "monitor": {"at": "12-06 09:12", "result": {
            "summary": {"ok": 14, "warn": 0, "unknown": 2, "total": 16},
            "rows": [
                {"name": "네이버 플레이스", "status": "정상", "detail": "업체명 확인됨 · 대표키워드 노출", "checked_at": "12-06 09:12"},
                {"name": "네이버 블로그", "status": "정상", "detail": "최신 글 확인됨", "checked_at": "12-06 09:12"},
                {"name": "티스토리 가전백과", "status": "정상", "detail": "최신 글 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 마음뭉클", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 1분컷시네마", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 원피스극장", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 명품실속상회", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 웹툰극장", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 유자몽만물", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 인생 한 페이지", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 오늘의 30초 이슈", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 Warm Note Café", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "유튜브 Velvet Lyric Café", "status": "정상", "detail": "최신 영상 확인됨", "checked_at": "12-06 09:12"},
                {"name": "홈페이지", "status": "정상", "detail": "응답 200", "checked_at": "12-06 09:12"},
                {"name": "카카오맵", "status": "확인 불가", "detail": "카카오가 자동 접속을 막습니다(HTTP 403) — 브라우저 점검 필요", "checked_at": "12-06 09:12"},
                {"name": "네이버 애드포스트", "status": "확인 불가", "detail": "로그인 세션 필요 — [애드포스트] 탭에서 확인", "checked_at": "12-06 09:12"},
            ]}},
    },
    "adpost_sample": {
        "검수상태": "검수중 (12-01 재검수 신청)",
        "금액후보": ["0원", "예시 12,340원"],
        "security_block": False,
        "checked_at": "12-06 07:02",
    },
    "research_sample": {
        "keywords": {
            "대전에어컨청소": ["대전에어컨청소비용", "대전시스템에어컨청소", "유성구에어컨청소", "대전에어컨분해세척"],
            "시스템에어컨청소": ["시스템에어컨청소가격", "4way에어컨청소", "천장형에어컨청소", "시스템에어컨분해"],
            "세종에어컨청소": ["세종시에어컨청소", "세종아파트에어컨청소", "세종시스템에어컨"],
            "난방기청소": ["난방기분해세척", "난방기곰팡이냄새", "겨울철난방기청소"],
            "에어컨분해세척": ["에어컨분해세척비용", "에어컨고압세척", "에어컨피톤치드"],
        },
        "news": [
            {"title": "겨울철 실내 공기 관리, 난방기 청소가 먼저입니다", "date": "12-06 08:10"},
            {"title": "에어컨 분해세척, 겉만 닦는 것과 무엇이 다른가", "date": "12-06 07:40"},
        ],
        "note": "미리보기 예시 값입니다. 실제로는 네이버 자동완성·구글 뉴스 RSS를 그때그때 읽습니다.",
    },
    "youtube_channels": [
        {"name": "마음뭉클", "handle": "@maeum-mungkeul", "account": "free087809", "connected": False},
        {"name": "1분컷시네마", "handle": "@1mincut", "account": "free087809", "connected": False},
        {"name": "원피스극장", "handle": "@onepiecegeukjang", "account": "free087809", "connected": False},
        {"name": "명품실속상회", "handle": "@myeongpumsilsok", "account": "free087809", "connected": False},
        {"name": "웹툰극장", "handle": "@webtoongeukjang", "account": "free816623", "connected": False},
        {"name": "유자몽만물", "handle": "@유자몽만물", "account": "free816623", "connected": False},
        {"name": "인생 한 페이지", "handle": "@인생한페이지-d3m", "account": "free260902", "connected": False},
        {"name": "오늘의 30초 이슈", "handle": "@30secissue", "account": "free260902", "connected": False},
        {"name": "Warm Note Café", "handle": "@warmnotecafe", "account": "free12310124", "connected": False},
        {"name": "Velvet Lyric Café", "handle": "@velvetlyriccafe", "account": "free12310124", "connected": False},
    ],
    "paths": {"log": r"C:\Users\사장님\Desktop\pc-worker\logs",
              "output": r"C:\Users\사장님\Desktop\pc-worker\output",
              "screenshot": r"C:\Users\사장님\Desktop\pc-worker\logs\screenshots"},
}

# 루틴 항목에 미리보기용 '최근 실행' 표시를 붙입니다.
LAST_RUN = {
    "blog": "12-06 05:06", "place": "12-06 05:21", "adpost": "12-06 07:02",
    "monitor": "12-06 09:12", "research": "12-06 04:31", "thumbnail": "12-06 07:21",
}
for _it in routine.ITEMS:
    _row = dict(_it)
    _row["running"] = False
    _row["last"] = {"at": LAST_RUN[_it["id"]]} if _it["id"] in LAST_RUN else None
    DEMO["routine"]["items"].append(_row)


def build():
    src = os.path.join(BASE, "ui", "index.html")
    with open(src, "r", encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(DEMO, ensure_ascii=False, indent=1)
    if "/*__DEMO_STATE__*/" in html:
        html = html.replace("/*__DEMO_STATE__*/ null", payload)
    else:
        # 이미 채워진 경우: 기존 DEMO 블록을 새 내용으로 교체
        start = html.index("const DEMO = ")
        end = html.index("\nlet S = null;")
        html = html[:start] + "const DEMO = " + payload + ";" + html[end:]

    with open(src, "w", encoding="utf-8") as f:
        f.write(html)
    preview = html.replace("const PREVIEW = false;", "const PREVIEW = true;", 1)
    out = os.path.join(BASE, "preview.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(preview)
    print("wrote", src)
    print("wrote", out)
    print("루틴 요약:", routine.summary())


if __name__ == "__main__":
    build()
