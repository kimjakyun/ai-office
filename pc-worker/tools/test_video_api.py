"""pc-worker 서버 API 테스트 (영상 분석 엔드포인트).

uvicorn 을 띄우지 않고 FastAPI TestClient 로 확인합니다.
AI 키를 쓰지 않도록, 이 PC 설정을 잠시 가짜 AI 서버 주소로 바꿔 두고 테스트합니다.
"""
import json
import os
import sys
import threading
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

FAKE = {
    "one_line": "테스트 한 줄",
    "format": "롱폼",
    "target_viewer": "테스트 시청자",
    "hook": {"first_5s": "테스트 훅", "type": "질문형", "why": "테스트", "strength": "보통"},
    "structure": [{"time": "0:00~0:05", "beat": "훅", "what": "테스트", "role": "이탈 방지"}],
    "captions": {"style": "테스트", "examples": ["테스트 자막"], "pacing": "보통", "note": ""},
    "thumbnail": {"seen": True, "text": "테스트", "layout": "테스트", "colors": "테스트", "why_click": "테스트"},
    "success_factors": [{"factor": "테스트", "evidence": "테스트", "copyable": "응용"}],
    "apply": [{"channel": "마음뭉클", "what": "테스트", "how": "테스트", "effort": "5분", "priority": "1순위"}],
    "risks": ["테스트"],
    "next_action": "테스트",
    "data_note": "테스트",
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        data = json.dumps({"choices": [{"message": {"content": json.dumps(FAKE, ensure_ascii=False)}}]},
                          ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    from modules import paths

    original = None
    if os.path.exists(paths.CONFIG_PATH):
        original = open(paths.CONFIG_PATH, encoding="utf-8").read()
    cfg = json.loads(original) if original else {}
    cfg.setdefault("llm", {})
    cfg["llm"].update({"base_url": "http://127.0.0.1:8898/v1", "api_key": "test-key", "model": "fake"})
    os.makedirs(os.path.dirname(paths.CONFIG_PATH), exist_ok=True)
    open(paths.CONFIG_PATH, "w", encoding="utf-8").write(json.dumps(cfg, ensure_ascii=False, indent=2))

    server = ThreadingHTTPServer(("127.0.0.1", 8898), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        import server as app_module
        from modules import config
        # TestClient 의 호스트 이름(testserver)은 원격으로 판단되므로 열쇠를 붙여 줍니다.
        client = TestClient(app_module.app,
                            headers={"X-Worker-Token": config.ensure_remote_token()})

        r = client.get("/api/state")
        print("state:", r.status_code, "video_recent" in r.json(), "version", r.json().get("version"))
        assert r.status_code == 200 and "video_recent" in r.json()

        r = client.post("/api/analyze/video", json={"url": "https://youtu.be/HZOs4Khi4A8",
                                                    "memo": "api 테스트", "channel": "마음뭉클",
                                                    "thumbnail": True, "cookies": False})
        print("analyze:", r.status_code, r.json())
        assert r.status_code == 200 and r.json().get("job_id")
        job_id = r.json()["job_id"]

        job = None
        for _ in range(90):
            time.sleep(1)
            job = client.get(f"/api/job/{job_id}").json()
            if job.get("status") in ("done", "error"):
                break
        print("job:", job.get("status"), "mode", (job.get("result") or {}).get("mode"),
              "error", (job.get("result") or {}).get("error", "")[:120])
        assert job.get("status") == "done", job
        res = job["result"]
        assert res["mode"] == "ai"

        r = client.get("/api/analyze/video/recent")
        items = r.json()["items"]
        print("recent:", r.status_code, len(items), items[0]["title"] if items else "")
        assert items

        r = client.get("/api/analyze/video/item", params={"id": items[0]["id"]})
        print("item:", r.status_code, (r.json().get("analysis") or {}).get("one_line"))
        assert r.status_code == 200

        r = client.post("/api/analyze/video", json={"url": "https://blog.naver.com/example"})
        print("bad url job:", r.status_code)
        bad_id = r.json()["job_id"]
        for _ in range(30):
            time.sleep(1)
            bad = client.get(f"/api/job/{bad_id}").json()
            if bad.get("status") in ("done", "error"):
                break
        print("bad url result:", bad.get("status"), bad.get("error", "")[:100])
        assert bad.get("status") == "error" and "유튜브" in (bad.get("error") or "")

        print("API_TEST_OK")
    finally:
        server.shutdown()
        if original is not None:
            open(paths.CONFIG_PATH, "w", encoding="utf-8").write(original)
        else:
            try:
                os.remove(paths.CONFIG_PATH)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    main()
