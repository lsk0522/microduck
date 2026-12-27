"""U2D2 연결, 모터 등록, 모터 설정값, 움직이기."""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
import webbrowser
from dataclasses import dataclass

import ui
from bus import (BAUD, BAUDS, EEPROM, FACTORY_BAUD, FACTORY_ID, IMU_ID, MODELS, RAM, RATED_MAX_V, RATED_MIN_V,
                 READ_ONLY, REG, VELOCITY_FACTORY, Bus, BusError, Found, SimPort, hw_error_text, latency_key,
                 list_ports)

SETTINGS = ui.ROOT / "settings" / "servo_settings.json"      # 사용자가 바꾼 값만 (GitHub에 안 올라감)
M077, M288 = 1190, 1200


@dataclass(frozen=True)
class Joint:
    id: int
    name: str
    ko: str
    lo: float                 # 가동 범위 (도)
    hi: float
    home: float               # 기본 자세 (rad, Pollen DEFAULT_POSITION)
    homing: int = 0
    model: int = M288
    spare: bool = False


def _joints() -> list[Joint]:
    ko = {10: "오른 고관절 요", 11: "오른 고관절 롤", 12: "오른 고관절 피치", 13: "오른 무릎", 14: "오른 발목",
          20: "왼 고관절 요", 21: "왼 고관절 롤", 22: "왼 고관절 피치", 23: "왼 무릎", 24: "왼 발목",
          30: "목 피치", 31: "머리 피치", 32: "머리 요", 33: "머리 롤"}
    data = json.loads((ui.ROOT / "hardware/assembly/data/servo_zero.json").read_text(encoding="utf-8"))
    out = [Joint(d["id"], d["joint"], ko[d["id"]], *d["range_deg"], d["default_rad"], d["homing_offset"]) for d in data]
    out.append(Joint(34, "mouth", "부리", -5.0, 30.0, 0.0, 0, M077))
    out += [Joint(n, f"spare_{n}", f"예비 {n - 40}", -90.0, 90.0, 0.0, 0, 0, True) for n in (41, 42, 43)]
    return sorted(out, key=lambda j: j.id)


JOINTS = _joints()
BY_ID = {j.id: j for j in JOINTS}
ROBOT_IDS = [j.id for j in JOINTS if not j.spare]
# 새 모터를 등록할 때 추천하는 순서. 머리를 먼저 완성하는 계획(plan-head.md)과 같다.
ORDER = {M077: [34, 41, 42, 43], M288: [33, 32, 31, 30, 20, 21, 22, 23, 24, 10, 11, 12, 13, 14]}

# 원본 런타임(duck-control model.rs)이 확인하는 값. 나머지는 공장값.
STANDARD = {"return_delay_time": 0, "pwm_slope": 255, "shutdown": 52, "current_limit": 1000}
TUNABLE = [r for r in EEPROM if r.name not in ("id", "baud_rate", "shadow_id")]


def deg(pos: int) -> float:
    return pos * 360 / 4096 - 180


def pos(d: float) -> int:
    return round((d + 180) * 4096 / 360)


# ── 사용자 설정값 ─────────────────────────────────────────────────────────────

def load_settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        raise RuntimeError(f"{SETTINGS} 파일이 깨졌습니다. 파일을 지우면 표준값으로 돌아갑니다. ({e})") from e


def save_settings(s: dict) -> None:
    SETTINGS.parent.mkdir(exist_ok=True)
    s = {k: v for k, v in s.items() if v}
    SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def standard(ident: int, model: int) -> dict[str, int]:
    j = BY_ID.get(ident)
    base = {r.name: r.factory for r in TUNABLE}
    base["velocity_limit"] = VELOCITY_FACTORY.get(model, 445)
    return base | STANDARD | {"homing_offset": j.homing if j else 0}


def target(ident: int, model: int) -> dict[str, int]:
    """이 모터에 들어 있어야 할 값 = 표준값 + 전체 변경 + 이 관절 변경."""
    s = load_settings()
    return standard(ident, model) | s.get("all", {}) | s.get(str(ident), {})


def differences(bus: Bus, f: Found) -> list[tuple[str, int, int]]:
    got = {n: bus.read(f.id, n) for n in target(f.id, f.model)}
    return [(n, got[n], want) for n, want in target(f.id, f.model).items() if got[n] != want]


# ── 연결 상태 ─────────────────────────────────────────────────────────────────

