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
from modules.version import VERSION  # noqa: E402

DEMO = {
    "version": "2.6.0",
    "now": "2026-12-08 (화) 17:05",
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
    "shorts_maker": {
        "at": "12-10 20:12",
        "result": {
            "ok": True, "mp4": "", "name": "shorts_20261210_201200.mp4",
            "duration": 24.7, "size_mb": 4.1, "clips": 3, "cuts": 13,
            "hook": "에어컨 냄새 참지 마세요",
            "cues": [{"text": "겨울에 난방기를 처음 켜면", "start": 0, "end": 3.1},
                     {"text": "퀴퀴한 냄새가 납니다.", "start": 3.1, "end": 6.0}],
        },
    },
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
    "plugins": [
        {"id": "soomgo_profile", "name": "숨고 프로필 점검·수정", "icon": "🧰", "version": "1.0",
         "description": "숨고(soomgo.com) 고수 프로필을 읽어 오고, 한줄소개·상세설명을 고쳐 저장합니다. 점검은 아무것도 바꾸지 않습니다.",
         "tab": "", "action_label": "실행", "file": "soomgo_profile.py", "loaded_at": "12-08 11:30",
         "fields": [{"key": "mode", "label": "모드 (점검 / 수정)", "type": "text", "placeholder": "점검  또는  수정"},
                    {"key": "headline", "label": "한줄소개 (수정할 때)", "type": "text",
                     "placeholder": "예: 에어컨 분해세척 전문 · 자격증 2개 보유"},
                    {"key": "description", "label": "서비스 상세설명 (수정할 때)", "type": "textarea",
                     "placeholder": "비우면 그대로 둡니다."}]},
        {"id": "sample_memo", "name": "빠른 메모", "icon": "🧩", "version": "1.0",
         "description": "회의·작업 중 떠오른 아이디어를 적어 두면 data/memos.json 에 쌓입니다. 플러그인 예제이기도 합니다.",
         "tab": "", "action_label": "메모 저장", "file": "sample_memo.py", "loaded_at": "12-06 21:40",
         "fields": [{"key": "text", "label": "메모", "type": "textarea",
                     "placeholder": "예: 마음뭉클 12화 오프닝에 이 문장 써보기"},
                    {"key": "tag", "label": "분류 (선택)", "type": "text", "placeholder": "아이디어 / 할 일 / 링크"}]},
    ],
    "plugin_errors": [],
    "remote": {
        "running": True,
        "url": "https://quiet-river-1234.trycloudflare.com",
        "token": "예시-토큰-미리보기에서는-가짜값입니다",
        "error": "",
        "started": "2026-12-07 22:35:10",
        "local_url": "http://127.0.0.1:8787",
        "installed": True,
        "request_is_remote": False,
    },
    "system": {
        "version": "2.5",
        "update_url": "https://대전에어컨청소.kr/ai-office/pc-worker/version.json",
        "zip_url": "https://대전에어컨청소.kr/ai-office/pc-worker.zip",
        "last_update": {"at": "12-07 22:30", "result": {
            "ok": True, "current": "2.3", "latest": "2.3", "has_update": False,
            "notes": [], "checked_at": "2026-12-06 21:05:12",
            "zip_url": "https://대전에어컨청소.kr/ai-office/pc-worker.zip"}},
    },
    "console": {
        "messages": [
            {"id": "m1", "at": "2026-12-10 08:41:02", "role": "user", "text": "오늘 블로그 올려"},
            {"id": "m2", "at": "2026-12-10 08:41:02", "role": "console",
             "text": "⚠️ 확인 후 실행 · 블로그 발행 — 임시저장된 글을 열어 태그를 넣고 실제로 발행합니다.\n\n되돌리기 어려운 일이라 [실행]을 눌러야 실제로 합니다."},
            {"id": "m3", "at": "2026-12-10 08:43:11", "role": "result", "ok": True,
             "text": "✅ 블로그 발행 — 발행 완료\n✅ 틱톡 초안 — 받은편지함으로 보냄"},
            {"id": "m4", "at": "2026-12-10 08:44:30", "role": "user", "text": "오늘 뭐 했어?"},
            {"id": "m5", "at": "2026-12-10 08:44:31", "role": "result", "ok": True,
             "text": "✅ 오늘 현황 — blog 1, place 1 · 피클 전달 대기 2건"}
        ],
        "pending_plans": [],
        "suggestions": ["오늘 블로그 올려", "플레이스 새소식 올려", "틱톡 초안 보내",
                        "티스토리 원고 넣어", "오늘 뭐 했어?", "피클에게 물어봐: 이번 주 유튜브 업로드 일정"],
        "labels": {},
        "daily_path": r"C:\Users\사장님\Desktop\pc-worker\data\daily\2026-12-10.md",
    },
    "queue": {
        "counts": {"outbox": 2, "outbox_pending": 2, "inbox": 1, "inbox_pending": 1},
        "pending": [
            {"id": "q1", "created_at": "2026-12-10 08:44:10", "to": "유나", "from": "사장님",
             "subject": "유자몽 113번 틱톡·인스타 예약", "body": "111~113번 예약 올려줘", "status": "pending"},
            {"id": "q2", "created_at": "2026-12-10 08:46:02", "to": "피클(메인)", "from": "사장님",
             "subject": "노트북 원격 주소가 또 바뀜", "body": "재시작하면 새 주소를 다시 알려 주세요", "status": "pending"},
        ],
        "inbox": [
            {"id": "q3", "created_at": "2026-12-10 08:47:20", "to": "사장님", "from": "완",
             "subject": "답: 유자몽 113번", "body": "111·112번은 예약 완료, 113번은 영상 렌더 중", "status": "pending"},
        ],
        "people": ["피클(메인)", "유나", "완", "아버지", "어머니", "장인어른", "장모님", "사장님"],
        "note": "큐는 파일로만 쌓입니다. 피클(메인)이 깨어날 때 실제로 전달하며, 큐가 스스로 밖으로 보내지 않습니다.",
        "paths": {"outbox": r"...\data\pickle_queue\outbox", "inbox": r"...\data\pickle_queue\inbox"},
    },
    "selfupdate": {
        "version": "2.7.0",
        "pending": [{"id": "p1", "summary": "하루 루틴 맨 위에 오늘 한 일 합계 크게 보여주기",
                     "risk": "low", "state": "preview", "created_at": "2026-12-10 08:45"}],
        "history": [{"at": "2026-12-10 08:45", "ok": True, "summary": "작업 대화·피클 큐·자가 수정 탭 추가",
                     "files": ["ui/index.html"], "version": "2.6.26 → 2.7.0", "restart_required": True}],
        "last": {"id": "p1", "summary": "하루 루틴 맨 위에 오늘 한 일 합계 크게 보여주기",
                 "risk": "low", "state": "preview", "created_at": "2026-12-10 08:45", "files": ["ui/index.html"]},
        "paths": {"backup": r"...\data\backup", "dir": r"...\data\self_update"},
        "rules": "위험한 변경(계정·결제·외부 전송)은 자동 적용하지 않고 승인 대기로 둡니다.",
    },
    "link_recent": [
        {"id": "20261206-211200_조용한-새벽", "at": "2026-12-06T21:12:00",
         "url": "https://www.youtube.com/watch?v=예시영상", "title": "조용한 새벽, 40대가 다시 일어서는 이야기",
         "mode": "meeting", "one_line": "감정선은 배우지만 우리 톤에 맞게 8초 오프닝만 바꾸자"},
        {"id": "20261206-204455_블로그-상위노출", "at": "2026-12-06T20:44:55",
         "url": "https://example.com/blog/seo-tips", "title": "동네 업체 블로그 상위노출 5가지",
         "mode": "meeting", "one_line": "사진 15장·지역명 반복은 이미 하고 있음, 나머지 2개만 적용"},
    ],
    "video_recent": [
        {"id": "20261208-165705_조회수-멈추는-이유", "at": "2026-12-08T16:57:05",
         "url": "https://youtu.be/HZOs4Khi4A8", "title": "조회수 나오다가 갑자기 멈추는 진짜 이유, 유튜브 업로드 후 절대 금지 행동 7가지",
         "channel": "온라인 사장, 온라인에서 월세받기", "views": 154000, "mode": "ai",
         "one_line": "조회수 정체라는 초보 크리에이터의 고민을 제목·썸네일로 직격한 정보형 롱폼"},
    ],
    "video_result": {
        "ok": True, "mode": "ai", "error": "",
        "url": "https://youtu.be/HZOs4Khi4A8", "memo": "", "channel": "",
        "at": "2026-12-08T16:57:05",
        "video": {
            "video_id": "HZOs4Khi4A8", "kind": "watch", "format": "롱폼",
            "platform": "youtube", "platform_label": "유튜브", "sources": ["yt-dlp", "oembed"],
            "url": "https://youtu.be/HZOs4Khi4A8",
            "title": "조회수 나오다가 갑자기 멈추는 진짜 이유, 유튜브 업로드 후 절대 금지 행동 7가지",
            "channel": "온라인 사장, 온라인에서 월세받기", "length": "12:31",
            "views": 154000, "likes": 4200, "comments": 310, "published": "2026-11-28",
            "transcript": "조회수 나오다가 갑자기 멈춘 적 있으시죠? " * 60,
            "transcript_source": "ko (자동)",
            "tags": ["유튜브", "조회수", "유튜브 알고리즘", "크리에이터", "유튜브 수익"],
            "thumbnail": "https://i.ytimg.com/vi/HZOs4Khi4A8/hqdefault.jpg",
            "frames": [], "images_used": 1, "resolution": "1920x1080", "fps": "30",
            "note": ""},
        "analysis": {
            "one_line": "조회수 정체라는 초보 크리에이터의 고민을 제목·썸네일로 직격한 정보형 롱폼",
            "format": "롱폼", "target_viewer": "유튜브를 막 시작해 조회수 정체를 겪는 크리에이터",
            "hook": {"first_5s": "조회수 나오다가 갑자기 멈춘 적 있으시죠?",
                      "type": "질문형", "why": "겪은 일을 그대로 짚어 내 이야기처럼 느끼게 함", "strength": "강"},
            "structure": [
                {"time": "0:00~0:08", "beat": "훅", "what": "조회수가 멈춘 상황을 질문으로 던짐", "role": "이탈 방지"},
                {"time": "0:08~1:10", "beat": "문제", "what": "왜 멈추는지 3가지 이유", "role": "기대 만들기"},
                {"time": "1:10~9:40", "beat": "본론", "what": "업로드 후 금지 행동 7가지", "role": "저장 유도"},
                {"time": "9:40~끝", "beat": "마무리", "what": "다음 영상 예고와 구독 요청", "role": "재방문"}],
            "captions": {"style": "짧은 구어체 한 줄 자막, 숫자·금지 표시 강조",
                          "examples": ["첫 번째, 올리고 바로 수정하기", "일곱 번째, 같은 영상 다시 올리기"],
                          "pacing": "2~3초마다 자막 교체, 말은 빠르게", "note": "자동 자막 기준"},
            "edit": {"tempo": "3~4초 간격 컷, 화면 전환 빠름", "cuts": "스튜디오 화면 + 예시 화면을 번갈아",
                     "effects": "숫자 카운터와 그래프 하락 애니메이션",
                     "frames": [{"index": 1, "at": "0.50초", "sees": "빨간 숫자 7과 경고 아이콘"},
                                {"index": 2, "at": "6.25초", "sees": "하락 그래프와 자막 한 줄"}]},
            "thumbnail": {"seen": True, "text": "영상 업로드 후 절대 하지말아야 할 7가지",
                           "layout": "위쪽에 유튜브 스튜디오 경고 화면, 아래쪽에 하락 그래프",
                           "colors": "검은 배경 + 흰색·빨간색 글자 + 초록 그래프",
                           "why_click": "내 채널에 생긴 일 같은 공포와 궁금증을 동시에 자극"},
            "success_factors": [
                {"factor": "문제 제기형 제목", "evidence": "제목이 조회수 정체를 그대로 언급", "copyable": "응용"},
                {"factor": "숫자 7가지 약속", "evidence": "끝까지 볼 이유를 미리 제시", "copyable": "그대로"}],
            "apply": [
                {"channel": "마음뭉클", "what": "첫 문장을 시청자 상황 질문으로",
                 "how": "대본 1문장을 '~한 적 있으시죠?' 형태로 바꾼다", "effort": "10분", "priority": "1순위"},
                {"channel": "오늘의 30초 이슈", "what": "30초 안에 3가지로 줄여 쓰기",
                 "how": "7가지를 3가지로 줄이고 마지막에 한 문장 정리", "effort": "15분", "priority": "2순위"}],
            "risks": ["공포 자극이 과하면 채널 톤과 어긋남 — 우리 채널은 정보 중심으로"],
            "next_action": "마음뭉클 다음 화 대본 첫 문장을 질문형으로 바꾸기",
            "data_note": "자막(자동) + 제목·썸네일 이미지로 판단"},
        "saved": {"folder": "20261208-165705_조회수-멈추는-이유",
                  "path": "data/video_analysis/20261208-165705_조회수-멈추는-이유"},
        "markdown": "# 영상 분석 — 조회수 나오다가 갑자기 멈추는 진짜 이유\n\n(미리보기 예시)",
        "report": "[영상 분석 보고] 유튜브 · 조회수 나오다가 갑자기 멈추는 진짜 이유\n- (미리보기 예시)",
        "copy_prompt": "유튜브 영상 하나 분석해서 우리 채널에 적용할 점을 정리해 줘.",
    },
    "applied_rules": {
        "count": 2, "updated_at": "2026-12-11T04:30:00",
        "rules": [
            {"kind": "후킹", "text": "첫 2줄 후킹은 이런 방식으로: \"조회수 나오다가 갑자기 멈춘 적 있으시죠?\" (질문형)",
             "platform": "유튜브", "source_title": "조회수 나오다가 갑자기 멈추는 진짜 이유"},
            {"kind": "편집", "text": "편집 템포: 3~4초 간격 컷, 화면 전환 빠름",
             "platform": "유튜브", "source_title": "조회수 나오다가 갑자기 멈추는 진짜 이유"}],
        "sources": [{"at": "2026-12-11T04:30:00", "platform": "youtube",
                     "title": "조회수 나오다가 갑자기 멈추는 진짜 이유", "url": "https://youtu.be/HZOs4Khi4A8", "count": 2}],
        "path": "data/applied_rules.json",
    },
    "blog_social": {
        "total": {"replied": 14, "commented": 9, "neighbors": 7},
        "today": {"reply_my": 2, "neighbor_comment": 1, "add_neighbor": 0},
        "caps": {"safe": {"reply_my": 15, "neighbor_comment": 8, "add_neighbor": 8},
                 "daily": {"reply_my": 20, "neighbor_comment": 12, "add_neighbor": 15},
                 "defaults": {"reply_my": 10, "neighbor_comment": 5, "add_neighbor": 5},
                 "delay": [4, 9]},
        "history_path": r"data\blog_social_history.json",
        "recent": [
            {"kind": "대댓글", "at": "2026-12-08T09:12:00", "who": "은비쓰",
             "text": "넵, 지금 의뢰하시면 비수기 가격으로 진행합니다.", "post": "세종 새나루 에어컨청소 기록"},
            {"kind": "이웃 댓글", "at": "2026-12-08T09:20:00", "who": "ef9471",
             "text": "룸이라 조용히 먹기 좋았겠네요. 코스 구성도 알차 보입니다.", "post": "대구 수성못 맛집 후기"},
        ],
        "runs": [],
        "last": {"at": "2026-12-10 06:25", "posted": 0, "errors": 4, "login_required": False,
                 "reasons": {"comment_box_missing": 3, "buddy_confirm_missing": 3},
                 "error_samples": ["이석덕생면파스타…: 댓글 입력칸을 찾지 못했습니다(로그아웃됐거나 화면 구조가 바뀌었습니다).",
                                   "timothy059: [확인] 버튼을 찾지 못했습니다(화면 구조 확인 필요)"],
                 "note": "", "stopped": "연속 실패 3회 — 여기서 멈췄습니다."},
        "login_message": "네이버 로그인이 만료되어 소통을 시작할 수 없습니다. [네이버 로그인] 먼저 진행해 주세요",
    },
    "deal_list": [
        {"id": "뽐뿌게시판:754461", "source": "뽐뿌게시판", "mall": "11번가",
         "name": "빈타이포타 저염 베트남 쌀국수 30개입", "title": "[11번가] 빈타이포타 저염 베트남 쌀국수 30개입 (22,710원/무료)",
         "price": 22710, "list_price": 0, "diff": 0, "pct": 0, "price_text": "22,710원", "currency": "KRW",
         "url": "http://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=754461", "desc": "조리 간단하고 맛있어요", "posted": "12-06 21:30", "manual": False},
        {"id": "뽐뿌게시판:754453", "source": "뽐뿌게시판", "mall": "롯데온",
         "name": "NEPA 남녀 업사이폰 구스다운", "title": "[롯데온] NEPA 남녀 업사이폰 구스다운 (157,610원/무료)",
         "price": 157610, "list_price": 259000, "diff": 101390, "pct": 39, "price_text": "157,610원", "currency": "KRW",
         "url": "http://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=754453", "desc": "스트레치 튜브 원단", "posted": "12-06 21:28", "manual": False},
        {"id": "manual:1", "source": "직접 입력", "mall": "쿠팡",
         "name": "삼성 비스포크 공기청정기 60㎡", "title": "삼성 비스포크 공기청정기 60㎡",
         "price": 399000, "list_price": 649000, "diff": 250000, "pct": 39, "price_text": "399,000원", "currency": "KRW",
         "url": "https://www.coupang.com/vp/products/예시상품", "desc": "", "posted": "12-06 21:10", "manual": True},
    ],
    "hotdeal": {"manual": [], "affiliate_ready": False, "kakao_openchat": ""},
    "affiliate_links": {
        "naver": {"at": "12-08 18:20", "result": {"ok": True, "logged_in": True,
                                             "message": "브랜드 커넥트에 로그인되어 있습니다."}},
        "inpock": {"at": "12-08 18:20", "result": {"ok": True, "count": 3}},
    },
    "inpock_blocks": {
        "ok": True, "handle": "free816623", "page": "https://link.inpock.co.kr/free816623", "count": 3,
        "blocks": [
            {"id": "8724734", "number": "108", "type": "link", "is_open": True,
             "title": "108 쿠팡 휴대용 점프스타터 (GOOLOO 12V·8000mAh)",
             "url": "https://link.coupang.com/a/jjmLzHpW32", "image": "", "style": "thumbnail"},
            {"id": "8724723", "number": "107", "type": "link", "is_open": True,
             "title": "107 쿠팡 김서림방지 코팅제 (더클래스 안티포그 120ml)",
             "url": "https://link.coupang.com/a/jjm0Ihvw2m", "image": "", "style": "thumbnail"},
            {"id": "8724681", "number": "104", "type": "link", "is_open": True,
             "title": "104 쿠팡 루메나 벽걸이 욕실 온풍기 (WARMER FRAME·리모컨)",
             "url": "https://link.coupang.com/a/jjmYRxAA9s", "image": "", "style": "thumbnail"},
        ],
    },
    "link_result": {
        "ok": True, "mode": "meeting",
        "url": "https://www.youtube.com/watch?v=예시영상",
        "memo": "이 편집 방식 우리 마음뭉클에 적용할까?",
        "at": "2026-12-06T21:12:00",
        "extract": {
            "kind": "youtube", "video_id": "예시영상",
            "title": "조용한 새벽, 40대가 다시 일어서는 이야기",
            "author": "레퍼런스 채널", "length": "8:42",
            "description": "새벽 4시, 편의점 불빛 아래서 다시 시작하는 사람들. 8분 42초짜리 짧은 다큐멘터리.",
            "transcript": "새벽 네 시, 편의점 불빛만 남은 골목. 누군가는 퇴근길이고 누군가는 출근길입니다. " * 40,
            "transcript_source": "ko (자동)", "text": "", "note": "",
        },
        "pickle_prompt": "링크 하나 분석해서 우리 채널에 적용할지 봐줘.\n\n[링크] https://www.youtube.com/watch?v=예시영상\n[제목] 조용한 새벽, 40대가 다시 일어서는 이야기\n...",
        "idea": {
            "summary": {
                "one_line": "감정선·자막 톤은 배울 만하지만, 우리 채널엔 8초 오프닝 훅만 가져오자",
                "key_points": [
                    "첫 8초에 소리 없이 화면만으로 상황을 보여 주고, 9초에 첫 대사를 넣는다",
                    "자막은 문장을 자르지 않고 한 줄에 12자 이내로 유지한다",
                    "마지막 15초에 다음 화 예고를 넣어 이어 보게 만든다",
                ],
                "source_note": "자동 자막 전체(8분 42초)와 영상 설명으로 판단",
            },
            "meeting": [
                {"role": "기획자", "stance": "찬성", "point": "오프닝 8초 무음 컷은 우리 3초 훅 규칙보다 느리지만 감정선엔 맞다",
                 "why": "마음뭉클은 사연이 핵심이라 첫 문장을 늦게 꺼내도 이탈이 적다."},
                {"role": "제작자", "stance": "조건부", "point": "8초 무음은 자막·효과음까지 다시 잡아야 해서 편당 25분쯤 더 든다",
                 "why": "이번 주 3편 마감을 맞추려면 1편만 시험 제작하는 게 안전하다."},
                {"role": "수익화", "stance": "반대", "point": "8분대 롱폼은 광고 단가가 낮다. 같은 시간이면 쇼츠 3편이 낫다",
                 "why": "구독자 1천 전이라 롱폼 수익은 아직 거의 없다. 노출용으로만 봐야 한다."},
            ],
            "apply": [
                {"title": "마음뭉클 8초 무음 오프닝 1편 시험", "target": "마음뭉클", "verdict": "적용",
                 "action": "12화 앞부분만 무음 컷으로 다시 자르고, 9초에 첫 대사", "effort": "25분",
                 "why": "감정선이 핵심인 채널이라 이탈률을 3초가 아니라 10초로 봐도 된다."},
                {"title": "자막 12자 규칙 전 채널 적용", "target": "전 채널", "verdict": "적용",
                 "action": "shorts_factory 자막 줄바꿈을 12자 기준으로 고정", "effort": "10분",
                 "why": "이미 지적받은 규칙과 같은 방향이라 한 번에 맞추는 게 낫다."},
                {"title": "8분 롱폼 주 2편 확대", "target": "마음뭉클", "verdict": "보류",
                 "action": "구독자 1천·시청지속 50% 넘으면 재검토", "effort": "-",
                 "why": "지금은 쇼츠가 노출에 유리하고 제작 시간이 모자란다."},
            ],
            "drafts": [
                {"name": "마음뭉클 12화 오프닝 프롬프트", "kind": "프롬프트",
                 "content": "12화 도입부를 다시 써 주세요.\n- 8초: 대사 없이 화면 묘사 3줄(골목, 편의점 불빛, 손)\n- 9초: 첫 대사 1문장(질문형)\n- 자막은 한 줄 12자 이내\n- 마지막 15초에 다음 화 예고 2문장"},
                {"name": "자막 12자 규칙", "kind": "규칙",
                 "content": "모든 쇼츠·롱폼 자막은 한 줄 12자 이내. 넘치면 의미 단위로 줄바꿈하고, 문장부호는 줄 끝에 두지 않는다."},
            ],
            "risks": ["무음 8초는 모바일 자동재생에서 정지 화면처럼 보일 수 있음 — 첫 컷에 움직임 필수",
                      "원본 채널의 편집·음악을 그대로 쓰면 저작권 문제, 참고만 할 것"],
            "next_step": "12화 앞 20초만 다시 잘라 보고, 3초 이탈률과 비교하기",
        },
        "saved": {
            "folder": "20261206-211200_조용한-새벽",
            "path": r"C:\Users\사장님\Desktop\pc-worker\data\applied_ideas\20261206-211200_조용한-새벽",
            "drafts": [
                {"name": "마음뭉클 12화 오프닝 프롬프트", "kind": "프롬프트", "file": "01_마음뭉클-12화-오프닝-프롬프트.md",
                 "content": "12화 도입부를 다시 써 주세요.\n- 8초: 대사 없이 화면 묘사 3줄(골목, 편의점 불빛, 손)\n- 9초: 첫 대사 1문장(질문형)\n- 자막은 한 줄 12자 이내\n- 마지막 15초에 다음 화 예고 2문장"},
                {"name": "자막 12자 규칙", "kind": "규칙", "file": "02_자막-12자-규칙.md",
                 "content": "모든 쇼츠·롱폼 자막은 한 줄 12자 이내. 넘치면 의미 단위로 줄바꿈하고, 문장부호는 줄 끝에 두지 않는다."},
            ],
        },
    },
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
    DEMO["version"] = VERSION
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
