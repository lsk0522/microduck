"""이 PC에서 하는 일: GitHub 업데이트, 환경 점검, 기존 도구(.bat) 실행."""
from __future__ import annotations

import datetime as dt
import importlib.metadata
import os
import shutil
import subprocess
import sys
import threading
import webbrowser

import ui

RESTART, SETUP = 42, 43              # START_HERE.bat이 알아듣는 종료 번호
REPO = "https://github.com/lsk0522/microduck"
news = {"count": None}               # 새 업데이트 개수 (뒤에서 확인)


def git(*args: str, check: bool = True, timeout: int = 120) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ui.ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout,
                       env=os.environ | {"GIT_TERMINAL_PROMPT": "0"})
    if check and r.returncode:
        raise RuntimeError(f"git {args[0]} 실패: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def files(*args: str) -> set[str]:
    return {f for f in git(*args, "-z").split("\0") if f}


def look_for_news() -> None:
    def work():
        try:
            git("fetch", "--quiet", timeout=30)
            news["count"] = int(git("rev-list", "--count", "HEAD..@{u}"))
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
            pass
    threading.Thread(target=work, daemon=True).start()


def update() -> None:
    ui.title("GitHub 업데이트 받기")
    if not shutil.which("git"):
        raise RuntimeError("git이 없습니다. https://git-scm.com/download/win 에서 설치해 주세요.")
    if not (ui.ROOT / ".git").exists():
        raise RuntimeError("이 폴더는 GitHub에서 받은 폴더가 아닙니다. bat 폴더의 install_microduck_to_desktop.bat으로 다시 설치해 주세요.")
    print("확인하는 중...")
    git("fetch", "--quiet")
    count = int(git("rev-list", "--count", "HEAD..@{u}"))
    news["count"] = count
    if not count:
        ui.ok("이미 최신입니다.")
        return
    print(f"\n새 업데이트 {count}개")
    print(git("log", "--format=  %cs  %s", "-15", "HEAD..@{u}"))
    if int(git("rev-list", "--count", "@{u}..HEAD")):
        raise RuntimeError("이 PC에만 있는 커밋이 있어서 자동으로 합칠 수 없습니다. Claude에게 합쳐 달라고 해 주세요.")
    incoming = files("diff", "--name-only", "HEAD", "@{u}")
    mine = files("diff", "--name-only", "HEAD")
    new = files("ls-files", "--others", "--exclude-standard")
    clash = sorted(incoming & (mine | new))
    if clash:
        ui.warn("이 PC에서 바꾼 파일이 GitHub에서도 바뀌었습니다:")
        for f in clash[:20]:
            ui.info(f)
        print("\nPC에서 바꾼 파일은 local_archive 폴더에 복사해 두고, GitHub 파일로 바꿉니다.")
        if not ui.yes("계속할까요?"):
            return
        keep(clash, mine)
    git("merge", "--ff-only", "--quiet", "@{u}")
    ui.ok("업데이트를 받았습니다. 메뉴를 다시 시작합니다.")
    ui.pause()
    sys.exit(RESTART)


def keep(clash: list[str], tracked: set[str]) -> None:
    box = ui.ROOT / "local_archive" / f"before_update_{dt.datetime.now():%Y%m%d_%H%M%S}"
    for f in clash:
        src = ui.ROOT / f
        if src.is_file():
            (box / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, box / f)
    # 모두 복사한 뒤에만 원래 파일을 건드린다
    for f in clash:
        if f in tracked:
            git("checkout", "HEAD", "--", f)
        else:
            (ui.ROOT / f).unlink()
    ui.ok(f"PC 파일 보관: {box}")


def environment() -> None:
    ui.title("PC 환경 점검")
    problems = 0
    ui.ok(f"Python {sys.version.split()[0]}")
    for name, why in (("uv", "파이썬 환경 관리"), ("git", "업데이트"), ("ssh", "로봇 보드 연결")):
        if shutil.which(name):
            ui.ok(f"{name} ({why})")
        else:
            problems += name != "ssh"
            ui.warn(f"{name} 없음 ({why}에 필요)")
    for name, why in (("dynamixel-sdk", "모터 통신"), ("pyserial", "USB 포트"), ("tomlkit", "설정 파일"),
                      ("mujoco", "3D 모델"), ("openpyxl", "부품표")):
        try:
            ui.ok(f"{name} {importlib.metadata.version(name)} ({why})")
        except importlib.metadata.PackageNotFoundError:
            problems += 1
            ui.bad(f"{name} 없음 ({why})")
    free = shutil.disk_usage(ui.ROOT).free / 1e9
    (ui.ok if free > 5 else ui.warn)(f"남은 디스크 {free:.0f} GB")
    print()
    if problems:
        print("빠진 것이 있습니다.")
    if ui.yes("환경을 다시 설치할까요? 메뉴가 꺼졌다가 설치 후 다시 열립니다."):
        sys.exit(SETUP)


def bat(name: str) -> None:
    path = ui.ROOT / "bat" / name
    if os.name != "nt":
        raise RuntimeError("이 도구는 Windows에서만 실행합니다.")
    subprocess.run(["cmd", "/c", str(path)], cwd=ui.ROOT)
    raise ui.Back                    # .bat이 스스로 멈춰서 기다리므로 한 번 더 묻지 않는다


def tools() -> None:
    # 번호는 예전 START_HERE 메뉴와 같다 (문서에 적힌 번호를 그대로 쓸 수 있게)
    ui.menu("3D 모델·부품표·도면·학습", [
        ("1", "3D 모델 보기 (MuJoCo)", lambda: bat("view_model.bat")),
        ("2", "무게와 모터 힘 계산", lambda: bat("check_torque.bat")),
        ("3", "부품표(BOM) 다시 만들고 Excel로 열기", lambda: bat("build_bom.bat")),
        ("4", "판재 외곽 DXF 다시 뽑기 (주문용은 hardware/cnc_machining)", lambda: bat("plates_dxf.bat")),
        ("5", "관절 위치 뽑기 (Fusion용)", lambda: bat("joint_frames.bat")),
        ("6", "모델 그림 저장", lambda: bat("render_images.bat")),
        ("8", "참고 저장소 받기", lambda: bat("get_reference_repos.bat")),
        ("9", "걷기 정책 시뮬레이션 (시험 기능)", lambda: bat("policy_sim.bat")),
        ("10", "걷기 학습 (Linux/WSL2)", lambda: bat("train_walk.bat")),
        ("11", "조립 가이드 PDF 다시 만들기", lambda: bat("assembly_guide.bat")),
        ("12", "부품 STEP 한 폴더로 모으기", lambda: bat("collect_files.bat")),
    ])


def open_guide() -> None:
    path = ui.ROOT / "hardware/assembly/Microduck_Assembly_Guide.pdf"
    os.startfile(path) if os.name == "nt" else print(path)


def open_folder() -> None:
    os.startfile(ui.ROOT) if os.name == "nt" else print(ui.ROOT)


def open_github() -> None:
    webbrowser.open(REPO)