class Session:
    def __init__(self):
        self.bus: Bus | None = None
        self.port = ""
        self.sim: SimPort | None = None
        self.found: list[Found] = []
        self.torque_on: set[int] = set()

    def status(self) -> str:
        head = ui.c("[연습 모드 - 가상 모터] ", "yellow") if self.sim else ""
        if not self.bus:
            return head + ui.c("U2D2 연결 안 됨", "gray")
        n = len([f for f in self.found if f.id in ROBOT_IDS])
        extra = len(self.found) - n
        return head + ui.c(f"{self.port} 연결됨", "green") + f" · 로봇 모터 {n}/15" + (f" · 그 밖 {extra}" if extra else "")

    def need(self) -> Bus:
        """연결돼 있지 않으면 자동으로 연결한다."""
        if self.bus is None:
            connect(self)
        return self.bus.open(BAUD)

    def drop(self) -> None:
        if self.bus:
            self.bus.close()
        self.bus, self.found = None, []
        self.torque_on.clear()

    def rescan(self) -> list[Found]:
        self.found = self.need().scan()
        return self.found

    def servos(self) -> list[Found]:
        f = [f for f in self.rescan() if f.id != IMU_ID]
        if not f:
            raise BusError("응답하는 모터가 없습니다. 전원과 케이블을 확인하고, 새 모터라면 먼저 '모터 등록'을 해 주세요.")
        return f

    def all_off(self) -> None:
        for i in sorted(self.torque_on):
            try:
                self.bus.open(BAUD).torque(i, False)
            except (BusError, AttributeError) as e:
                ui.warn(f"모터 {i} 토크를 끄지 못했습니다. 전원을 꺼 주세요. ({e})")
        self.torque_on.clear()


def label(i: int) -> str:
    j = BY_ID.get(i)
    return f"{i} {j.ko}" if j else ("200 IMU 보드" if i == IMU_ID else f"{i} (등록 안 된 번호)")


def show_found(found: list[Found]) -> None:
    ui.table(["ID", "관절", "모델", "펌웨어", "속도"],
             [[f.id, BY_ID[f.id].ko if f.id in BY_ID else ("새 모터" if f.id == FACTORY_ID else "-"),
               f.model_name, f"v{f.firmware}", f"{f.baud}"] for f in found], (0, 4))


def check_voltage(v: float) -> bool:
    """전압을 말로 설명한다. 계속해도 되면 True."""
    if v > 7.0:
        ui.bad(f"전압 {v:.1f} V: 너무 높습니다. 모터가 고장 날 수 있으니 바로 전원을 빼 주세요. 권장은 5 V입니다.")
        return False
    if v > RATED_MAX_V + 0.1:
        ui.warn(f"전압 {v:.1f} V: XL330 정격(3.7~6.0 V)보다 높습니다. 책상 시험은 5 V 전원을 쓰세요.")
    elif v < RATED_MIN_V:
        ui.warn(f"전압 {v:.1f} V: 너무 낮습니다. 5 V 전원과 케이블을 확인하세요.")
    else:
        ui.ok(f"전압 {v:.1f} V")
    return True


# ── 3. U2D2 연결 ─────────────────────────────────────────────────────────────

WIRING = """  1. 전원을 끈 채로 연결합니다.
     PC ── USB ── U2D2 ── 3핀 케이블 ── U2D2 파워 허브 ── 3핀 케이블 ── 모터
  2. 파워 허브에 5 V 전원을 넣고 스위치를 켭니다.
     U2D2는 모터에 전기를 주지 않습니다. USB만 꽂으면 모터는 켜지지 않습니다."""


def connect(s: Session, choose: bool = False) -> None:
    """choose가 아니면 앞서 고른 포트를 다시 쓴다."""
    s.drop()
    if s.sim:
        s.port, s.bus = "가상 포트", Bus("가상 포트", s.sim)
    else:
        if choose or s.port not in {p.device for p in list_ports()}:
            s.port = pick_port()
        s.bus = Bus(s.port)
    try:
        s.bus.open(BAUD)
    except BusError:
        s.drop()
        raise
    ui.ok(f"{s.port} 열기 성공")
    s.found = s.bus.scan()


