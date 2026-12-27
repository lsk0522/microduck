"""디버깅: 자동 진단, 실시간 보기, 통신 시험, 오류 지우기, 보고서."""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import os
import platform
import re
import statistics
import subprocess
import sys
import time

import ui
from bus import BAUD, IMU_ID, BusError, hw_error_text, latency_key, list_ports
from servo import BY_ID, ROBOT_IDS, Session, blink, check_voltage, connect, deg, differences, label, pick, show_found


def diagnose(s: Session) -> None:
    """원인이 될 수 있는 순서대로 하나씩 확인하고, 할 일을 말해 준다."""
    ui.title("자동 진단")
    todo: list[str] = []
    print(ui.c("1. U2D2", "cyan"))
    try:
        connect(s)
    except BusError as e:
        ui.bad(str(e))
        return
    if not s.sim:
        lat = latency_key(s.port)
        if lat and lat[1] > 1:
            ui.warn(f"USB 지연 {lat[1]} ms")
            todo.append("메뉴 'U2D2 연결'에서 USB 지연을 1 ms로 바꾸기")

    print(ui.c("\n2. 모터 찾기", "cyan"))
    found = s.rescan()
    servos = [f for f in found if f.id != IMU_ID]
    if not servos:
        print("  1 Mbps에서 응답이 없어 다른 속도로 찾는 중...")
        others = s.bus.scan([57600, 115200, 2_000_000])
        s.bus.open(BAUD)
        if others:
            show_found(others)
            ui.warn("아직 설정하지 않은 모터입니다.")
            todo.append("메뉴 '모터 등록'으로 번호 넣기")
        else:
            ui.bad("응답하는 모터가 없습니다.")
            todo += ["파워 허브의 5 V 전원과 스위치 확인", "3핀 케이블을 양쪽 다 다시 꽂기",
                     "모터 1개만 U2D2 쪽에 바로 꽂아서 다시 진단 (되면 케이블이나 다른 모터 문제)"]
        finish(todo)
        return
    show_found(found)
    missing = [i for i in ROBOT_IDS if i not in {f.id for f in servos}]
    if missing:
        ui.info(f"연결 안 된 관절: {', '.join(map(str, missing))} (아직 안 만든 부분이면 정상)")

    print(ui.c("\n3. 전원·온도·오류", "cyan"))
    volts = {}
    for f in servos:
        st = s.bus.state(f.id)
        err = s.bus.read(f.id, "hardware_error_status")
        volts[f.id] = st.voltage
        if err:
            ui.bad(f"{label(f.id)}: {hw_error_text(err)}")
            todo.append(f"{f.id}번: 걸린 곳을 풀고 '오류 지우기(재부팅)' 하기")
        if st.temperature >= 60:
            ui.warn(f"{label(f.id)}: {st.temperature} °C로 뜨겁습니다.")
            todo.append(f"{f.id}번: 토크를 끄고 식히기")
    if not check_voltage(max(volts.values())):
        todo.insert(0, "바로 전원을 빼고 5 V 전원으로 바꾸기")
    if max(volts.values()) - min(volts.values()) > 0.5:
        low = min(volts, key=volts.get)
        ui.warn(f"{label(low)}의 전압이 {volts[low]:.1f} V로 다른 모터보다 낮습니다.")
        todo.append(f"{low}번으로 가는 케이블과 커넥터 확인")

    print(ui.c("\n4. 설정값", "cyan"))
    for f in servos:
        if f.id not in BY_ID:
            ui.warn(f"{f.id}번은 로봇에서 쓰지 않는 번호입니다.")
            todo.append(f"{f.id}번: '모터 등록'으로 관절 번호 넣기")
            continue
        d = differences(s.bus, f)
        if d:
            ui.warn(f"{label(f.id)}: 다른 값 {len(d)}개")
            todo.append(f"{f.id}번: '모터 설정값 > 점검하고 고치기'")
    if not any("설정값" in t for t in todo):
        ui.ok("설정값 확인 끝")

    print(ui.c("\n5. 통신 품질", "cyan"))
    if quality(s, [f.id for f in servos], 200) > 1.0:
        todo.append("케이블을 다시 꽂고 '통신 시험'을 다시 하기")
    finish(todo)


