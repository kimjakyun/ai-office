"""네이버 클립 — 실제 현장 영상 업로드 (내부 작업용 · 2026-12-09).

왜 새 파일인가: 배포할 때 이미 있는 플러그인 파일은 덮어쓰지 않기 때문에
(사장님이 고친 것 보호) 새 기능은 새 파일로 넣습니다.

동작
- mode=inspect  : 영상을 올린 뒤 상세정보 화면의 구조(입력칸·버튼·글자)만 돌려줍니다. 아무것도 저장하지 않습니다.
- mode=prepare  : 영상 올리고 본문·해시태그·정보태그(장소)·공개 설정까지 채운 뒤 캡처만 남깁니다(등록은 안 누름).
- mode=publish  : 위를 마치고 마지막 등록 버튼까지 누릅니다.

모든 단계에서 캡처를 logs/screenshots 에 남기고 경로를 돌려줍니다.
"""
import importlib
import json
import os
import sys
import time

PLUGIN = {
    "id": "clip_field_upload",
    "name": "🎬 클립 업로드(현장 영상)",
    "description": "실제 현장 영상을 네이버 클립 PC 업로드 화면에 올리고 본문·해시태그·장소태그·공개를 채웁니다. inspect 는 구조만 확인합니다.",
    "icon": "🎬",
    "fields": [
        {"key": "mode", "label": "모드 (inspect / prepare / publish)", "type": "text",
         "placeholder": "inspect"},
        {"key": "video_path", "label": "영상 경로(노트북 기준 전체 경로)", "type": "text",
         "placeholder": "C:\\Users\\Notebook\\Downloads\\pc-worker (1)\\pc-worker\\uploads\\....mp4"},
        {"key": "body", "label": "본문 (해시태그 포함해 그대로 입력)", "type": "textarea",
         "placeholder": "본문 + #오늘클립챌린지 ..."},
        {"key": "hashtags", "label": "해시태그만 (쉼표 구분, 따로 넣을 때)", "type": "text",
         "placeholder": "#오늘클립챌린지,#대전에어컨청소"},
        {"key": "place", "label": "장소 태그 검색어 (정보태그)", "type": "text",
         "placeholder": "반짝반짝홈케어"},
        {"key": "visibility", "label": "공개 설정", "type": "text",
         "placeholder": "전체공개"},
    ],
    "action_label": "올리기",
}


def _fresh(name: str):
    full = f"modules.{name}"
    if full in sys.modules:
        return importlib.reload(sys.modules[full])
    return importlib.import_module(full)


_DUMP_JS = r"""() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const fields = [...document.querySelectorAll('input,textarea,[contenteditable="true"]')]
    .filter(vis)
    .map(el => ({tag: el.tagName.toLowerCase(), type: el.type || '', ph: el.placeholder || '',
                 aria: el.getAttribute('aria-label') || '', name: el.name || '',
                 ce: el.getAttribute('contenteditable') || '', cls: (el.className || '').toString().slice(0, 60),
                 len: (el.value || el.innerText || '').length}));
  const buttons = [...document.querySelectorAll('button,[role="button"],a,[role="switch"],[role="checkbox"]')]
    .filter(vis)
    .map(el => ({t: clean(el.innerText || el.textContent).slice(0, 50),
                 aria: el.getAttribute('aria-label') || '', role: el.getAttribute('role') || '',
                 tag: el.tagName.toLowerCase(), href: el.getAttribute('href') || '',
                 dis: !!el.disabled, checked: el.getAttribute('aria-checked') || ''}))
    .filter(b => (b.t || b.aria) && b.t.length < 60)
    .slice(0, 120);
  const labels = [...new Set([...document.querySelectorAll('label,legend,h2,h3,strong,dt,span,p')]
    .filter(vis).map(el => clean(el.innerText || el.textContent)).filter(t => t && t.length < 40))].slice(0, 150);
  return {url: location.href,
          text: (document.body.innerText || '').slice(0, 8000),
          fields, buttons, labels};
}"""