def pick_port() -> str:
    ports = list_ports()
    likely = [p for p in ports if p.is_u2d2]
    if len(likely) == 1:
        ui.ok(f"U2D2를 찾았습니다: {likely[0].device}")
        return likely[0].device
    if not ports:
        raise BusError(no_port_help())
    if not likely:
        ui.warn("U2D2로 보이는 포트가 없습니다. 다른 USB 장치만 있습니다.")
    for n, p in enumerate(ports, 1):
        print(f"  {n}  {p.device}  {p.label}")
    return ports[ui.ask_int("쓸 포트 번호 (엔터 = 취소)", 1, len(ports)) - 1].device


def no_port_help() -> str:
    if os.name == "nt":
        cmd = "(Get-PnpDevice -PresentOnly | Where-Object InstanceId -like 'USB\\VID_0403*' | Measure-Object).Count"
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=20)
            if r.stdout.strip() not in ("", "0"):
                return ("U2D2는 꽂혀 있는데 COM 포트가 없습니다. FTDI 드라이버(VCP)를 설치하고 다시 꽂아 주세요: "
                        "https://ftdichip.com/drivers/vcp-drivers/")
        except (OSError, subprocess.SubprocessError):
            pass
    return "U2D2를 찾지 못했습니다. USB를 다시 꽂거나 다른 USB 구멍·케이블로 바꿔 보세요. (충전 전용 케이블은 안 됩니다)"


def menu_connect(s: Session) -> None:
    ui.title("U2D2 연결")
    if not s.sim:
        print(WIRING)
        print(ui.c("  ! 5 V 전원만 쓰세요. XL330은 최대 6 V라서 12 V 어댑터를 꽂으면 고장 납니다.\n", "yellow"))
    connect(s, choose=True)
    if not s.sim:
        check_latency(s.port)
    print("\n모터를 찾는 중입니다 (약 10초)...")
    s.found = s.bus.scan(BAUDS.values(), lambda b: print(f"  {b} bps", end="\r"))
    s.bus.open(BAUD)
    print(" " * 30)
    if not s.found:
        ui.bad("U2D2는 연결됐지만 응답하는 모터가 없습니다.")
        for t in ("파워 허브에 5 V 전원이 들어갔고 스위치가 켜졌는지", "전원을 켤 때 모터 LED가 한 번 깜빡이는지",
                  "U2D2의 3핀(TTL) 자리에 꽂았는지 (4핀 아님)", "3핀 케이블이 양쪽 다 끝까지 들어갔는지"):
            info_line(t)
        return
    show_found(s.found)
    new = [f for f in s.found if f.id == FACTORY_ID or f.baud != BAUD]
    s.found = [f for f in s.found if f.baud == BAUD]
    first = next((f for f in s.found if f.id != IMU_ID), None)
    if first:
        print()
        check_voltage(s.bus.state(first.id).voltage)
    if new:
        print()
        ui.warn(f"아직 설정하지 않은 모터가 {len(new)}개 있습니다. 메뉴 '모터 등록'에서 번호를 넣어 주세요.")


def info_line(t: str) -> None:
    ui.info(f"- {t}")


def check_latency(port: str) -> None:
    found = latency_key(port)
    if not found:
        return
    path, ms = found
    if ms <= 1:
        ui.ok("USB 지연 1 ms (가장 빠름)")
        return
    ui.warn(f"USB 지연이 {ms} ms입니다. 1 ms로 바꾸면 통신이 훨씬 빨라집니다.")
    if ui.yes("지금 1 ms로 바꿀까요? 관리자 권한 창이 한 번 뜹니다."):
        inner = f"Set-ItemProperty -Path 'HKLM:\\{path}' -Name LatencyTimer -Value 1 -Type DWord"
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
                        f"'-NoProfile','-Command',\"{inner}\""])
        again = latency_key(port)
        if again and again[1] == 1:
            ui.ok("바꿨습니다. U2D2의 USB를 뺐다가 다시 꽂으면 적용됩니다.")
        else:
            ui.warn("바뀌지 않았습니다. 장치 관리자 > 포트 > 고급에서 대기 시간을 1로 바꿀 수도 있습니다.")


# ── 4. 모터 등록 ──────────────────────────────────────────────────────────────

def menu_register(s: Session) -> None:
    ui.title("모터 등록: 새 모터에 번호와 설정값 넣기")
    print("새 모터는 모두 1번이라서, 여러 개를 함께 꽂으면 같은 번호가 들어갑니다.")
    print("등록할 모터 " + ui.c("1개만", "yellow") + " 꽂고 시작하세요. 이미 등록한 모터는 함께 꽂아도 됩니다.")
    while True:
        s.need()
        if not ui.yes("\n새 모터를 1개만 꽂고 전원을 켰나요?"):
            return
        register_one(s)
        if not ui.yes("\n다음 모터도 등록할까요?"):
            return


