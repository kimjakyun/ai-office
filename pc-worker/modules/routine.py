"""하루 루틴 15개 정의.

상태 배지 뜻
- auto  (자동)   : 사람 손 없이 프로그램이 끝까지 실행
- semi  (반자동) : 프로그램이 준비하고, 마지막 버튼(발행·제출·고정)은 사장님
- blocked(불가)  : 유료 크레딧/공식 API 없음 등으로 자동 불가. 사유를 함께 표시합니다.
- pending(준비 중): 코드가 아직 없는 항목 (회색 표시)

verified=False 는 '코드는 있지만 실제 사이트에서 아직 검증하지 못한' 항목입니다.
(네이버·당근·픽블러·틱톡·티스토리는 로그인 없이 화면 구조를 확인할 수 없습니다.)
"""

ITEMS = [
    {
        "id": "blog",
        "no": 1,
        "time": "05:00",
        "name": "네이버 블로그 글 1편",
        "desc": "AI 초안 → 임시저장까지 자동, 발행은 사장님 확인",
        "status": "semi",
        "reason": "발행은 정책상 사장님 확인 후 (기본 임시저장)",
        "module": "naver_blog",
        "verified": False,
        "auto_key": "blog_draft",
        "api": "/api/blog/draft",
    },
    {
        "id": "place",
        "no": 2,
        "time": "05:20",
        "name": "스마트플레이스 새소식 1건",
        "desc": "제목·본문·사진 1~2장으로 새소식 게시",
        "status": "auto",
        "reason": "첫 네이버 로그인 후 자동",
        "module": "naver_place",
        "verified": False,
        "auto_key": "place_news",
        "api": "/api/place/post",
    },
    {
        "id": "daangn",
        "no": 3,
        "time": "05:30",
        "name": "당근 비즈프로필 소식 1건",
        "desc": "동네 소식 게시 (비즈프로필 ID 3054118)",
        "status": "auto",
        "reason": "당근 로그인 세션이 살아 있을 때 자동 · 만료되면 반자동",
        "module": "daangn",
        "verified": False,
        "auto_key": "daangn_news",
        "api": "/api/daangn/post",
    },
    {
        "id": "tistory",
        "no": 4,
        "time": "05:40",
        "name": "티스토리 '가전백과' 원고",
        "desc": "원고 1편을 에디터에 넣고 발행 화면까지",
        "status": "semi",
        "reason": "발행 버튼은 사장님 확인 후",
        "module": "tistory",
        "verified": False,
        "auto_key": "tistory_publish",
        "api": "/api/tistory/publish",
    },
    {
        "id": "yt_upload",
        "no": 5,
        "time": "06:00",
        "name": "유튜브 10채널 예약 업로드",
        "desc": "제목·설명·태그·재생목록·AI 고지까지 YouTube API로",
        "status": "auto",
        "reason": "구글 OAuth 연결 후 자동 (API 키 입력 필요)",
        "module": "youtube_api",
        "verified": False,
        "auto_key": "youtube_upload",
        "api": "/api/youtube/upload",
    },
    {
        "id": "yt_comment",
        "no": 6,
        "time": "06:10",
        "name": "유튜브 고정댓글",
        "desc": "댓글 등록은 API로 자동, '고정'은 스튜디오에서 한 번",
        "status": "semi",
        "reason": "YouTube API에 '고정' 기능이 없어 마지막 클릭은 사장님",
        "module": "youtube_api",
        "verified": True,
        "auto_key": "youtube_comment",
        "api": "/api/youtube/comment",
    },
    {
        "id": "clip",
        "no": 7,
        "time": "06:20",
        "name": "네이버 클립 업로드",
        "desc": "영상 + 제목·설명·태그 입력 후 업로드",
        "status": "auto",
        "reason": "네이버 로그인 세션이 살아 있을 때 자동",
        "module": "naver_clip",
        "verified": False,
        "auto_key": "clip_upload",
        "api": "/api/clip/upload",
    },
    {
        "id": "publer",
        "no": 8,
        "time": "06:30",
        "name": "인스타 릴스·스레드 게시",
        "desc": "Publer에 예약/게시 준비까지",
        "status": "semi",
        "reason": "Publer 공식 API 미제공 → 브라우저 자동화, 마지막 게시는 사장님 확인",
        "module": "threads_publer",
        "verified": False,
        "auto_key": "publer_post",
        "api": "/api/publer/post",
    },
    {
        "id": "tiktok",
        "no": 9,
        "time": "06:40",
        "name": "틱톡 받은편지함 초안",
        "desc": "영상·문구를 받은편지함 초안으로 전송",
        "status": "auto",
        "reason": "틱톡 로그인 세션이 살아 있을 때 자동",
        "module": "tiktok_draft",
        "verified": False,
        "auto_key": "tiktok_draft",
        "api": "/api/tiktok/draft",
    },
    {
        "id": "adpost",
        "no": 10,
        "time": "07:00",
        "name": "애드포스트 수익·검수 상태",
        "desc": "금액·검수 상태·최근 수익을 읽어서 요약 (쓰기 없음)",
        "status": "auto",
        "reason": "읽기만 하므로 자동",
        "module": "naver_adpost",
        "verified": False,
        "auto_key": "adpost_read",
        "api": "/api/adpost/read",
    },
    {
        "id": "monitor",
        "no": 11,
        "time": "09:10",
        "name": "노출 점검 (플레이스·블로그·유튜브·카카오맵)",
        "desc": "공개 페이지 읽기만 해서 살아 있는지 표로",
        "status": "auto",
        "reason": "공개 페이지 읽기만 하므로 자동",
        "module": "monitor",
        "verified": True,
        "auto_key": "monitor",
        "api": "/api/monitor/run",
    },
    {
        "id": "research",
        "no": 12,
        "time": "04:30",
        "name": "핫 키워드·레퍼런스 리서치",
        "desc": "공개 검색 결과에서 오늘의 키워드·유사 채널 요약",
        "status": "auto",
        "reason": "공개 검색 결과 읽기만 하므로 자동",
        "module": "research",
        "verified": True,
        "auto_key": "research",
        "api": "/api/research/run",
    },
    {
        "id": "benefit",
        "no": 13,
        "time": "10:45",
        "name": "무료 체험단 신청",
        "desc": "신청 폼을 자동으로 채우고, 제출은 사장님 확인",
        "status": "semi",
        "reason": "제출은 사장님 확인 후 (개인정보·약관 동의)",
        "module": "benefit_apply",
        "verified": False,
        "auto_key": "benefit_apply",
        "api": "/api/benefit/apply",
    },
    {
        "id": "thumbnail",
        "no": 14,
        "time": "07:20",
        "name": "썸네일 생성 (1080×1080)",
        "desc": "사진 위에 굵은 고딕 큰 글씨, 로컬에서 생성",
        "status": "auto",
        "reason": "Pillow 로컬 처리라 자동",
        "module": "thumbnail",
        "verified": True,
        "auto_key": "thumbnail",
        "api": "/api/thumbnail",
    },
    {
        "id": "shorts",
        "no": 15,
        "time": "07:30",
        "name": "영상 조립 (컷편집·자막·TTS)",
        "desc": "대본 → 음성(Edge TTS) → 9:16 MP4",
        "status": "semi",
        "reason": "조립은 로컬 자동 · 생성형 영상·이미지·음악은 유료 크레딧 필요(불가)",
        "module": "shorts_factory",
        "verified": True,
        "auto_key": "shorts_build",
        "api": "/api/shorts",
    },
]

# 영상 조립 안에서 '자동 불가'인 부분 — 화면에 사유와 함께 따로 표시합니다.
BLOCKED_CAPABILITIES = [
    {"name": "생성형 영상 (클링 AI)", "reason": "유료 크레딧 필요 · API 키 입력 시 자동 전환"},
    {"name": "생성형 이미지", "reason": "유료 크레딧 필요 · API 키 입력 시 자동 전환"},
    {"name": "AI 음악 (Suno)", "reason": "유료 크레딧 필요 · 월 크레딧 소진됨"},
]

LABELS = {"auto": "자동", "semi": "반자동", "blocked": "불가", "pending": "준비 중"}


def summary(items=None) -> dict:
    items = items if items is not None else ITEMS
    counts = {"auto": 0, "semi": 0, "blocked": 0, "pending": 0}
    for it in items:
        counts[it.get("status", "pending")] = counts.get(it.get("status", "pending"), 0) + 1
    counts["total"] = len(items)
    counts["unverified"] = sum(1 for it in items if not it.get("verified", False))
    return counts
