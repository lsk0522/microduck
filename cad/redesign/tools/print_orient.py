"""출력 부품 출력성 검사: 놓는 방향 후보마다 바닥 접촉 면적·서포트가 필요한 아래 향 면적·높이.

    python cad/redesign/tools/print_orient.py <버전 폴더> [out.json]
    예) python cad/redesign/tools/print_orient.py cad/redesign/dynamixel/v1.0

후보 방향 = 볼록 껍질의 큰 평면 법선(아래로) + 축 6방향. 각 방향에서
  - 바닥 면적: 가장 낮은 높이(+0.05 mm) 에 있는 아래 향 면
  - 서포트 면적: 바닥이 아닌데 아래를 보는 면 중 수평에서 45° 보다 눕은 면 (브리지 구분 없이 보수적으로)
  - 높이
가장 좋은 방향 = 서포트 면적 + 4×(150 − 바닥 면적, 0 이상) + 2×높이 최소. 부품 목록은 BOM(출력 경질·연질).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import trimesh

OVERHANG_DEG = 45.0


def rot_to_down(n):
    """법선 n 을 −Z 로 돌리는 회전."""
    n = n / np.linalg.norm(n)
    return trimesh.geometry.align_vectors(n, np.array([0.0, 0.0, -1.0]))


def evaluate(mesh, R):
    m = mesh.copy(); m.apply_transform(R)
    z0 = m.bounds[0][2]
    nz = m.face_normals[:, 2]
    fz = m.triangles_center[:, 2]
    area = m.area_faces
    bed = (nz < -0.99) & (fz < z0 + 0.05)
    down = nz < -np.cos(np.radians(90 - OVERHANG_DEG))   # 수평에서 45° 보다 눕은 아래 면
    sup = down & ~bed & (fz > z0 + 0.3)
    return dict(bed=float(area[bed].sum()), support=float(area[sup].sum()),
                height=float(m.extents[2]), footprint=[float(m.extents[0]), float(m.extents[1])])


def candidates(mesh, k=8):
    hull = mesh.convex_hull
    # 같은 법선의 면을 묶어 큰 평면 순서
    groups = {}
    for n, a in zip(np.round(hull.face_normals, 2), hull.area_faces):
        groups[tuple(n)] = groups.get(tuple(n), 0) + a
    big = [np.array(n) for n, _ in sorted(groups.items(), key=lambda kv: -kv[1])[:k]]
    axes = [np.array(v, float) for v in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1])]
    out = []
    for n in big + axes:
        if all(np.dot(n, o) < 0.999 for o in out):
            out.append(n)
    return out


def main():
    vdir = Path(sys.argv[1])
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else vdir / "verify" / "print_orient.json"
    rows = list(csv.DictReader(open(vdir / "BOM_dynamixel_v1.0.csv", encoding="utf-8-sig")))
    res = {}
    for r in rows:
        if not r["분류"].startswith("출력"):
            continue
        part = r["부품명"]
        mesh = trimesh.load(vdir / "parts" / part / f"{part}.stl", force="mesh")
        total_down = float(mesh.area_faces[mesh.face_normals[:, 2] < -0.7].sum())
        evs = []
        for n in candidates(mesh):
            R = rot_to_down(n)
            e = evaluate(mesh, R); e["normal"] = [round(float(v), 3) for v in n]
            evs.append(e)
        for e in evs:   # 서포트 + 바닥이 좁으면 벌점(넘어짐·브림) + 높이(시간·흔들림)
            e["cost"] = e["support"] + 4 * max(0.0, 150 - e["bed"]) + 2 * e["height"]
        evs.sort(key=lambda e: e["cost"])
        best = evs[0]
        res[part] = dict(kind=r["분류"], qty=int(r["수량"]), material=r["재질·규격"], volume_cm3=float(r["부피 cm³"]),
                         area_mm2=float(mesh.area), best=best, ratio=best["support"] / mesh.area,
                         candidates=evs[:4], total_down=total_down)
        print(f"{part:22s} 서포트 {best['support']:7.0f} mm² ({100 * best['support'] / mesh.area:4.1f} %)  "
              f"바닥 {best['bed']:6.0f} mm²  높이 {best['height']:5.1f}  법선 {best['normal']}  "
              f"| 2위 {evs[1]['support']:.0f}/{evs[1]['bed']:.0f}/{evs[1]['height']:.0f} {evs[1]['normal']}")
    out_path.parent.mkdir(exist_ok=True)
    json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("→", out_path)


if __name__ == "__main__":
    main()