def register_one(s: Session) -> None:
    bus = s.bus
    print("찾는 중...")
    everything = bus.scan(BAUDS.values())
    here = {f.id for f in everything if f.baud == BAUD}
    new = [f for f in everything if f.id == FACTORY_ID or f.baud != BAUD]
    if not new:
        others = [f for f in everything if f.id != IMU_ID]
        if not others:
            ui.bad("응답하는 모터가 없습니다. 전원과 케이블을 확인해 주세요.")
            return
        ui.warn("새 모터는 없고, 이미 번호가 있는 모터만 있습니다.")
        show_found(others)
        ident = ui.ask_int("번호를 바꿀 모터의 ID (엔터 = 취소)")
        new = [f for f in others if f.id == ident]
        if not new:
            ui.bad(f"{ident}번 모터가 없습니다.")
            return
    if len(new) > 1:
        ui.bad(f"설정하지 않은 모터가 {len(new)}개 있습니다. 1개만 남기고 빼 주세요.")
        show_found(new)
        return
    f = new[0]
    bus.open(f.baud)
    st = bus.state(f.id)
    ui.ok(f"{f.model_name}, 펌웨어 v{f.firmware}, {st.temperature} °C")
    if not check_voltage(st.voltage):
        return
    if f.model not in MODELS:
        ui.bad("XL330이 아닌 모터입니다. 이 메뉴는 XL330-M288과 M077만 설정합니다.")
        return
    j = choose_joint(f, here - {f.id})
    bus.open(f.baud)
    write_all(bus, f, j)
    s.found = bus.open(BAUD).scan()
    if not s.sim:
        ui.log(f"REGISTERED {j.id} {j.name} {f.model_name} fw{f.firmware}")
    print()
    ui.ok(f"등록 완료. 모터에 '{j.id}'라고 라벨을 붙이세요. ({j.ko}, {f.model_name})")
    blink(bus, j.id)


def choose_joint(f: Found, used: set[int]) -> Joint:
    order = ORDER[f.model]
    guess = next((i for i in order if i not in used and i not in registered()), order[-1])
    print()
    rows = [[j.id, j.ko, MODELS.get(j.model, "아무거나"),
             "연결돼 있음" if j.id in used else ("등록한 적 있음" if j.id in registered() else "")] for j in JOINTS]
    ui.table(["ID", "관절", "필요한 모델", ""], rows, (0,))
    while True:
        i = ui.ask_int("\n이 모터를 넣을 자리의 ID", default=guess)
        j = BY_ID.get(i)
        if not j:
            print("  표에 있는 번호를 골라 주세요.")
        elif i in used:
            print(f"  {i}번 모터가 이미 연결돼 있습니다. 같은 번호가 둘이면 통신이 안 됩니다.")
        elif j.model == M288 and f.model == M077 and not ui.yes(
                f"  {j.ko}에는 M288이 필요합니다. M077은 힘이 약 1/3이라 원본 걷기 정책과 맞지 않습니다. 그래도 넣을까요?"):
            continue
        else:
            return j


def registered() -> set[int]:
    """지금까지 이 PC에서 등록한 번호 (기록 파일에서)."""
    out = set()
    for p in ui.LOGS.glob("manager_*.log"):
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if " REGISTERED " in line:
                out.add(int(line.split(" REGISTERED ")[1].split()[0]))
    return out


def write_all(bus: Bus, f: Found, j: Joint) -> None:
    """토크를 끄고 설정값 → 번호 → 통신 속도 순서로 쓰고, 새 번호로 다시 읽어 확인한다."""
    bus.torque(f.id, False)
    want = target(j.id, f.model)
    for name, v in want.items():
        if bus.read(f.id, name) != v:
            bus.write(f.id, name, v)
    if f.id != j.id:
        switch(bus, f.id, "id", j.id)
        if not bus.ping(j.id):
            raise BusError(f"번호를 {j.id}로 바꾼 뒤 응답이 없습니다. '모터 등록'을 다시 실행해 주세요.")
    if f.baud != BAUD:
        switch(bus, j.id, "baud_rate", 3)
        bus.open(BAUD)
        if not bus.ping(j.id):
            raise BusError("통신 속도를 바꾼 뒤 응답이 없습니다. '모터 등록'을 다시 실행해 주세요.")
    wrong = [n for n, v in want.items() if bus.read(j.id, n) != v]
    if wrong:
        raise BusError("다시 읽은 값이 다릅니다: " + ", ".join(REG[n].ko for n in wrong))
    ui.ok(f"설정값 {len(want)}개를 쓰고 다시 읽어 확인했습니다.")


