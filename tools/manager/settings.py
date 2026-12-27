"""마이크로덕 본체 설정값(robotd.toml). 기본값에서 바꾼 것만 settings/robotd.toml에 저장한다.

항목·기본값·한계는 data/robot_settings.json (원본 저장소의 설정 검사기에서 뽑음).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import tomlkit

import ui

FILE = ui.ROOT / "settings" / "robotd.toml"
SCHEMA = json.loads((Path(__file__).parent / "data/robot_settings.json").read_text(encoding="utf-8"))
KEYS = {e["key"]: e for e in SCHEMA["keys"]}
LOCKED = {"table", "record"}                     # 값 하나가 아니라 로봇의 도구가 관리하는 항목

GROUPS = [
    ("걷기와 동작", ["policy", "control"]),
    ("안전 (넘어짐, 신호 끊김, 배터리)", ["safety", "pickup"]),
    ("모터 버스와 보드", ["bus", "board", "head_imu"]),
    ("소리와 감정", ["audio", "emotions", "chorale", "theremin"]),
    ("카메라와 물체 찾기", ["media", "duck_detector", "person_detector"]),
    ("게임패드 버튼과 속도", ["pad", "pad_drive", "pad_head", "pad_body", "pad_roller", "pad_imu_head_control", "netpad"]),
    ("게임패드 스틱 배치", ["pad_axes"]),
    ("가만히 있을 때 움직임", ["idle"]),
    ("스스로 움직이기", ["autonomous", "follow", "laser", "map"]),
    ("축구", ["soccer"]),
    ("업데이트 검사", ["update_gate"]),
]


def load(path: Path = FILE) -> tomlkit.TOMLDocument:
    if not path.exists():
        return tomlkit.document()
    try:
        return tomlkit.parse(path.read_text(encoding="utf-8-sig"))
    except Exception as e:  # noqa: BLE001 - tomlkit의 여러 해석 오류
        raise RuntimeError(f"{path} 파일을 읽을 수 없습니다: {e}") from e


def get(doc, key: str):
    node = doc
    for part in key.split("."):
        if not hasattr(node, "get") or part not in node:
            return None
        node = node[part]
    return node.unwrap() if hasattr(node, "unwrap") else node


def put(doc, key: str, value) -> None:
    """value가 None이면 지운다. 다른 줄과 설명은 그대로 둔다."""
    *sections, name = key.split(".")
    node, trail = doc, []
    for part in sections:
        if part not in node:
            if value is None:
                return
            node[part] = tomlkit.table(is_super_table=part != sections[-1])
        trail.append((node, part))
        node = node[part]
    if value is None:
        node.pop(name, None)
        for parent, part in reversed(trail):     # 빈 제목 줄은 남기지 않는다
            if not len(parent[part]):
                parent.pop(part)
    else:
        node[name] = value


def changed(doc) -> dict[str, object]:
    return {k: v for k in KEYS if (v := get(doc, k)) is not None}


def show(v) -> str:
    if v is True:
        return "켜짐"
    if v is False:
        return "꺼짐"
    if isinstance(v, list):
        return ", ".join(map(str, v))
    return f"{v:g}" if isinstance(v, float) else str(v) or "없음"


def default_text(e: dict) -> str:
    d = e["default"]
    if d == "unset":
        r = e.get("resolved")
        return f"자동 ({show_text(r).rsplit('/', 1)[-1]})" if r else "자동"
    return show_text(d)


def show_text(t: str) -> str:
    return {"true": "켜짐", "false": "꺼짐", "disabled": "안 씀", "none": "없음", "": "없음"}.get(t, t.strip("[]"))


def parse(e: dict, text: str):
    """입력한 글자를 값으로. 틀리면 ValueError에 이유를 담는다."""
    kind, t = e["kind"].rstrip("?"), text.strip()
    if kind in ("bool", "tribool"):
        low = t.lower()
        if low in ("1", "on", "true", "y", "켜짐", "켜기"):
            return True
        if low in ("0", "off", "false", "n", "꺼짐", "끄기"):
            return False
        raise ValueError("켜기는 1, 끄기는 0으로 입력해 주세요.")
    if kind == "choice":
        c = e["choices"]
        if t.isdigit() and 1 <= int(t) <= len(c):
            return c[int(t) - 1]
        if t in c:
            return t
        raise ValueError(f"1~{len(c)} 중에서 골라 주세요.")
    if kind == "intlist":
        try:
            v = [int(x) for x in t.replace(",", " ").split()]
        except ValueError:
            raise ValueError("숫자를 쉼표로 나눠 입력해 주세요.") from None
        if not v or any(not 0 <= x <= 255 for x in v):
            raise ValueError("0~255 숫자를 하나 이상 입력해 주세요.")
        return v
    if kind in ("int", "float"):
        try:
            v = int(t) if kind == "int" else float(t)
        except ValueError:
            raise ValueError("정수로 입력해 주세요." if kind == "int" else "숫자로 입력해 주세요.") from None
        if isinstance(v, float) and not math.isfinite(v):
            raise ValueError("숫자로 입력해 주세요.")
        lo, hi = e.get("min"), e.get("max")
        if (lo is not None and (v < lo or (e.get("min_open") and v == lo))) or \
           (hi is not None and (v > hi or (e.get("max_open") and v == hi))):
            raise ValueError(f"가능한 범위: {limits(e)}")
        return v
    if t in ("", "-") and e["key"].startswith("pad."):
        return ""                                # 버튼에 동작 없음
    if not t:
        raise ValueError("빈 값은 넣을 수 없습니다.")
    return t


def far_off(e: dict, v) -> bool:
    """원본 검사기는 통과하지만 자릿수를 잘못 친 것 같은 값."""
    if isinstance(v, (bool, str, list)):
        return False
    try:
        d = float(e["default"] if e["default"] != "unset" else e.get("resolved", ""))
    except ValueError:
        return False
    return d != 0 and v != 0 and not 0.2 <= v / d <= 5


def limits(e: dict) -> str:
    lo, hi = e.get("min"), e.get("max")
    out = []
    if lo is not None:
        out.append(f"{lo:g}" + (" 초과" if e.get("min_open") else " 이상"))
    if hi is not None:
        out.append(f"{hi:g}" + (" 미만" if e.get("max_open") else " 이하"))
    return ", ".join(out)


def effective(doc, key: str):
    v = get(doc, key)
    if v is not None:
        return v
    d = KEYS[key]["default"]
    return None if d == "unset" else parse(KEYS[key], d.strip("[]"))


def problems(doc) -> list[str]:
    """여러 값이 서로 맞아야 하는 규칙과, 직접 고친 파일의 잘못된 값."""
    out = []
    for k, v in changed(doc).items():
        e = KEYS[k]
        if e["kind"] in LOCKED:
            continue
        try:
            if e["kind"].startswith("float") and isinstance(v, int) and not isinstance(v, bool):
                v = float(v)
            text = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
            if type(parse(e, text)) is not type(v):
                raise ValueError("값의 종류가 다릅니다.")
        except ValueError as err:
            out.append(f"{k} = {v}: {err}")
    if out:
        return out
    for k, e in KEYS.items():
        if "le" in e:
            a, b = effective(doc, k), effective(doc, e["le"])
            if a > b or (k.startswith("pickup") and a == b):
                out.append(f"{e['ko']}({a})이 {KEYS[e['le']]['ko']}({b})보다 커서 맞지 않습니다.")
    if effective(doc, "netpad.enabled"):
        stale, dead, gone = (effective(doc, k) for k in ("netpad.stale_ms", "safety.deadman_ms", "netpad.timeout_ms"))
        if not 0 < stale < dead:
            out.append(f"네트워크 조종: 신호 없음 시간({stale})은 0보다 크고 조종 끊김 시간({dead})보다 작아야 합니다.")
        if gone < stale:
            out.append(f"네트워크 조종: 연결 끊김 시간({gone})은 신호 없음 시간({stale}) 이상이어야 합니다.")
    return out


def save(doc, path: Path = FILE) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8", newline="\n")


# ── 화면 ─────────────────────────────────────────────────────────────────────

def edit(key: str) -> None:
    e, doc = KEYS[key], load()
    now = get(doc, key)
    ui.title(e["ko"])
    print(f"  이름: {key}")
    print(f"  지금: {show(now) if now is not None else default_text(e) + ' (기본값)'}")
    print(f"  기본: {default_text(e)}")
    if e["kind"] in LOCKED:
        print("\n  이 항목은 로봇에서 전용 명령으로만 바꿉니다.")
        return
    if key in WARN:
        print(ui.c(f"  주의: {WARN[key]}", "yellow"))
    if limits(e):
        print(f"  범위: {limits(e)}")
    kind = e["kind"].rstrip("?")
    if kind == "choice":
        for n, x in enumerate(e["choices"], 1):
            print(f"    {n}  {x}")
    if key.startswith("pad."):
        print("  동작 이름을 입력하세요. 예: sit_toggle, ground_pick, kick_left. 버튼을 비우려면 -")
    hint = {"bool": "1 = 켜기, 0 = 끄기", "tribool": "1 = 켜기, 0 = 끄기", "choice": "번호"}.get(kind, "새 값")
    while True:
        text = ui.ask(f"\n{hint} (기본값으로 되돌리기는 r, 엔터 = 취소)")
        try:
            v = None if text.lower() in ("r", "ㄱ") else parse(e, text)
        except ValueError as err:
            print(f"  {err}")
            continue
        if v is not None and e["default"] != "unset" and v == parse(e, e["default"].strip("[]")):
            v = None                              # 기본값과 같으면 파일에 남기지 않는다
        if v is not None and far_off(e, v) and not ui.yes(f"  기본값({default_text(e)})과 많이 다릅니다. {show(v)}(으)로 넣을까요?"):
            continue
        put(doc, key, v)
        wrong = problems(doc)
        if wrong:
            print("  저장하지 않았습니다. " + wrong[0])
            put(doc, key, now)
            continue
        save(doc)
        ui.ok(f"저장했습니다: {e['ko']} = {show(v) if v is not None else default_text(e) + ' (기본값)'}")
        return


WARN = {
    "board.version": "보드가 다르면 업데이트를 못 받을 수 있습니다. Radxa Zero 3W는 zero3입니다.",
    "policy.head_lowpass": "정책을 학습할 때 쓴 값과 같아야 합니다.",
    "policy.legs_lowpass": "정책을 학습할 때 쓴 값과 같아야 합니다.",
    "policy.action_scale": "크게 바꾸면 넘어질 수 있습니다.",
    "policy.gain": "크게 바꾸면 넘어지거나 모터가 뜨거워집니다.",
    "control.hz": "정책은 50 Hz로 학습했습니다. 바꾸면 걷지 못합니다.",
    "safety.deadman_ms": "길게 하면 조종이 끊겨도 로봇이 계속 걷습니다.",
    "safety.battery_empty_shutdown": "끄면 배터리가 과방전으로 상할 수 있습니다.",
}


def browse(name, keys: list[str]) -> None:
    """목록을 보여 주고 번호를 고르면 바꾼다. name·keys는 매번 새로 그린다."""
    page, size = 0, 20
    while True:
        doc = load()
        ui.clear()
        ui.title(name)
        part = keys[page * size:(page + 1) * size]
        rows = []
        for n, k in enumerate(part, page * size + 1):
            e, v = KEYS[k], get(doc, k)
            rows.append([n, e["ko"], ui.c(show(v), "yellow") if v is not None else default_text(e),
                         ui.c("바꿈", "yellow") if v is not None else ""])
        ui.table(["번호", "항목", "값", ""], rows, (0,))
        pages = math.ceil(len(keys) / size)
        more = f" · 다음 쪽 n ({page + 1}/{pages})" if pages > 1 else ""
        try:
            text = ui.ask(f"\n바꿀 번호{more} · 엔터 = 이전으로")
        except ui.Back:
            return
        if text.lower() in ("n", "ㅜ"):
            page = (page + 1) % pages
        elif text.isdigit() and 1 <= int(text) <= len(keys):
            ui.run(lambda k=keys[int(text) - 1]: edit(k))


def in_sections(sections: list[str]) -> list[str]:
    return [k for s in sections for k in KEYS if k.split(".")[0] == s]


def search() -> None:
    word = ui.ask("찾을 말 (예: 속도, 볼륨, 배터리, gain)").lower()
    keys = [k for k, e in KEYS.items() if word in (k + " " + e["ko"] + " " + e["doc"]).lower()]
    if not keys:
        print("찾는 항목이 없습니다.")
        return
    browse(f"'{word}' 찾은 결과 {len(keys)}개", keys)


def show_changed() -> None:
    doc = load()
    mine = changed(doc)
    ui.title("기본값에서 바꾼 설정")
    if not mine:
        print("바꾼 설정이 없습니다. 모두 기본값입니다.")
        return
    ui.table(["항목", "내 값", "기본값", "이름"],
             [[KEYS[k]["ko"], show(v), default_text(KEYS[k]), k] for k, v in mine.items()])
    for p in problems(doc):
        ui.bad(p)
    if ui.yes("\n모두 기본값으로 되돌릴까요?"):
        for k in mine:
            if KEYS[k]["kind"] not in LOCKED:
                put(doc, k, None)
        save(doc)
        ui.ok("모두 기본값으로 되돌렸습니다.")


def menu() -> None:
    items = [("s", "찾기", search), ("c", "바꾼 설정만 보기 · 모두 되돌리기", show_changed),
             ("m", "자주 쓰는 켜기·끄기", lambda: browse("자주 쓰는 켜기·끄기", [k for k, e in KEYS.items() if e["feature"]])),
             ("", "종류별로 보기", None)]
    for n, (name, sections) in enumerate(GROUPS, 1):
        keys = in_sections(sections)
        items.append((str(n), f"{name} ({len(keys)})", lambda a=name, b=keys: browse(a, b)))

    def header():
        n = len(changed(load()))
        print(f" 전체 {len(KEYS)}개 · 바꾼 것 {n}개 · 저장 위치 settings\\robotd.toml")
        print(" 바꾼 값은 '로봇 보드 연결 > 설정 보내기'를 해야 로봇에 적용됩니다.")
    ui.menu("마이크로덕 설정값", items, header)
