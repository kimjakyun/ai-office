"""v2.9 서버 API 테스트 — 실제 HTTP(FastAPI TestClient)로 새 기능을 부릅니다.

- GET /api/state → version 2.9.0 · applied_rules 포함
- POST /api/analyze/video (로컬 mp4) → job → result(mode ai, 프레임 3장)
- POST /api/analyze/video/apply → 규칙 저장
- GET /api/analyze/video/rules · GET /api/analyze/video/frame(이미지 200)
- POST /api/shorts/ai-draft → 후킹·대본 (적용 규칙 반영)
- 지원하지 않는 주소 → job error 에 지원 형식 안내

실행: python tools/test_v29_api.py
"""
import json
import os
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from fastapi.testclient import TestClient  # noqa: E402

from modules import ai_writer, applied_rules, video_analyzer  # noqa: E402
import server  # noqa: E402

ok = 0


def check(name, cond, detail=""):
    global ok
    if not cond:
        raise AssertionError(f"{name} 실패 {detail}")
    ok += 1
    print("✔", name)


def fake_video_llm(prompt, image_b64=""):
    images = image_b64 if isinstance(image_b64, list) else ([image_b64] if image_b64 else [])
    return json.dumps({
        "one_line": "API 테스트 영상", "format": "직접 올린 영상",
        "hook": {"first_5s": "에어컨 냄새 참지 마세요", "type": "질문형", "why": "상황을 짚음", "strength": "강"},
        "captions": {"style": "하단 흰 굵은 자막", "examples": ["분해세척 3가지 순서"], "pacing": "2초마다"},
        "edit": {"tempo": "2초 컷", "cuts": "현장 영상", "effects": "외곽선 글씨"},
        "thumbnail": {"seen": True, "text": "냄새 참지 마세요"},
        "apply": [{"channel": "유자몽만물", "what": "손해형 후킹", "how": "첫 줄에", "effort": "10분", "priority": "1순위"}],
        "data_note": "프레임 3장",
    }, ensure_ascii=False), bool(images)


def fake_writer(prompt, system=None, temperature=0.7):
    return json.dumps({"hook": "겨울 난방기\n먼지 냄새 3분 정리",
                       "script": "난방기를 처음 켜면\n퀴퀴한 냄새가 납니다\n필터만 닦으면\n다음 주에 또 돌아오죠",
                       "tags": ["에어컨청소"]}, ensure_ascii=False)


video_analyzer.call_llm = fake_video_llm
ai_writer.call_llm = fake_writer
applied_rules.clear()

client = TestClient(server.app, base_url="http://127.0.0.1")

# 1) 상태
r = client.get("/api/state")
check("state 200", r.status_code == 200, r.status_code)
st = r.json()
check("version 2.9.0", st.get("version") == "2.9.0", st.get("version"))
check("state.applied_rules 있음", isinstance(st.get("applied_rules"), dict)
      and "rules" in st["applied_rules"], list(st.keys())[:20])


def run_job(job_id, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/job/{job_id}").json()
        if j.get("status") in ("done", "error"):
            return j
        time.sleep(0.4)
    raise AssertionError("job timeout")


# 2) 로컬 영상 분석
sample = os.path.join(BASE, "예시_글자배치.mp4")
if not os.path.isfile(sample):
    import subprocess, tempfile
    sample = os.path.join(tempfile.mkdtemp(prefix="v29_api_sample_"), "예시_글자배치.mp4")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                    "-i", "testsrc=size=1080x1920:rate=30:duration=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-y", sample], check=True)
r = client.post("/api/analyze/video", json={"url": sample, "memo": "api", "channel": "유자몽만물",
                                            "thumbnail": True, "cookies": False})
check("analyze 요청", r.status_code == 200 and r.json().get("job_id"), r.text[:200])
j = run_job(r.json()["job_id"])
check("analyze job done", j["status"] == "done", j)
res = j["result"]
check("analyze mode ai", res.get("mode") == "ai", res.get("error"))
check("플랫폼 local", res["video"]["platform"] == "local")
check("프레임 3장", len(res["video"]["frames"]) == 3, len(res["video"]["frames"]))
check("job 제목이 '올린 영상 분석'", j.get("title") == "올린 영상 분석", j.get("title"))
folder = res["saved"]["folder"]
check("LAST.video 플랫폼", (server.LAST.get("video") or {}).get("result", {}).get("platform") == "local")

# 3) 적용
r = client.post("/api/analyze/video/apply", json={"id": folder})
check("apply 200", r.status_code == 200, r.text[:200])
ap = r.json()
check("apply ok", ap.get("ok") and ap.get("applied", 0) >= 3, ap)
r = client.get("/api/analyze/video/rules")
check("rules 조회", r.status_code == 200 and r.json().get("count", 0) >= 3, r.text[:200])

# 4) 프레임 이미지
name = os.path.basename(res["video"]["frames"][0]["path"])
r = client.get("/api/analyze/video/frame", params={"id": folder, "name": name})
check("frame 200 이미지", r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"),
      (r.status_code, r.headers.get("content-type")))
r = client.get("/api/analyze/video/frame", params={"id": folder, "name": "../result.json"})
check("frame 경로 탈출 차단", r.status_code in (400, 404), r.status_code)

# 5) AI 대본
r = client.post("/api/shorts/ai-draft", json={"topic": "겨울 난방기 냄새", "points": "열교환기 먼지",
                                              "channel": "반짝반짝홈케어"})
check("ai-draft 200", r.status_code == 200, r.text[:200])
d = r.json()
check("ai-draft 후킹 2줄", len((d.get("hook") or "").split("\n")) == 2, d)
check("ai-draft 대본 4줄", len((d.get("script") or "").split("\n")) == 4, d)
check("ai-draft 규칙 반영", d.get("rules_used", 0) >= 3, d.get("rules_used"))

# 6) 지원하지 않는 주소
r = client.post("/api/analyze/video", json={"url": "https://blog.naver.com/free4253"})
j = run_job(r.json()["job_id"])
check("지원 안 하는 주소 job error", j["status"] == "error" and "틱톡" in (j.get("error") or ""), j.get("error"))

# 7) 로그인 확인 API (실제 브라우저 열지 않게 가짜로)
server.naver_blog_social.login_check = lambda blog_id="": {"ok": False, "evidence": "테스트", "cookies": False}
r = client.post("/api/blog/social/login-check")
j = run_job(r.json()["job_id"])
check("login-check job", j["status"] == "done" and j["result"]["ok"] is False, j)

applied_rules.clear()
print(f"\nV29_API_TEST_OK ({ok} checks)")