def switch(bus: Bus, i: int, name: str, v: int) -> None:
    """번호·속도 변경은 응답이 새 설정으로 올 수 있어서, 응답 대신 다음 핑으로 확인한다."""
    try:
        bus.write(i, name, v, verify=False)
    except BusError as e:
        ui.log(f"{name} change on {i}: {e}")
    time.sleep(0.05)


def blink(bus: Bus, i: int, times: int = 3) -> None:
    for _ in range(times):
        for on in (1, 0):
            bus.write(i, "led", on)
            time.sleep(0.25 if not isinstance(bus.port, SimPort) else 0)


# ── 5. 모터 설정값 ────────────────────────────────────────────────────────────

def pick(s: Session, question: str = "모터 ID", many: bool = False) -> list[Found]:
    found = s.servos()
    show_found(found)
    hint = " (여러 개는 띄어쓰기, 전부는 a)" if many else ""
    text = ui.ask(f"\n{question}{hint}", str(found[0].id) if len(found) == 1 else None)
    if many and text.lower() in ("a", "ㅁ"):
        return found
    try:
        ids = [int(t) for t in text.replace(",", " ").split()]
    except ValueError:
        raise BusError("번호로 입력해 주세요.") from None
    missing = [i for i in ids if i not in {f.id for f in found}]
    if missing:
        raise BusError(f"연결된 모터가 아닙니다: {missing}")
    return [f for f in found if f.id in ids][: None if many else 1]


def show_differences(s: Session) -> dict[int, list]:
    out, rows = {}, []
    for f in s.servos():
        if f.id not in BY_ID:
            ui.warn(f"{f.id}번은 아직 등록하지 않은 모터라 건너뜁니다.")
            continue
        d = differences(s.bus, f)
        if d:
            out[f.id] = d
        rows += [[f.id, BY_ID[f.id].ko, REG[n].ko, got, want] for n, got, want in d]
        if f.model == M077 and BY_ID[f.id].model == M288:
            ui.warn(f"{label(f.id)}: M288 자리에 M077이 있습니다.")
    if rows:
        ui.table(["ID", "관절", "항목", "지금", "맞는 값"], rows, (0, 3, 4))
    else:
        ui.ok("모든 모터의 설정값이 맞습니다.")
    return out


def check_and_fix(s: Session) -> None:
    ui.title("설정값 점검")
    diffs = show_differences(s)
    if not diffs or not ui.yes(f"\n모터 {len(diffs)}개를 맞는 값으로 고칠까요? 고치는 동안 토크가 꺼집니다."):
        return
    apply(s, diffs)


def apply(s: Session, diffs: dict[int, list]) -> None:
    for i, d in diffs.items():
        s.bus.torque(i, False)
        s.torque_on.discard(i)
        for name, _got, want in d:
            s.bus.write(i, name, want)
        ui.ok(f"{label(i)}: {len(d)}개 고침")


