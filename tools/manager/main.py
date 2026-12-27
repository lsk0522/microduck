"""마이크로덕 관리 메뉴. START_HERE.bat이 실행한다.

    python tools/manager/main.py          # 실제 U2D2
    python tools/manager/main.py --sim    # 연습 모드 (가상 모터)
"""
from __future__ import annotations

import sys

import ui


def main() -> int:
    ui.init_console()
    try:
        import debug
        import pc
        import robot
        import servo
        import settings
        from bus import SimPort
    except ImportError as e:
        print(f"필요한 프로그램이 없습니다: {e.name}. 환경을 다시 설치합니다.")
        return 43
    s = servo.Session()
    if "--sim" in sys.argv:
        s.sim = SimPort()
    pc.look_for_news()

    def practice() -> None:
        s.all_off()
        s.drop()
        s.sim = None if s.sim else SimPort()
        ui.ok("연습 모드: 가상 모터 3개로 메뉴를 눌러 볼 수 있습니다." if s.sim else "실제 U2D2로 돌아왔습니다.")

    def header() -> None:
        n = pc.news["count"]
        print(" " + s.status())
        if n:
            print(" " + ui.c(f"새 업데이트가 {n}개 있습니다. 1번을 눌러 받으세요.", "yellow"))

    items = [
        ("", "PC", None),
        ("1", "GitHub 업데이트 받기", pc.update),
        ("2", "PC 환경 점검·설치", pc.environment),
        ("", "모터 (U2D2)", None),
        ("3", "U2D2 연결하고 모터 찾기", lambda: servo.menu_connect(s)),
        ("4", "모터 등록 (새 모터에 번호와 설정값 넣기)", lambda: servo.menu_register(s)),
        ("5", "모터 설정값 보기·바꾸기", lambda: servo.menu_settings(s)),
        ("6", "모터 움직이기 (원점, 시험, 부리)", lambda: servo.menu_move(s)),
        ("7", "디버깅 (자동 진단, 실시간 보기, 보고서)", lambda: debug.menu(s)),
        ("", "마이크로덕 본체", None),
        ("8", f"마이크로덕 설정값 ({len(settings.KEYS)}개)", settings.menu),
        ("9", "로봇 보드 연결 (설정 보내기, 상태, 기록)", robot.menu),
        ("", "자료", None),
        ("10", "3D 모델·부품표·도면·학습", pc.tools),
        ("G", "GitHub 열기", pc.open_github),
        ("A", "조립 가이드 열기", pc.open_guide),
        ("F", "이 폴더 열기", pc.open_folder),
        ("P", "연습 모드 켜기·끄기 (모터 없이 눌러 보기)", practice),
    ]
    submenus = {"5", "6", "7", "8", "9", "10"}        # 자기 화면이 있어서 끝난 뒤 멈추지 않는다
    try:
        while True:
            ui.clear()
            ui.title("마이크로덕 관리")
            header()
            for key, label, fn in items:
                print(f"\n {ui.c(label, 'cyan')}" if fn is None else f"  {ui.pad(key, 3, True)}  {label}")
            print(f"\n  {ui.pad('Q', 3, True)}  끝내기")
            try:
                sel = input("\n번호: ").strip().lower().lstrip("\ufeff")
            except EOFError:
                sel = "q"
            except KeyboardInterrupt:
                print()
                continue
            if sel in ("q", "ㅂ"):
                if s.torque_on and not ui.yes(f"토크가 켜진 모터 {sorted(s.torque_on)}의 힘을 빼고 끝낼까요?"):
                    continue
                return 0
            fn = next((f for k, _, f in items if f and k.lower() == sel), None)
            if fn is None:
                continue
            ui.run(fn, stop=sel not in submenus)
    finally:
        if s.bus:
            s.all_off()
            s.drop()


if __name__ == "__main__":
    sys.exit(main())