def finish(todo: list[str]) -> None:
    print()
    if not todo:
        ui.ok("문제를 찾지 못했습니다.")
        return
    print(ui.c("할 일", "yellow"))
    for n, t in enumerate(todo, 1):
        print(f"  {n}. {t}")
        ui.log(f"TODO {t}")


def quality(s: Session, ids: list[int], count: int) -> float:
    """원본 런타임처럼 전체를 묶어 읽는다. 놓친 비율(%)을 돌려준다."""
    times, lost = [], 0
    for _ in range(count):
        t = time.perf_counter()
        lost += len(ids) - len(s.bus.sync_positions(ids))
        times.append((time.perf_counter() - t) * 1000)
    rate = 100 * lost / (count * len(ids))
    ms = statistics.median(times)
    text = f"모터 {len(ids)}개를 {count}번 읽기: 놓침 {rate:.2f}%, 한 번에 {ms:.1f} ms (가장 느림 {max(times):.1f} ms)"
    (ui.ok if rate <= 1 else ui.bad)(text)
    if ms > 20:
        ui.warn("원본 제어 주기(20 ms, 1초에 50번)보다 느립니다. USB 지연을 1 ms로 바꿔 보세요.")
    return rate


def comm_test(s: Session) -> None:
    ui.title("통신 시험")
    ids = [f.id for f in s.servos()]
    n = ui.ask_int("몇 번 읽을까요?", 10, 20000, 1000)
    quality(s, ids, n)


def monitor(s: Session) -> None:
    """실시간 표. 토크는 건드리지 않아서, 꺼져 있으면 손으로 돌려 볼 수 있다."""
    found = s.servos()
    save = ui.yes("CSV 파일로도 저장할까요?")
    path = ui.LOGS / f"motor_log_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
    f = path.open("w", newline="", encoding="utf-8-sig") if save else None
    w = csv.writer(f) if f else None
    if w:
        w.writerow(["time_s", "id", "joint", "angle_deg", "position", "speed_rpm", "current_mA", "voltage_V", "temp_C"])
    t0 = shown = time.time()
    try:
        while True:
            rows = []
            now = time.time()
            for m in found:
                try:
                    st = s.bus.state(m.id)
                except BusError:
                    rows.append([m.id, label(m.id).split(" ", 1)[1], "응답 없음", "", "", "", "", ""])
                    continue
                name = BY_ID[m.id].name if m.id in BY_ID else ""
                if w:
                    w.writerow([f"{now - t0:.3f}", m.id, name, f"{deg(st.position):.2f}", st.position,
                                f"{st.velocity * 0.229:.1f}", st.current, st.voltage, st.temperature])
                rows.append([m.id, label(m.id).split(" ", 1)[1], f"{deg(st.position):+.1f}°", st.position,
                             f"{st.velocity * 0.229:+.1f}", f"{st.current:+d}", f"{st.voltage:.1f}", st.temperature])
            if now - shown >= 0.2:
                shown = now
                ui.clear()
                print("실시간 보기 - Ctrl+C를 누르면 끝납니다.\n")
                ui.table(["ID", "관절", "각도", "위치", "rpm", "mA", "V", "°C"], rows, (0, 2, 3, 4, 5, 6, 7))
    except KeyboardInterrupt:
        print()
    finally:
        if f:
            f.close()
            ui.ok(f"저장: {path}")