def edit_settings(s: Session) -> None:
    ui.title("설정값 바꾸기")
    print("여기서 바꾼 값은 이 PC에 저장되고, 등록과 점검에 계속 쓰입니다.\n")
    text = ui.ask("관절 ID (모든 관절은 a)")
    key = "all" if text.lower() in ("a", "ㅁ") else str(int(text)) if text.isdigit() else ""
    if key != "all" and (not key or int(key) not in BY_ID):
        raise BusError("관절 ID가 아닙니다. 10~14, 20~24, 30~34, 41~43 중에서 골라 주세요.")
    j = None if key == "all" else BY_ID[int(key)]
    model = j.model if j and j.model else M288
    while True:
        saved = load_settings()
        base = standard(j.id if j else 0, model) | ({} if key == "all" else saved.get("all", {}))
        mine = saved.get(key, {})
        rows = []
        for n, r in enumerate(TUNABLE, 1):
            v = mine.get(r.name, base[r.name])
            auto = key == "all" and r.name in ("homing_offset", "velocity_limit") and r.name not in mine
            rows.append([n, r.ko, "관절마다 다름" if auto else v, "" if auto else base[r.name], f"{r.lo}~{r.hi}", r.unit,
                         ui.c("바꿈", "yellow") if r.name in mine else ""])
        print()
        ui.table(["번호", "항목", "값", "표준", "범위", "단위", ""], rows, (0, 2, 3))
        try:
            r = TUNABLE[ui.ask_int("\n바꿀 번호 (엔터 = 끝내기)", 1, len(TUNABLE)) - 1]
            raw = ui.ask(f"{r.ko} 새 값 (표준으로 되돌리기는 r)")
        except ui.Back:
            break
        if raw.lower() in ("r", "ㄱ"):
            mine.pop(r.name, None)
        else:
            try:
                v = int(raw)
            except ValueError:
                print("  숫자로 입력해 주세요.")
                continue
            if not r.lo <= v <= r.hi:
                print(f"  {r.lo} ~ {r.hi} 사이로 입력해 주세요.")
                continue
            if r.name in DANGER and not ui.yes(f"  {DANGER[r.name]} 그래도 바꿀까요?"):
                continue
            mine[r.name] = v
            if v == base[r.name]:
                mine.pop(r.name)
        saved[key] = mine
        save_settings(saved)
        ui.log(f"SETTING {key}.{r.name} = {mine.get(r.name, 'standard')}")
    if s.bus and s.found:
        print("\n연결된 모터와 비교합니다.")
        check_and_fix(s)


DANGER = {
    "homing_offset": "원점이 바뀌면 관절 각도가 전부 어긋납니다. 원본은 무릎만 -512입니다.",
    "drive_mode": "회전 방향이 바뀌면 원본 걷기 정책이 맞지 않습니다.",
    "operating_mode": "원본은 위치 제어(3)만 씁니다.",
    "shutdown": "보호 정지를 끄면 모터가 과열되거나 고장 날 수 있습니다.",
    "max_voltage_limit": "XL330 정격은 6.0 V입니다.",
    "current_limit": "원본은 1000 mA입니다. 높이면 기어가 상할 수 있습니다.",
}


def show_all_registers(s: Session) -> None:
    f = pick(s)[0]
    want = target(f.id, f.model)
    ui.title(f"{label(f.id)} · {f.model_name} · 펌웨어 v{f.firmware}")
    rows = []
    for r in EEPROM + RAM:
        v = s.bus.read(f.id, r.name)
        note = f"맞는 값 {want[r.name]}" if r.name in want and want[r.name] != v else ""
        rows.append([r.addr, r.ko, v, r.unit, "" if r.factory is None else r.factory, ui.c(note, "yellow")])
    ui.table(["주소", "항목", "값", "단위", "공장값", ""], rows, (0, 2, 4))


def write_one(s: Session) -> None:
    """설정 파일과 상관없이 레지스터 하나를 바로 쓴다."""
    f = pick(s)[0]
    regs = [r for r in EEPROM + RAM if r.name not in READ_ONLY | {"id", "baud_rate"}]
    ui.table(["번호", "주소", "항목", "범위", "단위"],
             [[n, r.addr, r.ko, f"{r.lo}~{r.hi}", r.unit] for n, r in enumerate(regs, 1)], (0, 1))
    r = regs[ui.ask_int("\n쓸 항목 번호", 1, len(regs)) - 1]
    print(f"지금 값: {s.bus.read(f.id, r.name)}")
    v = ui.ask_int(f"{r.ko} 새 값", r.lo, r.hi)
    if r.name in ("torque_enable", "goal_position") and not ui.yes("모터가 움직일 수 있습니다. 계속할까요?"):
        return
    if r.name in DANGER and not ui.yes(f"{DANGER[r.name]} 계속할까요?"):
        return
    if r.addr < 64:
        s.bus.torque(f.id, False)
        s.torque_on.discard(f.id)
    s.bus.write(f.id, r.name, v)
    if r.name == "torque_enable":
        (s.torque_on.add if v else s.torque_on.discard)(f.id)
    ui.ok(f"{label(f.id)} {r.ko} = {v}")


def factory_reset(s: Session) -> None:
    f = pick(s, "공장 초기화할 모터 ID")[0]
    if not ui.yes(f"{label(f.id)}의 번호와 설정이 모두 지워지고 새 모터(1번)가 됩니다. 초기화할까요?"):
        return
    s.bus.torque(f.id, False)
    s.torque_on.discard(f.id)
    s.bus.factory_reset(f.id)
    s.bus.open(FACTORY_BAUD)
    good = s.bus.ping(FACTORY_ID)
    s.bus.open(BAUD)
    if good:
        ui.ok("공장 초기화 완료. 다시 쓰려면 '모터 등록'을 해 주세요.")
    else:
        ui.warn("초기화 명령은 보냈지만 1번으로 응답하지 않습니다. 전원을 껐다 켜고 'U2D2 연결'로 찾아 주세요.")


