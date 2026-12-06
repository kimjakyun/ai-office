"""업데이트하기.bat 이 부르는 스크립트 (표준 라이브러리만 사용).

실행: 폴더에서 `python tools\\self_update.py`
- 최신 판을 확인하고, 새 판이 있으면 물어본 뒤 코드만 덮어씁니다.
- 설정(config.json)·data·로그·결과물·브라우저 로그인 프로필은 그대로 둡니다.
"""
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from modules import updater  # noqa: E402
from modules.version import VERSION  # noqa: E402


def main() -> int:
    print("=" * 52)
    print("  반짝반짝홈케어 PC 작업실 - 업데이트")
    print("=" * 52)
    print(f"지금 판: v{VERSION}")
    print("최신 판을 확인하는 중… (5~20초)")

    info = updater.check()
    if not info.get("ok"):
        print()
        print("확인하지 못했습니다.")
        print(" ", info.get("error", ""))
        print("  - 인터넷 연결을 확인해 주세요.")
        print("  - 회사·학교 와이파이면 잠시 다른 와이파이로 바꿔 보세요.")
        return 1

    print(f"최신 판: v{info['latest']}" + (f" ({info.get('released', '')})" if info.get("released") else ""))
    for note in info.get("notes") or []:
        print("  ·", note)

    if not info.get("has_update"):
        print()
        print("이미 최신 판입니다. 그대로 쓰시면 됩니다.")
        return 0

    print()
    ans = input("지금 업데이트할까요? (y/N) ").strip().lower()
    if ans not in ("y", "yes", "ㅛ"):
        print("업데이트를 건너뜁니다.")
        return 0

    print()
    result = updater.apply(progress=lambda msg: print(" ", msg))
    print()
    if result.get("ok") and result.get("updated"):
        print(f"완료: v{result['from']} → v{result['to']} (코드 {result['files']}개 파일)")
        print("설정·data·로그·브라우저 로그인은 그대로 두었습니다.")
        if result.get("failed"):
            print("잠겨서 못 바꾼 파일:", ", ".join(result["failed"][:5]))
            print("  → [시작하기.bat] 창을 닫은 뒤 이 업데이트를 한 번 더 실행해 주세요.")
        print()
        print("[시작하기.bat] 창을 닫고 다시 켜면 새 판이 뜹니다.")
        return 0
    print("업데이트하지 못했습니다:", result.get("error", ""))
    return 1


if __name__ == "__main__":
    sys.exit(main())