def clear_errors(s: Session) -> None:
    ui.title("오류 지우기 (모터 재부팅)")
    found = s.servos()
    errs = {f.id: s.bus.read(f.id, "hardware_error_status") for f in found}
    bad = [i for i, e in errs.items() if e]
    for i in bad:
        ui.bad(f"{label(i)}: {hw_error_text(errs[i])}")
    if not bad:
        ui.ok("오류 상태인 모터가 없습니다.")
        if not ui.yes("그래도 모든 모터를 재부팅할까요? 토크가 꺼집니다."):
            return
        bad = list(errs)
    elif not ui.yes("원인을 고쳤으면 재부팅할까요? 토크가 꺼집니다."):
        return
    for i in bad:
        s.bus.reboot(i)
        s.torque_on.discard(i)
        err = s.bus.read(i, "hardware_error_status")
        (ui.bad if err else ui.ok)(f"{label(i)}: " + (f"오류가 남아 있음 ({hw_error_text(err)})" if err else "재부팅 완료"))


def find_motor(s: Session) -> None:
    for f in pick(s, "LED를 깜빡일 모터 ID", many=True):
        print(f"  {label(f.id)} 깜빡이는 중")
        blink(s.bus, f.id, 6)


def report(s: Session) -> None:
    """물어볼 때 붙일 수 있는 한 파일. PC 사용자 이름은 뺀다."""
    try:
        s.need()                      # 포트를 골라야 하면 화면이 보이는 지금 묻는다
    except (BusError, ui.Back) as e:
        print(e)
    out = io.StringIO()
    ui.LOGS.mkdir(exist_ok=True)
    with contextlib.redirect_stdout(out):
        print(f"마이크로덕 진단 보고서 {dt.datetime.now():%Y-%m-%d %H:%M}")
        print(f"Python {sys.version.split()[0]} / {platform.platform()}")
        r = subprocess.run(["git", "log", "-1", "--format=%h %cs %s"], cwd=ui.ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        print("버전:", r.stdout.strip() or "?")
        print("포트:", [(p.device, p.label) for p in list_ports()])
        try:
            diagnose(s)
            for f in s.found:
                if f.id != IMU_ID:
                    print(f"\n[{label(f.id)}]", s.bus.state(f.id))
                    print("  다른 값:", differences(s.bus, f) if f.id in BY_ID else "-")
        except (BusError, ui.Back) as e:
            print("진단 중 오류:", e)
        if ui.log_path().exists():
            print("\n--- 오늘 기록 (마지막 200줄) ---")
            print("\n".join(ui.log_path().read_text(encoding="utf-8", errors="replace").splitlines()[-200:]))
    text = re.sub(r"\x1b\[\d+m", "", out.getvalue())
    home = os.path.expanduser("~")
    text = text.replace(home, "~").replace(home.replace("\\", "\\\\"), "~")
    path = ui.LOGS / f"debug_report_{dt.datetime.now():%Y%m%d_%H%M%S}.txt"
    path.write_text(text, encoding="utf-8-sig")
    ui.ok(f"저장: {path}")
    print("문제가 있으면 이 파일을 Claude 대화에 올려 주세요.")
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(path)])


def raw(s: Session) -> None:
    f = pick(s)[0]
    addr = ui.ask_int("읽을 주소", 0, 251)
    size = ui.ask_int("바이트 수 (1, 2, 4)", 1, 4, 1)
    data = s.bus.read_raw(f.id, addr, size)
    v = int.from_bytes(bytes(data), "little")
    ui.ok(f"주소 {addr}: {v} (0x{v:0{size * 2}x})")


def menu(s: Session) -> None:
    ui.menu("디버깅", [
        ("1", "자동 진단: 어디가 문제인지 찾기", lambda: diagnose(s)),
        ("2", "실시간 보기: 각도·전류·전압·온도 (CSV 저장 가능)", lambda: monitor(s)),
        ("3", "통신 시험: 놓치는 비율과 속도", lambda: comm_test(s)),
        ("4", "오류 지우기 (모터 재부팅)", lambda: clear_errors(s)),
        ("5", "모터 찾기 (LED 깜빡이기)", lambda: find_motor(s)),
        ("6", "주소로 값 읽기", lambda: raw(s)),
        ("7", "보고서 저장: 물어볼 때 올릴 파일", lambda: report(s)),
    ], lambda: print(" " + s.status()))