def firmware(s: Session) -> None:
    ui.title("모터 펌웨어 확인")
    for f in s.servos():
        if f.firmware in (3, 4):
            ui.ok(f"{label(f.id)}: v{f.firmware} (ROBOTIS 충격 보호 펌웨어)")
        elif f.firmware >= 46:
            ui.ok(f"{label(f.id)}: v{f.firmware}")
        else:
            ui.warn(f"{label(f.id)}: v{f.firmware}. 원본 로봇 프로그램은 v46 이상이 필요합니다.")
    print("\n펌웨어를 바꾸는 일은 ROBOTIS의 DYNAMIXEL Wizard 2.0으로만 할 수 있습니다.")
    if ui.yes("DYNAMIXEL Wizard 2.0 안내 페이지를 열까요?"):
        s.drop()          # 포트를 놓아야 Wizard가 쓸 수 있다
        webbrowser.open("https://emanual.robotis.com/docs/en/software/dynamixel/dynamixel_wizard2/")


def menu_settings(s: Session) -> None:
    ui.menu("모터 설정값", [
        ("1", "점검하고 고치기 (연결된 모터 전부)", lambda: check_and_fix(s)),
        ("2", "설정값 바꾸기 (전류 한계, 온도 한계, 원점 보정 등 16개)", lambda: edit_settings(s)),
        ("3", "모터 1개의 모든 값 보기", lambda: show_all_registers(s)),
        ("4", "값 1개만 모터에 바로 쓰기", lambda: write_one(s)),
        ("5", "펌웨어 버전 확인", lambda: firmware(s)),
        ("6", "공장 초기화", lambda: factory_reset(s)),
    ], lambda: print(" " + s.status()))


# ── 6. 움직이기 ───────────────────────────────────────────────────────────────

SPEED = 30          # 약 7 rpm


def move(s: Session, goals: dict[int, float], speed: int = SPEED, wait: float = 6.0) -> None:
    """천천히 움직이고 도착을 확인한다. Ctrl+C를 누르면 토크를 끈다."""
    bus = s.bus
    try:
        for i, d in goals.items():
            err = bus.read(i, "hardware_error_status")
            if err:
                raise BusError(f"{label(i)}: 오류 상태입니다 ({hw_error_text(err)}). 디버깅 > 오류 지우기를 먼저 해 주세요.")
            bus.write(i, "position_p_gain", 200)     # 원본 런타임의 게인
            bus.write(i, "profile_velocity", speed)
            bus.torque(i, True)
            s.torque_on.add(i)
        for i, d in goals.items():
            bus.write(i, "goal_position", pos(d))
        end = time.time() + wait
        while time.time() < end:
            left = {i: d - deg(bus.state(i).position) for i, d in goals.items()}
            print("  " + "  ".join(f"{i}: {left[i]:+.1f}°" for i in left) + "      ", end="\r")
            if all(abs(v) < 1.5 for v in left.values()):
                break
            time.sleep(0.05)
        print()
    except KeyboardInterrupt:
        s.all_off()
        print("\n멈추고 토크를 껐습니다.")
        raise ui.Back from None
    except BusError:
        s.all_off()
        raise
    for i, d in goals.items():
        got = deg(bus.state(i).position)
        (ui.ok if abs(got - d) < 3 else ui.warn)(f"{label(i)}: 목표 {d:+.1f}°, 지금 {got:+.1f}°")


def limits(i: int) -> tuple[float, float]:
    j = BY_ID.get(i)
    return (j.lo, j.hi) if j else (-90.0, 90.0)


