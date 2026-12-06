"""하루 루틴 스케줄러 (APScheduler).

- routine.enabled 가 켜져 있을 때만 돕니다.
- 항목별 '자동' 스위치(auto)가 켜진 것만 실행합니다.
- 반자동 항목은 '준비'까지만 하고 화면을 열어 둡니다.
- 실행 결과·실패 사유는 logs(화면·파일)에 남습니다.
"""
import threading
from datetime import datetime

from modules import config, logs, routine

_JOB_PREFIX = "routine_"


class RoutineScheduler:
    def __init__(self, executor):
        self.executor = executor
        self.sched = None
        self.lock = threading.Lock()
        self._last = {}

    def _ensure(self):
        if self.sched is None:
            from apscheduler.schedulers.background import BackgroundScheduler
            self.sched = BackgroundScheduler(timezone="Asia/Seoul")
            self.sched.start()
        return self.sched

    def _run(self, item_id: str):
        cfg = config.load_config()
        item = next((i for i in routine.ITEMS if i["id"] == item_id), None)
        if not item:
            return
        key = item.get("auto_key")
        if not cfg.get("auto", {}).get(key, False):
            logs.log(f"⏸️ {item['name']}: 자동이 꺼져 있어 건너뜁니다(설정에서 켤 수 있습니다).")
            return
        mode = "auto" if item.get("status") == "auto" else "prepare"
        logs.log(f"⏰ 예약 실행: {item['name']} ({mode})")
        try:
            result = self.executor(item_id, mode)
            self._last[item_id] = {"at": datetime.now().isoformat(timespec="seconds"), "result": result}
            logs.log(f"✅ {item['name']} 예약 실행 끝")
        except Exception as e:
            self._last[item_id] = {"at": datetime.now().isoformat(timespec="seconds"), "error": str(e)}
            logs.log(f"❌ {item['name']} 예약 실행 실패: {e}", level="error")

    def apply(self, cfg: dict | None = None):
        cfg = cfg or config.load_config()
        with self.lock:
            sched = self._ensure()
            for job in sched.get_jobs():
                if job.id.startswith(_JOB_PREFIX):
                    sched.remove_job(job.id)
            if not cfg.get("routine", {}).get("enabled"):
                logs.log("⏸️ 하루 루틴 자동 실행이 꺼져 있습니다.")
                return {"enabled": False, "jobs": 0}
            jobs = 0
            for item in routine.ITEMS:
                hh, mm = item["time"].split(":")
                sched.add_job(
                    self._run, "cron", hour=int(hh), minute=int(mm),
                    id=f"{_JOB_PREFIX}{item['id']}", args=[item["id"]],
                    misfire_grace_time=3600, coalesce=True, replace_existing=True,
                )
                jobs += 1
            logs.log(f"⏰ 하루 루틴 예약 {jobs}개 등록 (05:00 시작 기준)")
            return {"enabled": True, "jobs": jobs}

    def status(self):
        cfg = config.load_config()
        return {
            "enabled": bool(cfg.get("routine", {}).get("enabled")),
            "start_time": cfg.get("routine", {}).get("start_time", "05:00"),
            "last": self._last,
        }
