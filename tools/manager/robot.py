"""로봇 보드(Radxa Zero 3W)에 SSH로 연결해서 설정을 주고받고 상태를 본다. ssh·scp는 Windows에 들어 있다."""
from __future__ import annotations

import datetime as dt
import json
import re
import shutil
import subprocess
import webbrowser

import tomlkit

import settings
import ui

FILE = ui.ROOT / "settings" / "robot_board.json"
REMOTE = "/var/lib/robot/robotd.toml"           # 로봇의 사용자 설정 (업데이트해도 남는 파일)


def host() -> str:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))["host"]
    except (OSError, ValueError, KeyError):
        return ""


def set_host() -> None:
    print("보드 주소를 '사용자이름@IP주소'로 입력하세요. 예: microduck@192.168.0.42")
    h = ui.ask("주소", host() or None)
    if not re.fullmatch(r"[A-Za-z_][\w.-]*@[A-Za-z0-9][\w.-]*", h):
        ui.bad("형식이 다릅니다. 예: microduck@192.168.0.42")
        return
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps({"host": h}), encoding="utf-8")
    ui.ok(f"저장했습니다: {h}")


def need() -> str:
    if not shutil.which("ssh") or not shutil.which("scp"):
        raise RuntimeError("ssh가 없습니다. Windows 설정 > 선택적 기능에서 'OpenSSH 클라이언트'를 설치해 주세요.")
    if not host():
        set_host()
    if not host():
        raise ui.Back
    return host()


def ssh(command: str, capture: bool = False, tty: bool = False) -> subprocess.CompletedProcess:
    args = ["ssh", "-o", "ConnectTimeout=8"] + (["-t"] if tty else []) + [need(), command]
    ui.log(f"SSH {command}")
    r = subprocess.run(args, stdout=subprocess.PIPE if capture else None, text=True, encoding="utf-8", errors="replace")
    if r.returncode == 255:
        raise RuntimeError("보드에 연결하지 못했습니다. 전원, 와이파이, 주소, 비밀번호를 확인해 주세요.")
    return r


def health() -> None:
    r = ssh("command -v robotctl >/dev/null && robotctl health || { echo; uptime; df -h / | tail -1; "
            "command -v robotctl >/dev/null || echo 'robotctl: not installed'; }")
    if r.returncode:
        ui.warn("상태를 끝까지 읽지 못했습니다.")


def read_remote() -> tomlkit.TOMLDocument:
    r = ssh(f"cat {REMOTE} 2>/dev/null || true", capture=True)
    return tomlkit.parse(r.stdout)


def compare(mine, theirs) -> list[list]:
    a, b = settings.changed(mine), settings.changed(theirs)
    return [[settings.KEYS[k]["ko"], settings.show(a[k]) if k in a else "기본값",
             settings.show(b[k]) if k in b else "기본값", k] for k in settings.KEYS if a.get(k) != b.get(k)]


def pull() -> None:
    ui.title("로봇의 설정 가져오기")
    theirs = read_remote()
    rows = compare(settings.load(), theirs)
    if not rows:
        ui.ok("PC와 로봇의 설정이 같습니다.")
        return
    ui.table(["항목", "PC", "로봇", "이름"], rows)
    if not ui.yes("\nPC의 설정을 로봇의 설정으로 바꿀까요? 지금 PC 파일은 복사해 둡니다."):
        return
    if settings.FILE.exists():
        shutil.copy2(settings.FILE, settings.FILE.with_name(f"robotd_backup_{dt.datetime.now():%Y%m%d_%H%M%S}.toml"))
    settings.save(theirs)
    ui.ok("가져왔습니다.")