def go_zero(s: Session) -> None:
    ui.title("원점(2048)으로 보내기: 부품을 붙이기 전에")
    found = pick(s, "모터 ID", many=True)
    for f in found:
        want = target(f.id, f.model)["homing_offset"]
        if s.bus.read(f.id, "homing_offset") != want:
            raise BusError(f"{label(f.id)}: 원점 보정값이 {want}가 아닙니다. '점검하고 고치기'를 먼저 해 주세요.")
    print("모터 축이 천천히 돕니다. 이미 부품이 붙어 있으면 걸리는 것이 없는지 확인하세요.")
    if not ui.yes("움직일까요?"):
        return
    move(s, {f.id: 0.0 for f in found})
    print("\n토크가 켜져 있습니다. 이 상태 그대로 혼에 부품을 붙이세요.")
    for f in found:
        if f.id in BY_ID and not BY_ID[f.id].spare:
            ui.info(f"{label(f.id)}: " + ("혼 홈이 왼쪽으로 45° 돌아가 있어야 맞습니다 (원점 B)" if BY_ID[f.id].homing
                                           else "케이스의 홈과 혼의 홈이 한 줄이어야 맞습니다 (원점 A)"))


def jog(s: Session) -> None:
    f = pick(s)[0]
    lo, hi = limits(f.id)
    print(f"\n{label(f.id)}: 가동 범위 {lo:+.0f}° ~ {hi:+.0f}°, 지금 {deg(s.bus.state(f.id).position):+.1f}°")
    print("각도를 입력하면 움직입니다. 엔터를 누르면 토크를 끄고 끝냅니다.")
    try:
        while True:
            move(s, {f.id: ui.ask_float("각도", lo, hi)})
    finally:
        s.all_off()


def wiggle(s: Session) -> None:
    ui.title("움직임 시험: 지금 자리에서 ±10°")
    found = pick(s, "모터 ID", many=True)
    if not ui.yes("고른 모터가 하나씩 움직입니다. 시작할까요?"):
        return
    try:
        for f in found:
            lo, hi = limits(f.id)
            here = deg(s.bus.state(f.id).position)
            if not lo <= here <= hi:
                ui.warn(f"{label(f.id)}: 지금 {here:+.1f}°로 가동 범위 밖입니다. '원점으로 보내기'를 먼저 해 주세요.")
                continue
            for d in (min(hi, here + 10), max(lo, here - 10), here):
                move(s, {f.id: d}, wait=3)
            s.all_off()
    finally:
        s.all_off()


def mouth(s: Session) -> None:
    ui.title("부리 열고 닫기 (34번)")
    if 34 not in {f.id for f in s.servos()}:
        raise BusError("34번(부리) 모터가 연결돼 있지 않습니다.")
    n = ui.ask_int("몇 번 열고 닫을까요?", 1, 20, 3)
    try:
        for _ in range(n):
            move(s, {34: 30.0}, speed=120, wait=2)
            move(s, {34: -5.0}, speed=120, wait=2)
    finally:
        s.all_off()


def go_home(s: Session) -> None:
    ui.title("기본 자세 (서 있는 자세)")
    found = [f for f in s.servos() if f.id in ROBOT_IDS]
    print("연결된 관절이 함께 움직입니다. 로봇을 끈으로 매달거나 손으로 받친 상태에서만 하세요.")
    if not found or not ui.yes(f"모터 {len(found)}개를 움직일까요?"):
        return
    move(s, {f.id: math.degrees(BY_ID[f.id].home) for f in found}, speed=20, wait=12)


def torque_off(s: Session) -> None:
    found = s.servos()
    if len(found) > 5:
        print("서 있는 로봇이라면 바로 주저앉습니다. 손으로 받쳐 주세요.")
        if not ui.yes("모든 토크를 끌까요?"):
            return
    for f in found:
        s.bus.torque(f.id, False)
        s.torque_on.discard(f.id)
    ui.ok(f"모터 {len(found)}개의 토크를 껐습니다. 손으로 돌릴 수 있습니다.")


def menu_move(s: Session) -> None:
    ui.menu("모터 움직이기", [
        ("1", "원점(2048)으로 보내기: 부품 붙이기 전에", lambda: go_zero(s)),
        ("2", "각도를 입력해서 움직이기", lambda: jog(s)),
        ("3", "움직임 시험 (±10°)", lambda: wiggle(s)),
        ("4", "부리 열고 닫기", lambda: mouth(s)),
        ("5", "기본 자세로 보내기 (다 조립한 뒤)", lambda: go_home(s)),
        ("0", "모든 토크 끄기", lambda: torque_off(s)),
    ], lambda: print(" " + s.status() + (ui.c(f" · 토크 켜짐 {sorted(s.torque_on)}", "yellow") if s.torque_on else "")
                     + "\n 움직이는 중에 Ctrl+C를 누르면 멈추고 토크를 끕니다."))
