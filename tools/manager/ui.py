"""화면 출력과 입력. 한글 폭을 맞춘 표, 번호 고르기, 확인 질문, 기록 파일."""
from __future__ import annotations

import datetime as dt
import os
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOGS = ROOT / "logs"

_COLOR = {"red": 91, "green": 92, "yellow": 93, "blue": 94, "cyan": 96, "gray": 90, "bold": 1}
_use_color = sys.stdout.isatty()


class Back(Exception):
    """입력 중 빈 줄·Q·Ctrl+C: 이전 메뉴로."""


def init_console() -> None:
    """한글·색이 깨지지 않게 한다. 새 Windows 터미널과 예전 콘솔 둘 다."""
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if os.name == "nt" and _use_color:
        os.system("")  # ANSI 색 켜기


def c(text, color: str) -> str:
    return f"\x1b[{_COLOR[color]}m{text}\x1b[0m" if _use_color else str(text)


def width(text: str) -> int:
    n, i = 0, 0
    while i < len(text):
        if text[i] == "\x1b":                       # 색 코드는 폭 0
            i = text.index("m", i) + 1
            continue
        n += 2 if unicodedata.east_asian_width(text[i]) in "WF" else 1
        i += 1
    return n


def pad(text, w: int, right: bool = False) -> str:
    text = str(text)
    space = " " * max(0, w - width(text))
    return space + text if right else text + space


def clear() -> None:
    if _use_color:
        os.system("cls" if os.name == "nt" else "clear")


def title(text: str) -> None:
    print()
    print(c("=" * 72, "blue"))
    print(" " + c(text, "bold"))
    print(c("=" * 72, "blue"))


def ok(text: str) -> None:
    print(c("[정상] ", "green") + text)
    log("OK " + text)


def warn(text: str) -> None:
    print(c("[주의] ", "yellow") + text)
    log("WARN " + text)


def bad(text: str) -> None:
    print(c("[문제] ", "red") + text)
    log("ERROR " + text)


def info(text: str) -> None:
    print("       " + text)


def table(headers: list[str], rows: list[list], right: tuple[int, ...] = ()) -> None:
    widths = [max([width(h)] + [width(str(r[i])) for r in rows]) for i, h in enumerate(headers)]
    print(c("  ".join(pad(h, w, i in right) for i, (h, w) in enumerate(zip(headers, widths))), "gray"))
    for r in rows:
        print("  ".join(pad(v, w, i in right) for i, (v, w) in enumerate(zip(r, widths))).rstrip())


def ask(prompt: str, default: str | None = None) -> str:
    """한 줄 입력. 빈 줄이면 기본값, 기본값이 없으면 이전 메뉴로."""
    hint = f" [{default}]" if default not in (None, "") else ""
    try:
        text = input(f"{prompt}{hint}: ").strip().lstrip("\ufeff")
    except (EOFError, KeyboardInterrupt):
        print()
        raise Back from None
    if text.lower() in ("q", "ㅂ"):
        raise Back
    if not text:
        if default is None:
            raise Back
        return default
    return text


def ask_int(prompt: str, lo: int | None = None, hi: int | None = None, default: int | None = None) -> int:
    while True:
        text = ask(prompt, None if default is None else str(default))
        try:
            v = int(text)
        except ValueError:
            print("  숫자로 입력해 주세요. (엔터 = 이전으로)")
            continue
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            print(f"  {lo} ~ {hi} 사이로 입력해 주세요.")
            continue
        return v


def ask_float(prompt: str, lo: float, hi: float) -> float:
    while True:
        text = ask(prompt)
        try:
            v = float(text)
        except ValueError:
            print("  숫자로 입력해 주세요. (엔터 = 이전으로)")
            continue
        if not lo <= v <= hi:
            print(f"  {lo:g} ~ {hi:g} 사이로 입력해 주세요.")
            continue
        return v


def yes(question: str) -> bool:
    """되돌리기 어렵거나 로봇이 움직이는 일 앞에서 묻는다. 엔터는 '아니오'."""
    try:
        text = input(f"{question} (y = 예, 엔터 = 아니오): ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    log(f"CONFIRM {question} -> {text!r}")
    return text in ("y", "yes", "ㅛ", "예", "네")


def pause() -> None:
    try:
        input(c("\n엔터를 누르면 메뉴로 돌아갑니다. ", "gray"))
    except (EOFError, KeyboardInterrupt):
        print()


def menu(name: str, items: list[tuple[str, str, object]], header=None) -> None:
    """번호 메뉴. 항목 = (번호, 이름, 함수). 함수가 None이면 구분 제목."""
    while True:
        clear()
        title(name)
        if header:
            header()
            print()
        for key, label, fn in items:
            print(f"\n {c(label, 'cyan')}" if fn is None else f"  {pad(key, 3, True)}  {label}")
        print(f"\n  {pad('Q', 3, True)}  이전으로")
        try:
            sel = ask("\n번호").lower()
        except Back:
            return
        fn = next((f for k, _, f in items if f and k.lower() == sel), None)
        if fn is None:
            continue
        run(fn)


def run(fn, stop: bool = True) -> None:
    """메뉴 항목 하나를 실행한다. 어떤 오류가 나도 프로그램은 꺼지지 않는다."""
    print()
    log(f"RUN {getattr(fn, '__name__', fn)}")
    try:
        fn()
    except Back:
        return
    except KeyboardInterrupt:
        print("\n멈췄습니다.")
    except Exception as e:  # noqa: BLE001 - 메뉴가 닫히면 사용자는 오류 문구도 못 본다
        import traceback
        bad(f"{e}")
        log(traceback.format_exc())
        info(f"자세한 기록: {log_path()}")
        stop = True
    if stop:
        pause()


def log_path() -> Path:
    return LOGS / f"manager_{dt.date.today():%Y%m%d}.log"


def log(text: str) -> None:
    try:
        LOGS.mkdir(exist_ok=True)
        with log_path().open("a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%H:%M:%S} {text.rstrip()}\n")
    except OSError:
        pass
