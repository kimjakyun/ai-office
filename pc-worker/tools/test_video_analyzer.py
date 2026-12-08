"""영상 분석 파이프라인 테스트 (가짜 AI 서버 사용).

실제 유튜브 영상 주소로 정보·자막 추출 → AI 호출 → 저장까지 한 번에 돌립니다.
AI 키를 쓰지 않도록, 이 PC 설정(config.json)을 잠시 가짜 서버 주소로 바꿔 두고 테스트합니다.
"""
import base64
import json
import os
import sys
import threading

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from modules import config, paths, video_analyzer as va

RECEIVED = []

FAKE = {
    "one_line": "업로드 후 조회수가 멈추는 이유를 7가지 행동으로 정리한 정보형 영상",
    "format": "롱폼",
    "target_viewer": "유튜브를 막 시작한 초보 크리에이터",
    "hook": {"first_5s": "조회수가 나오다가 갑자기 멈췄죠?",
             "type": "질문형", "why": "겪은 일을 그대로 짚어 자기 이야기로 느끼게 함", "strength": "강"},
    "structure": [
        {"time": "0:00~0:10", "beat": "훅", "what": "조회수 정체 상황 제시", "role": "이탈 방지"},
        {"time": "0:10~0:40", "beat": "문제 정의", "what": "왜 멈추는지 3가지 이유", "role": "기대 만들기"},
        {"time": "0:40~끝", "beat": "해결책", "what": "금지 행동 7가지", "role": "저장·공유 유도"},
    ],
    "captions": {"style": "짧은 구어체 한 줄 자막, 숫자 강조",
                 "examples": ["첫 번째, 영상 올리고 바로 수정하기"], "pacing": "빠름, 2~3초마다 자막 교체",
                 "note": "자막이 없어 제목·설명으로 추정"},
    "thumbnail": {"seen": True, "text": "조회수 멈추는 이유", "layout": "인물 얼굴 + 큰 숫자",
                  "colors": "노란 글자 + 검은 배경", "why_click": "내 채널에 생긴 일이라 공감"},
    "success_factors": [
        {"factor": "초보 크리에이터의 실제 고민", "evidence": "제목이 조회수 정체를 직접 언급", "copyable": "응용"}],
    "apply": [
        {"channel": "마음뭉클", "what": "첫 1초에 시청자의 상황을 그대로 말하기",
         "how": "대본 첫 문장을 질문형으로 바꾼다", "effort": "10분", "priority": "1순위"},
        {"channel": "반짝반짝홈케어", "what": "블로그 첫 줄에 고객이 겪은 일을 그대로",
         "how": "첫 문장을 '냄새 때문에 난방기 못 켜셨죠?'로", "effort": "5분", "priority": "2순위"}],
    "risks": ["자막 없이 제목만 보고 판단한 부분이 있음"],
    "next_action": "마음뭉클 12화 대본 첫 문장을 질문형으로 바꾸기",
    "data_note": "제목·oembed 정보와 썸네일 이미지로 판단(자막 없음)",
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        body = json.loads(raw.decode("utf-8"))
        msgs = body.get("messages") or []
        content = msgs[-1].get("content")
        has_image = isinstance(content, list) and any(
            part.get("type") == "image_url" for part in content if isinstance(part, dict))
        prompt = content if isinstance(content, str) else next(
            (p.get("text", "") for p in content if p.get("type") == "text"), "")
        RECEIVED.append({"model": body.get("model"), "has_image": has_image,
                         "prompt_len": len(prompt), "prompt_head": prompt[:60],
                         "image_b64_len": len(next((p["image_url"]["url"] for p in content
                                                    if isinstance(p, dict) and p.get("type") == "image_url"),
                                                   "")) if isinstance(content, list) else 0})
        out = {"choices": [{"message": {"content": json.dumps(FAKE, ensure_ascii=False)}}]}
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else "https://youtu.be/HZOs4Khi4A8"
    server = ThreadingHTTPServer(("127.0.0.1", 8899), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    original = None
    if os.path.exists(paths.CONFIG_PATH):
        with open(paths.CONFIG_PATH, "r", encoding="utf-8") as f:
            original = f.read()
    test_cfg = json.loads(original) if original else {}
    test_cfg.setdefault("llm", {})
    test_cfg["llm"].update({"base_url": "http://127.0.0.1:8899/v1", "api_key": "test-key",
                            "model": "fake-model"})
    os.makedirs(os.path.dirname(paths.CONFIG_PATH), exist_ok=True)
    with open(paths.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(test_cfg, f, ensure_ascii=False, indent=2)

    try:
        res = va.analyze(url, memo="테스트 메모", channel="마음뭉클",
                         want_thumbnail=True, use_cookies=False)
        print("\n=== 결과 요약 ===")
        print("mode:", res["mode"], "| error:", res.get("error", "")[:120])
        print("title:", res["video"]["title"])
        print("transcript:", len(res["video"].get("transcript") or ""), "자")
        print("ai 요청:", json.dumps(RECEIVED, ensure_ascii=False)[:400])
        print("apply:", len(res["analysis"].get("apply", [])), "곳")
        print("saved:", res["saved"]["path"])
        for name in sorted(os.listdir(res["saved"]["path"])):
            full = os.path.join(res["saved"]["path"], name)
            print(" -", name, os.path.getsize(full), "bytes")
        md = open(os.path.join(res["saved"]["path"], "분석.md"), encoding="utf-8").read()
        print("\n=== 분석.md 앞부분 ===")
        print("\n".join(md.splitlines()[:14]))
        assert res["mode"] == "ai", "AI 분석이 돌지 않았습니다"
        assert RECEIVED and RECEIVED[0]["has_image"], "썸네일 이미지가 AI로 전달되지 않았습니다"
        assert os.path.exists(os.path.join(res["saved"]["path"], "썸네일.jpg"))
        print("\nTEST_OK")
    finally:
        server.shutdown()
        if original is not None:
            with open(paths.CONFIG_PATH, "w", encoding="utf-8") as f:
                f.write(original)
        else:
            try:
                os.remove(paths.CONFIG_PATH)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    main()
