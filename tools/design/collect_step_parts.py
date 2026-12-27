"""hardware/design/step_files/parts/ 를 최신 버전의 부품 STEP과 똑같이 맞춘다.

  uv run python tools/design/collect_step_parts.py           복사 (바뀐 파일만)
  uv run python tools/design/collect_step_parts.py --check   비교만, 다르면 종료 코드 1

원본은 hardware/design/dynamixel/<버전>/parts/<부품>/<부품>.step 이고, 여기는 한 폴더에 모은 복사본이다.
설계가 바뀌면 다시 실행하고 함께 커밋한다. 원본에서 없어진 부품은 복사본도 지운다.
"""
import argparse
import filecmp
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DXL = ROOT / "hardware/design/dynamixel"
OUT = ROOT / "hardware/design/step_files/parts"


def newest_version() -> Path:
    """출력용 부품이 들어 있는 가장 높은 버전 폴더."""
    found = [d for d in DXL.iterdir() if re.fullmatch(r"v\d+(\.\d+)*", d.name) and any(d.glob("parts/*/*.step"))]
    if not found:
        sys.exit(f"[x] no part STEP files in {DXL}")
    return max(found, key=lambda d: [int(n) for n in d.name[1:].split(".")])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare only")
    check = ap.parse_args().check

    ver = newest_version()
    files = {OUT / src.name: src for src in sorted(ver.glob("parts/*/*.step"))}
    changed = [d for d, s in files.items() if not d.is_file() or not filecmp.cmp(s, d, shallow=False)]
    extra = sorted(set(OUT.glob("*.step")) - files.keys())
    for dst in changed:
        print("differs " if check else "copied  ", dst.relative_to(ROOT))
        if not check:
            OUT.mkdir(parents=True, exist_ok=True)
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
