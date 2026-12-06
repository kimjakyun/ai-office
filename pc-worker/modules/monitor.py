"""노출 점검 (공개 페이지만 읽기 · 쓰기 없음).

점검 대상 16곳
- 네이버 플레이스, 네이버 블로그, 티스토리 가전백과, 유튜브 10채널, 홈페이지, 카카오맵, 애드포스트
결과는 표로 돌려주고, '정상 / 주의 / 확인 불가'로만 표시합니다.
"""
import html
import json
import os
import re
import time
from datetime import datetime

import requests

from . import config, logs, paths

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 15
CACHE_PATH = os.path.join(paths.BASE_DIR, "channel_ids.json")


def _get(url: str):
    r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}, timeout=TIMEOUT)
    # 네이버·구글 응답은 UTF-8인데 requests가 가끔 라틴어로 잘못 해석합니다.
    if not r.encoding or r.encoding.lower() in ("iso-8859-1", "ascii"):
        r.encoding = "utf-8"
    return r


def _load_cache() -> dict:
    try:
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_cache(data: dict):
    try:
        with open(CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _resolve_channel_id(handle: str, cache: dict) -> str:
    handle = (handle or "").strip()
    if not handle:
        return ""
    if handle in cache:
        return cache[handle]
    try:
        r = _get(f"https://www.youtube.com/@{handle.lstrip('@')}")
        if r.status_code == 200:
            ids = re.findall(r"UC[A-Za-z0-9_-]{22}", r.text)
            if ids:
                cid = max(set(ids), key=ids.count)
                cache[handle] = cid
                _save_cache(cache)
                return cid
    except Exception:
        pass
    return ""


def _rss_latest(url: str) -> dict:
    r = _get(url)
    if r.status_code != 200:
        return {"ok": False, "status": r.status_code}
    text = r.text
    title = ""
    m = re.search(r"<item>.*?<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", text, re.S)
    if m:
        title = html.unescape(html.unescape(m.group(1).strip()))
    else:
        m = re.search(r"<entry>.*?<title>(.*?)</title>", text, re.S)
        if m:
            title = html.unescape(html.unescape(m.group(1).strip()))
    date = ""
    d = re.search(r"<pubDate>(.*?)</pubDate>", text) or re.search(r"<published>(.*?)</published>", text)
    if d:
        date = d.group(1).strip()
    count = len(re.findall(r"<item>", text)) or len(re.findall(r"<entry>", text))
    return {"ok": True, "latest_title": title, "latest_at": date, "recent_count": count}


def _row(name, url, status, detail):
    return {
        "name": name,
        "url": url,
        "status": status,
        "detail": detail,
        "checked_at": datetime.now().strftime("%m-%d %H:%M"),
    }


def run_all(check_browser: bool = True) -> dict:
    cfg = config.load_config()
    naver = cfg.get("naver", {})
    rows = []
    cache = _load_cache()

    # 1) 네이버 플레이스
    place_id = naver.get("place_id", "2047663721")
    place_url = f"https://m.place.naver.com/place/{place_id}/home"
    try:
        r = _get(place_url)
        ok = r.status_code == 200 and cfg.get("brand", {}).get("name", "반짝반짝홈케어") in r.text
        rows.append(_row("네이버 플레이스", place_url, "정상" if ok else "주의",
                         "업체명 확인됨" if ok else f"응답 {r.status_code} · 업체명 미확인"))
    except Exception as e:
        rows.append(_row("네이버 플레이스", place_url, "확인 불가", str(e)[:80]))

    # 2) 네이버 블로그 RSS
    blog_id = naver.get("blog_id", "free4253")
    blog_url = f"https://rss.blog.naver.com/{blog_id}"
    try:
        info = _rss_latest(blog_url)
        if info.get("ok"):
            rows.append(_row("네이버 블로그", f"https://blog.naver.com/{blog_id}", "정상",
                             f"최신: {info.get('latest_title', '')[:34]} ({info.get('latest_at', '')[:16]})"))
        else:
            rows.append(_row("네이버 블로그", f"https://blog.naver.com/{blog_id}", "주의", f"RSS 응답 {info.get('status')}"))
    except Exception as e:
        rows.append(_row("네이버 블로그", f"https://blog.naver.com/{blog_id}", "확인 불가", str(e)[:80]))

    # 3) 티스토리 RSS
    tb = cfg.get("tistory", {}).get("blog", "gajeonbaekgwa")
    t_url = f"https://{tb}.tistory.com"
    try:
        info = _rss_latest(t_url + "/rss")
        if info.get("ok"):
            rows.append(_row("티스토리 가전백과", t_url, "정상",
                             f"최신: {info.get('latest_title', '')[:34]}"))
        else:
            rows.append(_row("티스토리 가전백과", t_url, "주의", f"RSS 응답 {info.get('status')}"))
    except Exception as e:
        rows.append(_row("티스토리 가전백과", t_url, "확인 불가", str(e)[:80]))

    # 4) 유튜브 채널 10곳 (RSS)
    try:
        from . import youtube_api
        channels = youtube_api.load_channels()
    except Exception:
        channels = []
    for ch in channels:
        name = ch.get("name", "유튜브")
        handle = ch.get("handle", "")
        cid = ch.get("channel_id", "") or _resolve_channel_id(handle, cache)
        if not cid:
            rows.append(_row(f"유튜브 {name}", f"https://www.youtube.com/@{handle.lstrip('@')}" if handle else "",
                             "확인 불가", "채널 ID를 찾지 못함 (핸들 확인 필요)"))
            continue
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
        try:
            info = _rss_latest(url)
            if info.get("ok"):
                rows.append(_row(f"유튜브 {name}", f"https://www.youtube.com/channel/{cid}", "정상",
                                 f"최신: {info.get('latest_title', '')[:30]}"))
            else:
                rows.append(_row(f"유튜브 {name}", f"https://www.youtube.com/channel/{cid}", "주의",
                                 f"RSS 응답 {info.get('status')}"))
        except Exception as e:
            rows.append(_row(f"유튜브 {name}", url, "확인 불가", str(e)[:80]))

    # 5) 홈페이지
    home = "https://대전에어컨청소.kr/"
    try:
        r = _get(home)
        rows.append(_row("홈페이지", home, "정상" if r.status_code == 200 else "주의", f"응답 {r.status_code}"))
    except Exception as e:
        rows.append(_row("홈페이지", home, "확인 불가", str(e)[:80]))

    # 6) 카카오맵 (자동 접속 차단 → 브라우저 필요)
    kakao_url = "https://place.map.kakao.com/1162099620"
    checked = False
    if check_browser:
        try:
            from . import browser
            with browser.session("카카오맵 점검", headless=True, timeout=20) as ctx:
                page = browser.first_page(ctx)
                browser.goto(page, kakao_url)
                page.wait_for_timeout(2500)
                body = page.inner_text("body")[:4000]
                ok = cfg.get("brand", {}).get("name", "반짝반짝홈케어") in body
                rows.append(_row("카카오맵", kakao_url, "정상" if ok else "주의",
                                 "업체명 확인됨" if ok else "업체명 미확인 (화면 캡처 저장)"))
                if not ok:
                    browser.shot(page, "카카오맵_점검")
                checked = True
        except Exception as e:
            rows.append(_row("카카오맵", kakao_url, "확인 불가", f"브라우저 점검 실패: {str(e)[:60]}"))
            checked = True
    if not checked:
        rows.append(_row("카카오맵", kakao_url, "확인 불가", "브라우저 점검을 건너뜀"))

    # 7) 애드포스트 (로그인 필요)
    ad = naver.get("adpost_url", "https://adpost.naver.com/")
    rows.append(_row("네이버 애드포스트", ad, "확인 불가", "로그인 세션 필요 — [애드포스트] 탭에서 확인"))

    summary = {
        "ok": sum(1 for r in rows if r["status"] == "정상"),
        "warn": sum(1 for r in rows if r["status"] == "주의"),
        "unknown": sum(1 for r in rows if r["status"] == "확인 불가"),
        "total": len(rows),
    }
    logs.log(f"🔎 노출 점검 {summary['total']}곳: 정상 {summary['ok']} · 주의 {summary['warn']} · 확인 불가 {summary['unknown']}")
    return {"rows": rows, "summary": summary, "at": datetime.now().isoformat(timespec="seconds")}