def push() -> None:
    """로봇 파일에 이 PC에서 고른 값을 합친다. 로봇에만 있는 항목(동작 목록, 카메라 보정 등)은 그대로 둔다."""
    ui.title("설정을 로봇에 보내기")
    mine = settings.load()
    wrong = settings.problems(mine)
    if wrong:
        raise RuntimeError("잘못된 값이 있어 보내지 않았습니다. " + wrong[0])
    theirs = read_remote()
    rows = compare(mine, theirs)
    if not rows:
        ui.ok("PC와 로봇의 설정이 같습니다. 보낼 것이 없습니다.")
        return
    ui.table(["항목", "PC (보낼 값)", "로봇 (지금 값)", "이름"], rows)
    if not ui.yes("\n로봇에 적용할까요? 로봇의 지금 파일은 따로 복사해 둡니다."):
        return
    for k, e in settings.KEYS.items():
        if e["kind"] not in settings.LOCKED:
            settings.put(theirs, k, settings.get(mine, k))
    out = ui.ROOT / "settings" / "robotd_to_send.toml"
    settings.save(theirs, out)
    r = subprocess.run(["scp", "-o", "ConnectTimeout=8", str(out), f"{need()}:/tmp/robotd_new.toml"])
    if r.returncode:
        raise RuntimeError("파일을 보내지 못했습니다.")
    stamp = f"{dt.datetime.now():%Y%m%d_%H%M%S}"
    # 원본 프로그램으로 먼저 읽어 보고, 문제가 없을 때만 바꾼다.
    r = ssh(f"robotctl configure --file /tmp/robotd_new.toml --list >/dev/null && "
            f"{{ [ ! -f {REMOTE} ] || sudo cp -p {REMOTE} {REMOTE}.bak_{stamp}; }} && "
            f"sudo install -m 644 /tmp/robotd_new.toml {REMOTE}; r=$?; rm -f /tmp/robotd_new.toml; exit $r", tty=True)
    if r.returncode:
        ui.bad("로봇이 이 설정을 받지 않았습니다. 로봇의 설정은 그대로입니다.")
        return
    ui.ok("로봇에 저장했습니다.")
    print("새 값은 로봇 프로그램을 다시 시작해야 적용됩니다. 다시 시작하면 모터 힘이 잠깐 빠질 수 있습니다.")
    if ui.yes("로봇을 앉히거나 받친 상태인가요? 지금 다시 시작할까요?"):
        restart()


def restart() -> None:
    r = ssh("sudo systemctl restart robotd && for u in mediad tofd mapd; do "
            "systemctl is-active --quiet $u && sudo systemctl restart $u; done; systemctl is-active robotd", tty=True)
    (ui.bad if r.returncode else ui.ok)("다시 시작하지 못했습니다." if r.returncode else "다시 시작했습니다.")


def restart_ask() -> None:
    if ui.yes("로봇이 주저앉을 수 있습니다. 받친 상태에서 다시 시작할까요?"):
        restart()


def logs() -> None:
    ui.LOGS.mkdir(exist_ok=True)
    r = ssh("journalctl -u robotd -u mediad -u tofd -u configd -b -n 400 --no-pager", capture=True)
    path = ui.LOGS / f"robot_log_{dt.datetime.now():%Y%m%d_%H%M%S}.txt"
    path.write_text(r.stdout, encoding="utf-8")
    print("\n".join(r.stdout.splitlines()[-25:]))
    ui.ok(f"저장: {path}")


def menu() -> None:
    ui.menu("로봇 보드 연결 (Radxa Zero 3W)", [
        ("1", "보드 주소 정하기", set_host),
        ("2", "로봇 상태 보기", health),
        ("3", "설정 보내기 (PC → 로봇)", push),
        ("4", "설정 가져오기 (로봇 → PC)", pull),
        ("5", "실시간 보기 (robotctl monitor, 끝내기 q)", lambda: ssh("robotctl monitor", tty=True)),
        ("6", "로봇 기록 저장", logs),
        ("7", "로봇 프로그램 다시 시작", restart_ask),
        ("8", "명령 창 열기 (SSH)", lambda: ssh("exec $SHELL -l", tty=True)),
        ("9", "보드 처음 설치하는 방법 (원본 안내 페이지)", lambda: webbrowser.open(
            "https://github.com/pollen-robotics/microduck/blob/main/docs/robot/install-dev.md")),
    ], lambda: print(f" 보드 주소: {host() or '아직 없음'}"))
