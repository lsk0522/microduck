"""ready_to_use/ 를 cad·docs 의 원본과 똑같이 맞춘다.

  uv run python cad/tools/collect_ready_files.py           복사 (바뀐 파일만)
  uv run python cad/tools/collect_ready_files.py --check   비교만, 다르면 종료 코드 1

출력·가공·조립에 바로 쓰는 파일만 종류별 폴더에 모은다. 설계가 바뀌면 다시 실행하고 함께 커밋한다.
원본에서 없어진 파일은 여기서도 지운다. fusion_f3d/ 와 README.md 는 건드리지 않는다.
"""
import argparse
import filecmp
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "ready_to_use"
DXL = ROOT / "cad/redesign/dynamixel"


def newest_version() -> Path:
    """print·parts·assembly 가 모두 있는 가장 높은 버전 폴더."""
    found = [
        d
        for d in DXL.iterdir()
        if re.fullmatch(r"v\d+(\.\d+)*", d.name)
        and any(d.glob("print/*.stl"))
        and any(d.glob("parts/*/*.step"))
        and any(d.glob("assembly/*.step"))
    ]
    if not found:
        sys.exit(f"[x] print/parts/assembly not found in {DXL}")
    return max(found, key=lambda d: [int(n) for n in d.name[1:].split(".")])


def plan(ver: Path) -> dict[Path, Path]:
    """복사본 경로 -> 원본 경로."""
    rules = [
        (ver, "print/*.stl", "print_stl"),
        (ver, "parts/*/*.step", "parts_step"),
        (ver, "assembly/*.step", "assembly_step"),
        (DXL / "cnc", "*.step", "cnc_plates/step"),
        (DXL / "cnc", "*.dxf", "cnc_plates/dxf"),
        (DXL / "cnc", "*.pdf", "cnc_plates/drawings_pdf"),
        (ROOT / "docs/assembly", "*.pdf", "assembly_guide"),
    ]
    files: dict[Path, Path] = {}
    for base, pattern, folder in rules:
        sources = sorted(base.glob(pattern))
        if not sources:
            sys.exit(f"[x] no files: {base / pattern}")
        for src in sources:
            dst = OUT / folder / src.name
            if dst in files:
                sys.exit(f"[x] same file name twice: {files[dst]} / {src}")
            files[dst] = src
    return files


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare only")
    check = ap.parse_args().check

    ver = newest_version()
    files = plan(ver)
    folders = {dst.parent for dst in files}
    existing = {p for d in folders if d.is_dir() for p in d.iterdir() if p.is_file()}

    changed = [d for d, s in files.items() if not d.is_file() or not filecmp.cmp(s, d, shallow=False)]
    extra = sorted(existing - files.keys())
    for dst in changed:
        print("differs " if check else "copied  ", dst.relative_to(ROOT))
        if not check:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(files[dst], dst)
    for dst in extra:
        print("extra   " if check else "removed ", dst.relative_to(ROOT))
        if not check:
            dst.unlink()

    print(f"{ver.name}: {len(files)} files, {len(changed)} changed, {len(extra)} extra")
    if check and (changed or extra):
        sys.exit(1)


if __name__ == "__main__":
    main()
