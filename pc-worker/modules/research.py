"""핫 키워드·레퍼런스 리서치 (공개 검색 결과 읽기만).

쓰는 곳
- 네이버 검색어 자동완성(공개 JSON): 씨앗 키워드별로 사람들이 실제로 같이 찾는 말
- 구글 뉴스 RSS(공개): 오늘의 관련 뉴스 제목
- 유튜브 RSS: 우리 채널·레퍼런스 채널의 최신 영상 제목

⚠️ 검색량(월간 검색수)은 네이버 검색광고 API 키가 있어야 합니다. 없으면 '순서'만 참고용으로 보여 줍니다.
"""
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote

import requests

from . import config, logs

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 12

SEEDS = [
    "대전에어컨청소",
    "시스템에어컨청소",
    "세종에어컨청소",
    "난방기청소",
    "에어컨분해세척",
]


def _autocomplete(word: str) -> list[str]:
    url = (
        "https://ac.search.naver.com/nx/ac?q=" + quote(word) +
        "&st=100&r_format=json&con=1&f=1&ans=2"
    )
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT)
        data = r.json()
        items = data.get("items") or []
        if items and items[0]:
            return [x[0] for x in items[0] if x and x[0]][:10]
    except Exception as e:
        logs.log(f"자동완성 조회 실패({word}): {e}", level="warn")
    return []


def _news(query: str = "", limit: int = 8) -> list[dict]:
    base = "https://news.google.com/rss"
    url = f"{base}/search?q={quote(query)}&hl=ko&gl=KR&ceid=KR:ko" if query else f"{base}?hl=ko&gl=KR&ceid=KR:ko"
    out = []
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT)
        root = ET.fromstring(r.content)
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            date = (item.findtext("pubDate") or "").strip()
            if title:
                out.append({"title": title, "link": link, "date": date[:22]})
            if len(out) >= limit:
                break
    except Exception as e:
        logs.log(f"뉴스 조회 실패: {e}", level="warn")
    return out


def _reference_latest() -> list[dict]:
    try:
        from . import monitor, youtube_api
        cache = monitor._load_cache()
        rows = []
        for ch in youtube_api.load_channels():
            if not ch.get("reference"):
                continue
            handle = ch.get("handle", "")
            cid = ch.get("channel_id") or monitor._resolve_channel_id(handle, cache)
            if not cid:
                continue
            info = monitor._rss_latest(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
            if info.get("ok"):
                rows.append({"name": ch.get("name", handle), "latest": info.get("latest_title", "")[:60],
                             "at": info.get("latest_at", "")[:16]})
        return rows
    except Exception as e:
        logs.log(f"레퍼런스 채널 조회 실패: {e}", level="warn")
        return []


def run() -> dict:
    cfg = config.load_config()
    keyword_map = {}
    for seed in SEEDS:
        suggestions = _autocomplete(seed)
        keyword_map[seed] = suggestions
        logs.log(f"🔎 '{seed}' 자동완성 {len(suggestions)}개")

    news = _news("에어컨 청소 OR 냉난방기", 8)
    if not news:
        news = _news("", 5)
    refs = _reference_latest()

    logs.log(f"📰 뉴스 {len(news)}건 · 레퍼런스 채널 {len(refs)}곳 확인")
    return {
        "keywords": keyword_map,
        "news": news,
        "references": refs,
        "at": datetime.now().isoformat(timespec="seconds"),
        "note": "검색량 수치는 네이버 검색광고 API 키가 있어야 합니다. 지금은 자동완성 순서만 참고하세요.",
    }