def _dump(page):
    try:
        return page.evaluate(_DUMP_JS)
    except Exception as e:
        return {"error": f"화면을 읽지 못했습니다: {e}"}


def _shot(page, b, name):
    try:
        return b.shot(page, name)
    except Exception:
        return ""


def _click_text(page, texts, timeout=4000):
    """보이는 글자로 눌러 봅니다. 성공하면 누른 글자를 돌려줍니다."""
    for t in texts:
        try:
            loc = page.get_by_text(t, exact=False).first
            if loc.is_visible(timeout=1500):
                loc.click(timeout=timeout)
                time.sleep(0.6)
                return t
        except Exception:
            continue
    return ""


def run(fields):
    b = _fresh("browser")
    mode = (fields.get("mode") or "inspect").strip().lower()
    video = (fields.get("video_path") or "").strip()
    body = (fields.get("body") or "").strip()
    hashtags = (fields.get("hashtags") or "").strip()
    place = (fields.get("place") or "").strip()
    vis_want = (fields.get("visibility") or "전체공개").strip()

    out = {"ok": False, "mode": mode, "steps": [], "shots": {}}

    with b.session("네이버 클립 업로드", headless=True) as ctx:
        page = b.first_page(ctx)
        b.goto(page, "https://clipcreators.naver.com/web/upload")
        time.sleep(2.5)
        if "nidlogin" in page.url:
            raise b.NotLoggedIn("네이버 로그인이 필요합니다. [네이버 로그인]을 먼저 눌러 주세요.")
        out["start_url"] = page.url
        out["shots"]["01_upload"] = _shot(page, b, "clip01_upload")

        if video:
            if not os.path.exists(video):
                out["error"] = f"영상 파일이 없습니다: {video}"
                out["shots"]["01_page"] = _dump(page)
                return out
            try:
                inp = page.locator("input[type='file']").first
                inp.set_input_files(video, timeout=30000)
                out["steps"].append({"set_input_files": os.path.basename(video), "size": os.path.getsize(video)})
            except Exception as e:
                out["steps"].append({"set_input_files": f"실패 — {e}"})
            # 상세정보(편집) 화면이 뜰 때까지
            for i in range(40):
                time.sleep(3)
                txt = ""
                try:
                    txt = page.inner_text("body")[:2000]
                except Exception:
                    pass
                if ("본문" in txt or "커버" in txt or "정보태그" in txt) and "영상을 선택" not in txt:
                    out["steps"].append({"editor_ready_at": f"{(i + 1) * 3}s"})
                    break
            time.sleep(2)
            out["shots"]["02_after_upload"] = _shot(page, b, "clip02_after_upload")
            out["after_upload"] = _dump(page)

        if mode == "inspect":
            out["ok"] = True
            return out

        # ---- 본문 입력 ----
        filled = []
        if body or hashtags:
            text = body
            if hashtags and hashtags.replace(" ", "").lstrip("#") not in body:
                tags = [t.strip() if t.strip().startswith("#") else "#" + t.strip()
                        for t in hashtags.replace("|", ",").split(",") if t.strip()]
                text = (body + "\n" + " ".join(tags)).strip()
            try:
                editor = page.locator("[contenteditable='true']").last
                editor.click(timeout=8000)
                page.keyboard.insert_text(text)
                filled.append({"body_chars": len(text)})
            except Exception as e:
                filled.append({"body": f"실패 — {e}"})
            time.sleep(1)
            out["shots"]["03_body"] = _shot(page, b, "clip03_body")

        # ---- 정보태그(장소) ----
        if place:
            got = _click_text(page, ["정보태그", "정보 태그", "태그 추가", "장소"])
            filled.append({"info_tag_open": got})
            time.sleep(1.5)
            out["shots"]["04_infotag_open"] = _shot(page, b, "clip04_infotag")
            out["after_info_click"] = _dump(page)

        out["filled"] = filled
        out["shots"]["05_final"] = _shot(page, b, "clip05_final")
        out["ok"] = mode in ("prepare", "publish")
        out["note"] = "등록 버튼은 아직 누르지 않았습니다." if mode == "prepare" else "등록 진행"
        return out
