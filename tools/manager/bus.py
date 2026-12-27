"""다이나믹셀 버스: 레지스터 표, 포트 찾기, 읽기·쓰기, 가상 모터.

레지스터 주소·범위: ROBOTIS e-manual XL330-M288 / XL330-M077.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass

from dynamixel_sdk import COMM_SUCCESS, GroupSyncRead, PacketHandler, PortHandler

BAUDS = {0: 9600, 1: 57600, 2: 115200, 3: 1_000_000, 4: 2_000_000, 5: 3_000_000, 6: 4_000_000}
BAUD = 1_000_000                       # 로봇 버스 속도
FACTORY_BAUD, FACTORY_ID = 57_600, 1   # 새 모터
IMU_ID = 200
MODELS = {1190: "XL330-M077", 1200: "XL330-M288"}
RATED_MAX_V, RATED_MIN_V = 6.0, 3.7    # XL330 정격 (권장 5.0 V)


@dataclass(frozen=True)
class Reg:
    name: str
    addr: int
    size: int
    lo: int
    hi: int
    ko: str
    factory: int | None = None         # 공장값
    unit: str = ""
    signed: bool = False


# 전원을 꺼도 남는 값 (EEPROM). 토크가 켜져 있으면 쓸 수 없다.
EEPROM = [
    Reg("id", 7, 1, 0, 252, "모터 번호", 1),
    Reg("baud_rate", 8, 1, 0, 6, "통신 속도 (1=57600, 3=1M)", 1),
    Reg("return_delay_time", 9, 1, 0, 254, "응답 지연 (2µs 단위)", 250),
    Reg("drive_mode", 10, 1, 0, 13, "회전 방향·프로파일 방식 (0=정방향)", 0),
    Reg("operating_mode", 11, 1, 0, 16, "동작 방식 (3=위치 제어)", 3),
    Reg("shadow_id", 12, 1, 0, 255, "보조 번호 (255=안 씀)", 255),
    Reg("homing_offset", 20, 4, -1024, 1024, "원점 보정 (4096=한 바퀴)", 0, "칸", True),
    Reg("moving_threshold", 24, 4, 0, 1023, "움직임 판정 속도", 10, "0.229rpm"),
    Reg("temperature_limit", 31, 1, 0, 70, "온도 한계", 70, "°C"),
    Reg("max_voltage_limit", 32, 2, 31, 70, "최고 전압 한계", 70, "0.1V"),
    Reg("min_voltage_limit", 34, 2, 31, 70, "최저 전압 한계", 35, "0.1V"),
    Reg("pwm_limit", 36, 2, 0, 885, "출력 한계 (885=100%)", 885),
    Reg("current_limit", 38, 2, 0, 1750, "전류 한계", 1750, "mA"),
    Reg("velocity_limit", 44, 4, 0, 2047, "속도 한계", None, "0.229rpm"),
    Reg("max_position_limit", 48, 4, 0, 4095, "최대 위치 한계", 4095, "칸"),
    Reg("min_position_limit", 52, 4, 0, 4095, "최소 위치 한계", 0, "칸"),
    Reg("startup_configuration", 60, 1, 0, 3, "켜질 때 동작", 0),
    Reg("pwm_slope", 62, 1, 1, 255, "출력 변화 속도", 140),
    Reg("shutdown", 63, 1, 0, 63, "보호 정지 조건 (비트)", 53),
]
# 전원을 끄면 지워지는 값 (RAM)
RAM = [
    Reg("torque_enable", 64, 1, 0, 1, "토크 (1=켜짐)", 0),
    Reg("led", 65, 1, 0, 1, "LED", 0),
    Reg("hardware_error_status", 70, 1, 0, 255, "하드웨어 오류", 0),
    Reg("position_d_gain", 80, 2, 0, 16383, "위치 D 게인", 0),
    Reg("position_i_gain", 82, 2, 0, 16383, "위치 I 게인", 0),
    Reg("position_p_gain", 84, 2, 0, 16383, "위치 P 게인", 400),
    Reg("goal_pwm", 100, 2, -885, 885, "목표 출력", None, "", True),
    Reg("profile_acceleration", 108, 4, 0, 32767, "움직임 가속도", 0),
    Reg("profile_velocity", 112, 4, 0, 32767, "움직임 속도 (0=최고)", 0, "0.229rpm"),
    Reg("goal_position", 116, 4, 0, 4095, "목표 위치", None, "칸", True),
    Reg("present_pwm", 124, 2, -885, 885, "현재 출력", None, "", True),
    Reg("present_current", 126, 2, -1750, 1750, "현재 전류", None, "mA", True),
    Reg("present_velocity", 128, 4, -2047, 2047, "현재 속도", None, "0.229rpm", True),
    Reg("present_position", 132, 4, 0, 4095, "현재 위치", None, "칸", True),
    Reg("present_voltage", 144, 2, 0, 160, "현재 전압", None, "0.1V"),
    Reg("present_temperature", 146, 1, 0, 100, "현재 온도", None, "°C"),
]
REG = {r.name: r for r in EEPROM + RAM}
READ_ONLY = {"hardware_error_status", "present_pwm", "present_current", "present_velocity",
             "present_position", "present_voltage", "present_temperature"}
VELOCITY_FACTORY = {1190: 1620, 1200: 445}

HW_ERRORS = {0x01: "입력 전압이 범위를 벗어남", 0x04: "과열", 0x10: "전기 충격 또는 전원 부족", 0x20: "과부하 (걸렸거나 너무 무거움)"}


def hw_error_text(v: int) -> str:
    return ", ".join(t for bit, t in HW_ERRORS.items() if v & bit) or (f"0x{v:02x}" if v else "없음")


class BusError(RuntimeError):
    pass


@dataclass
class Found:
    id: int
    baud: int
    model: int
    firmware: int

    @property
    def model_name(self) -> str:
        return "IMU 보드" if self.id == IMU_ID else MODELS.get(self.model, f"모델 {self.model}")


@dataclass
class State:
    pwm: int
    current: int
    velocity: int
    position: int
    voltage: float
    temperature: int


def signed(v: int, size: int) -> int:
    return v - (1 << 8 * size) if v >> (8 * size - 1) else v


def le(data) -> int:
    return int.from_bytes(bytes(data), "little")


class Bus:
    def __init__(self, port: str, handler=None):
        self.name = port
        self.port = handler or PortHandler(port)
        self.ph = PacketHandler(2.0)
        self.baud = 0
        self.alerts: set[int] = set()     # 응답에 '하드웨어 오류' 표시가 붙은 모터

    # ── 포트 ──
    def open(self, baud: int = BAUD) -> "Bus":
        if self.baud == baud:
            return self
        try:
            good = self.port.setBaudRate(baud)
        except (OSError, ValueError) as e:    # serial.SerialException은 OSError
            self.baud = 0
            text = str(e)
            if "PermissionError" in text or "denied" in text.lower() or "액세스" in text:
                raise BusError(f"{self.name}를 다른 프로그램이 쓰고 있습니다. DYNAMIXEL Wizard나 아두이노 IDE를 닫고 다시 해 주세요.") from e
            raise BusError(f"{self.name}를 열 수 없습니다. U2D2의 USB를 뺐다가 다시 꽂아 주세요. ({text})") from e
        if not good:
            raise BusError(f"{self.name}에서 {baud} bps를 쓸 수 없습니다.")
        self.baud = baud
        return self

    def close(self) -> None:
        if self.port.is_open:
            self.port.closePort()
        self.baud = 0

    # ── 읽기·쓰기 ──
    def _check(self, what: str, res: int, err: int, ident: int) -> None:
        if res != COMM_SUCCESS:
            raise BusError(f"{what}: 응답 없음 ({self.ph.getTxRxResult(res).strip('[] ')})")
        if err & 0x80:
            self.alerts.add(ident)
        if err & 0x7F:
            raise BusError(f"{what}: 모터가 거부함 ({self.ph.getRxPacketError(err & 0x7F).strip('[] ')})")

    def read_raw(self, i: int, addr: int, size: int) -> list[int]:
        for attempt in range(3):               # 한 번 놓친 응답은 흔하다
            try:
                data, res, err = self.ph.readTxRx(self.port, i, addr, size)
            except IndexError:                 # 깨진 짧은 응답에서 SDK가 내는 오류
                data, res, err = [], -3002, 0
            if res == COMM_SUCCESS and len(data) >= size:
                break
        self._check(f"모터 {i} 읽기 (주소 {addr})", res, err, i)
        return list(data)

    def read(self, i: int, name: str) -> int:
        r = REG[name]
        v = le(self.read_raw(i, r.addr, r.size))
        return signed(v, r.size) if r.signed else v

    def write_raw(self, i: int, addr: int, size: int, value: int) -> None:
        data = list((value & ((1 << 8 * size) - 1)).to_bytes(size, "little"))
        res, err = self.ph.writeTxRx(self.port, i, addr, size, data)
        self._check(f"모터 {i} 쓰기 (주소 {addr})", res, err, i)

    def write(self, i: int, name: str, value: int, verify: bool = True) -> None:
        r = REG[name]
        if not r.lo <= value <= r.hi:
            raise BusError(f"{r.ko}: {value}는 범위({r.lo}~{r.hi})를 벗어납니다.")
        self.write_raw(i, r.addr, r.size, value)
        if verify:
            if r.addr < 64:
                time.sleep(0.02)               # EEPROM 저장 시간
            got = self.read(i, name)
            if got != value:
                raise BusError(f"모터 {i} {r.ko}: {value}를 썼는데 {got}로 읽힙니다.")

    def ping(self, i: int) -> Found | None:
        for _ in range(2):
            try:
                model, res, _err = self.ph.ping(self.port, i)
                if res == COMM_SUCCESS:
                    return Found(i, self.baud, model, self.read_raw(i, 6, 1)[0])
            except (IndexError, BusError):
                continue
        return None

    def scan(self, bauds=(BAUD,), progress=None) -> list[Found]:
        found = []
        for b in bauds:
            if progress:
                progress(b)
            self.open(b)
            try:
                data, _ = self.ph.broadcastPing(self.port)
            except IndexError:
                data = {}
            found += [Found(i, b, m, fw) for i, (m, fw) in sorted(data.items())]
        return found

    def state(self, i: int) -> State:
        d = self.read_raw(i, 124, 23)
        return State(signed(le(d[0:2]), 2), signed(le(d[2:4]), 2), signed(le(d[4:8]), 4),
                     signed(le(d[8:12]), 4), le(d[20:22]) / 10, d[22])

    def sync_positions(self, ids: list[int]) -> dict[int, int]:
        """원본 런타임과 같은 묶음 읽기 (주소 124, 12바이트)."""
        g = GroupSyncRead(self.port, self.ph, 124, 12)
        for i in ids:
            g.addParam(i)
        try:
            g.txRxPacket()
        except IndexError:
            return {}
        return {i: signed(g.getData(i, 132, 4), 4) for i in ids if g.isAvailable(i, 132, 4)}

    # ── 동작 ──
    def torque(self, i: int, on: bool) -> None:
        self.write(i, "torque_enable", int(on))

    def reboot(self, i: int) -> None:
        res, err = self.ph.reboot(self.port, i)
        self._check(f"모터 {i} 재부팅", res, err, i)
        self.alerts.discard(i)
        time.sleep(0.6 if not isinstance(self.port, SimPort) else 0)

    def factory_reset(self, i: int) -> None:
        res, err = self.ph.factoryReset(self.port, i, 0xFF)
        self._check(f"모터 {i} 공장 초기화", res, err, i)
        time.sleep(1.0 if not isinstance(self.port, SimPort) else 0)


# ── 포트 찾기 ────────────────────────────────────────────────────────────────

@dataclass
class Port:
    device: str
    label: str
    is_u2d2: bool


def list_ports() -> list[Port]:
    from serial.tools import list_ports as lp
    out = []
    for p in lp.comports():
        u2d2 = p.vid == 0x0403 and p.pid == 0x6014     # U2D2의 FTDI 칩 (FT232H)
        if p.vid is None and "bluetooth" in (p.description or "").lower():
            continue
        out.append(Port(p.device, "U2D2로 보임" if u2d2 else (p.description or "?"), u2d2))
    return sorted(out, key=lambda p: (not p.is_u2d2, p.device))


def latency_key(device: str) -> tuple[str, int] | None:
    """Windows에서 이 COM 포트의 FTDI 지연 설정이 있는 레지스트리 위치와 현재 값(ms)."""
    if os.name != "nt":
        return None
    import winreg
    base = r"SYSTEM\CurrentControlSet\Enum\FTDIBUS"

    def subkeys(path):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                return [winreg.EnumKey(k, n) for n in range(winreg.QueryInfoKey(k)[0])]
        except OSError:
            return []
    for a in subkeys(base):
        for b in subkeys(f"{base}\\{a}"):
            path = f"{base}\\{a}\\{b}\\Device Parameters"
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                    if winreg.QueryValueEx(k, "PortName")[0].upper() == device.upper():
                        return path, int(winreg.QueryValueEx(k, "LatencyTimer")[0])
            except OSError:
                continue
    return None


# ── 가상 모터 (연습 모드·시험) ────────────────────────────────────────────────

class SimServo:
    def __init__(self, ident: int, model: int, baud: int = FACTORY_BAUD, firmware: int = 52):
        self.model, self.firmware = model, firmware
        self.reset()
        self.set("id", ident)
        self.set("baud_rate", next(k for k, v in BAUDS.items() if v == baud))

    def reset(self) -> None:
        self.mem = bytearray(256)
        self.mem[0:2] = self.model.to_bytes(2, "little")
        self.mem[6] = self.firmware
        for r in EEPROM + RAM:
            v = VELOCITY_FACTORY[self.model] if r.name == "velocity_limit" else r.factory
            self.set(r.name, v or 0)
        self.set("present_position", 1900)
        self.set("goal_position", 1900)
        self.set("present_voltage", 50)
        self.set("present_temperature", 31)

    def set(self, name: str, v: int) -> None:
        r = REG[name]
        self.mem[r.addr:r.addr + r.size] = (v & ((1 << 8 * r.size) - 1)).to_bytes(r.size, "little")

    def get(self, name: str) -> int:
        r = REG[name]
        v = le(self.mem[r.addr:r.addr + r.size])
        return signed(v, r.size) if r.signed else v

    def step(self) -> None:
        if self.get("torque_enable"):
            now, goal = self.get("present_position"), self.get("goal_position")
            self.set("present_position", now + max(-200, min(200, goal - now)))
            self.set("present_current", 60 if goal != now else 8)
        else:
            self.set("present_current", 0)


class SimPort:
    """SDK의 PortHandler 자리에 끼우는 가상 버스. 실제 패킷을 그대로 해석하고 응답한다."""

    def __init__(self, servos: list[SimServo] | None = None):
        self.servos = servos if servos is not None else [
            SimServo(33, 1200, BAUD), SimServo(34, 1190, BAUD), SimServo(1, 1200)]
        self.rx = bytearray()
        self.baudrate, self.is_open, self.is_using = BAUD, False, False
        self.deadline = 0.0
        self.drop = 0                         # 다음 n개 응답을 일부러 버림 (시험용)
        self.ph = PacketHandler(2.0)

    def setBaudRate(self, b):
        self.baudrate, self.is_open = b, True
        self.rx.clear()
        return True

    def getBaudRate(self):
        return self.baudrate

    def closePort(self):
        self.is_open = False

    def clearPort(self):
        self.rx.clear()

    def getBytesAvailable(self):
        return len(self.rx)

    def readPort(self, n):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def setPacketTimeout(self, _n):
        self.deadline = 0

    def setPacketTimeoutMillis(self, _ms):
        self.deadline = 0

    def isPacketTimeout(self):
        return not self.rx                    # 답이 없으면 바로 시간 초과

    def reply(self, ident: int, params: bytes = b"", err: int = 0) -> None:
        if self.drop:
            self.drop -= 1
            return
        n = len(params) + 4
        pkt = [0xFF, 0xFF, 0xFD, 0, ident, n & 255, n >> 8, 0x55, err, *params]
        crc = self.ph.updateCRC(0, pkt + [0, 0], len(pkt))
        self.rx += bytes(pkt + [crc & 255, crc >> 8])

    def writePort(self, packet):
        p = list(packet)
        ident, inst, params = p[4], p[7], bytes(p[8:-2])
        for s in self.servos:
            s.step()
        here = [s for s in self.servos if BAUDS[s.get("baud_rate")] == self.baudrate]
        if inst == 0x01:                      # ping
            for s in sorted(here, key=lambda s: s.get("id")):
                if ident in (0xFE, s.get("id")):
                    self.reply(s.get("id"), bytes([*s.mem[0:2], s.mem[6]]))
            return len(p)
        if inst == 0x82:                      # sync read
            addr, size = le(params[0:2]), le(params[2:4])
            for i in params[4:]:
                for s in here:
                    if s.get("id") == i:
                        self.reply(i, bytes(s.mem[addr:addr + size]))
            return len(p)
        for s in [s for s in here if s.get("id") == ident]:
            alert = 0x80 if s.get("hardware_error_status") else 0
            if inst == 0x02:
                addr, size = le(params[0:2]), le(params[2:4])
                self.reply(ident, bytes(s.mem[addr:addr + size]), alert)
            elif inst == 0x03:
                addr = le(params[0:2])
                if addr < 64 and s.get("torque_enable"):
                    self.reply(ident, err=0x07 | alert)     # EEPROM 잠김
                    continue
                if addr == 64 and alert:
                    self.reply(ident, err=alert)            # 오류 상태에서는 토크가 안 켜짐
                    continue
                if addr == 64 and params[2] and not s.get("torque_enable"):
                    s.set("goal_position", s.get("present_position"))
                self.reply(ident, err=alert)
                s.mem[addr:addr + len(params) - 2] = params[2:]
            elif inst == 0x08:
                self.reply(ident)
                s.set("hardware_error_status", 0)
                s.set("torque_enable", 0)
            elif inst == 0x06:
                self.reply(ident)
                s.reset()
        return len(p)
