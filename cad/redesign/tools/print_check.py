"""FDM 출력 검사 (0.4 노즐, ABS·PETG): 부품을 출력 방향으로 놓고 층마다 단면을 떠서 본다.

    python cad/redesign/tools/print_check.py <버전 폴더> [부품 ...] [--orient orient.json] [--out out.json]

부품마다:
  support  — 서포트가 필요한 면적 합 (mm², 층마다 더함). 층 i 단면 중 층 i−1 을 0.2 mm(45°) 넓힌 것 밖이면서
             (a) 받친 곳에서 0.8 mm 넘게 내민 처마이고 (b) X·Y 방향으로 양쪽이 받쳐진 10 mm 이하 브리지도 아닌 부분.
             (0.2 mm 격자, 브리지는 X·Y 두 방향만 봐서 조금 보수적)
  islands  — 공중에서 새로 시작하는 섬 (서포트 없이는 못 뽑음) 개수·면적
  bed      — 첫 층 면적, 외곽 날카로운 모서리 수 (휨 시작점), 첫 층 최대 길이
  walls    — 벽 두께: 표면에서 안쪽으로 쏜 광선 길이 (면적 가중) — 0.8 mm(2줄) 미만·1.2 mm(3줄) 미만 비율
  height, layers, volume
방향: orient.json {part: [[3x3 회전]]} (부품 좌표 → 출력 좌표, 출력 Z 위). 없으면 print_orient.json 의 best.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import shapely
import shapely.geometry as sg
import trimesh
from shapely.ops import unary_union

LAYER = 0.2
OVERHANG = LAYER * math.tan(math.radians(45))     # 45° 까지 서포트 없이
BRIDGE = 4.0                                      # 폭 8 mm 이하는 브리지/처마로 뽑힘 (opening 반지름)
ISLAND_MIN = 0.5                                  # mm² 미만 섬은 무시 (메시 잡음)


def layer_polys(mesh, z):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return sg.GeometryCollection()
    try:
        p2, to3 = sec.to_2D(to_2D=np.eye(4))
        polys = p2.polygons_full
    except Exception:
        return sg.GeometryCollection()
    g = unary_union([p.buffer(0) for p in polys if p.area > 1e-4])
    return g


CANTILEVER = 0.8                                  # 한 층에서 바로 내밀어도 되는 처마 (mm)
BOTTOM_BAND = 1.0                                 # 바닥에서 1 mm 안 처마 (둥근 아래 모서리) 는 따로 셈 — 서포트 없이 뽑힘
BRIDGE_MAX = 15.0                                 # 양쪽이 받쳐진 브리지 최대 길이 (mm), 0.4 노즐 ABS·PETG (브리지 팬 켜고)
RES = 0.2
COLLECT = None                                    # 보기용: 서포트가 필요한 점 모으기 (list 로 바꾸면 모음)


def _runs(mask_u, mask_p, axis):
    """axis 방향 앞뒤로 U 안을 따라가 P 에 닿는지, 그 길이. 반환: 양쪽 다 P 에 닿고 길이 ≤ BRIDGE_MAX 인 칸."""
    U = mask_u if axis == 1 else mask_u.T
    Pm = mask_p if axis == 1 else mask_p.T
    h, w = U.shape
    ok = np.zeros_like(U)
    for r in range(h):
        row, prow = U[r], Pm[r]
        if not row.any():
            continue
        idx = np.flatnonzero(np.diff(np.r_[0, row.astype(np.int8), 0]))
        for s0, s1 in zip(idx[::2], idx[1::2]):        # [s0, s1) 연속 구간
            left = s0 > 0 and prow[s0 - 1]
            right = s1 < w and prow[s1]
            if left and right and (s1 - s0) * RES <= BRIDGE_MAX:
                ok[r, s0:s1] = True
    return ok if axis == 1 else ok.T


def unsupported_area(cur, prev):
    P = prev.buffer(OVERHANG, 8)
    U = cur.difference(P)
    if U.is_empty or U.area < 0.05:
        return 0.0, None
    hard = U.difference(P.buffer(CANTILEVER, 8))
    if hard.is_empty or hard.area < 0.05:
        return 0.0, None
    x0, y0, x1, y1 = hard.bounds
    m = BRIDGE_MAX + 1
    xs = np.arange(x0 - m, x1 + m, RES) + RES / 2
    ys = np.arange(y0 - m, y1 + m, RES) + RES / 2
    X, Y = np.meshgrid(xs, ys)
    mu = shapely.contains_xy(U, X, Y)
    mp = shapely.contains_xy(P, X, Y)
    mh = shapely.contains_xy(hard, X, Y)
    ok = _runs(mu, mp, 1) | _runs(mu, mp, 0)
    need = mh & ~ok
    a = need.sum() * RES * RES
    if a < 0.2:
        return 0.0, None
    yy, xx = np.nonzero(need)
    if COLLECT is not None:
        k = max(1, len(xx) // 400)
        COLLECT.append(np.c_[xs[xx[::k]], ys[yy[::k]]])
    return float(a), [float(xs[xx.min()]), float(ys[yy.min()]), float(xs[xx.max()]), float(ys[yy.max()])]


BOTTOM = [0.0]


def support_scan(mesh):
    BOTTOM[0] = 0.0
    z0, z1 = mesh.bounds[0][2], mesh.bounds[1][2]
    zs = np.arange(z0 + LAYER / 2, z1, LAYER)
    prev = None
    need_total, island_n, island_a = 0.0, 0, 0.0
    regions = []
    first = None
    for z in zs:
        cur = layer_polys(mesh, z)
        if cur.is_empty:
            prev = cur
            continue
        if prev is None or prev.is_empty:
            if first is None:
                first = cur
            else:                                       # 빈 층 뒤 공중 시작
                island_n += 1; island_a += cur.area; need_total += cur.area
            prev = cur
            continue
        for part in getattr(cur, "geoms", [cur]):
            if part.area > ISLAND_MIN and not part.intersects(prev.buffer(OVERHANG)):
                island_n += 1; island_a += part.area
        nprev = len(COLLECT) if COLLECT is not None else 0
        a, bb = unsupported_area(cur, prev)
        if COLLECT is not None and len(COLLECT) > nprev:
            COLLECT[-1] = np.c_[COLLECT[-1], np.full(len(COLLECT[-1]), z)]
        if a > 0 and z - z0 < BOTTOM_BAND:
            BOTTOM[0] += a
            if COLLECT is not None and len(COLLECT) > nprev:
                COLLECT.pop()
            a = 0
        if a > 0:
            need_total += a
            regions.append([round(float(z - z0), 2), round(a, 2), [round(v, 1) for v in bb]])
        prev = cur
    return first, need_total, island_n, island_a, regions, len(zs)


def bed_metrics(first):
    if first is None or first.is_empty:
        return dict(area=0, sharp=0, span=0)
    sharp = 0
    for poly in getattr(first, "geoms", [first]):
        ring = np.asarray(poly.exterior.coords)[:-1]
        n = len(ring)
        if n < 3:
            continue
        for i in range(n):
            a, b, c = ring[i - 1], ring[i], ring[(i + 1) % n]
            v1, v2 = a - b, c - b
            l1, l2 = np.linalg.norm(v1), np.linalg.norm(v2)
            if l1 < 0.3 or l2 < 0.3:                # 곡선 위의 짧은 조각은 날카로운 모서리 아님
                continue
            ang = math.degrees(math.acos(np.clip(np.dot(v1, v2) / (l1 * l2), -1, 1)))
            if ang < 100:
                sharp += 1
    mrr = first.minimum_rotated_rectangle
    xs, ys = mrr.exterior.coords.xy
    span = max(math.dist((xs[0], ys[0]), (xs[1], ys[1])), math.dist((xs[1], ys[1]), (xs[2], ys[2])))
    return dict(area=round(first.area, 1), sharp=sharp, span=round(span, 1))


def wall_metrics(mesh, n=6000, seed=1):
    pts, fi = trimesh.sample.sample_surface(mesh, n, seed=seed)
    nrm = mesh.face_normals[fi]
    org = pts - nrm * 1e-3
    loc, idx_ray, _ = mesh.ray.intersects_location(org, -nrm, multiple_hits=False)
    d = np.full(len(pts), np.inf)
    d[idx_ray] = np.linalg.norm(loc - org[idx_ray], axis=1)
    d = d[np.isfinite(d)]
    if len(d) == 0:
        return dict(lt08=0, lt12=0, p2=None)
    return dict(lt08=round(float((d < 0.8).mean() * 100), 2), lt12=round(float((d < 1.2).mean() * 100), 2),
                p2=round(float(np.percentile(d, 2)), 2))


def check(mesh, R):
    m = mesh.copy()
    T = np.eye(4); T[:3, :3] = np.asarray(R)
    m.apply_transform(T)
    m.apply_translation(-m.bounds[0])
    first, need, isl_n, isl_a, regions, nl = support_scan(m)
    regions.sort(key=lambda r: -r[1])
    return dict(support=round(need, 1), bottom_band=round(BOTTOM[0], 1), islands=isl_n, island_area=round(isl_a, 1), bed=bed_metrics(first),
                walls=wall_metrics(m), height=round(float(m.extents[2]), 1), layers=nl,
                volume=round(float(m.volume), 1), regions=regions[:8])


def main():
    args = sys.argv[1:]
    vdir = Path(args.pop(0))
    orient = out = None
    if "--orient" in args:
        i = args.index("--orient"); orient = json.loads(Path(args[i + 1]).read_text(encoding="utf-8")); del args[i:i + 2]
    if "--out" in args:
        i = args.index("--out"); out = Path(args[i + 1]); del args[i:i + 2]
    if orient is None:
        po = json.loads((vdir / "verify" / "print_orient.json").read_text(encoding="utf-8"))
        orient = {}
        for p, r in po.items():
            n = np.array(r["best"]["normal"], float)
            orient[p] = trimesh.geometry.align_vectors(n, [0, 0, -1])[:3, :3].tolist()
    parts = args or sorted(orient)
    res = {}
    for p in parts:
        mesh = trimesh.load(vdir / "parts" / p / f"{p}.stl", force="mesh")
        r = check(mesh, orient[p])
        res[p] = r
        print(f"{p:26s} 서포트 {r['support']:7.1f} mm² 섬 {r['islands']:2d} | 바닥 {r['bed']['area']:7.1f} mm² "
              f"모서리 {r['bed']['sharp']:2d} 길이 {r['bed']['span']:5.1f} | 벽<0.8 {r['walls']['lt08']:5.2f}% "
              f"<1.2 {r['walls']['lt12']:5.2f}% | 높이 {r['height']:5.1f}", flush=True)
    if out:
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()


def search(mesh, k=8):
    """놓는 방향 찾기: 볼록 껍질 큰 평면 + 축 6방향 후보를 층 검사로 비교."""
    hull = mesh.convex_hull
    groups = {}
    for n, a in zip(np.round(hull.face_normals, 2), hull.area_faces):
        groups[tuple(n)] = groups.get(tuple(n), 0) + a
    cand = [np.array(n) for n, _ in sorted(groups.items(), key=lambda kv: -kv[1])[:k]]
    cand += [np.array(v, float) for v in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1])]
    uniq = []
    for n in cand:
        n = n / np.linalg.norm(n)
        if all(np.dot(n, u) < 0.995 for u in uniq):
            uniq.append(n)
    res = []
    for n in uniq:
        R = trimesh.geometry.align_vectors(n, [0, 0, -1])[:3, :3]
        m = mesh.copy(); T = np.eye(4); T[:3, :3] = R; m.apply_transform(T); m.apply_translation(-m.bounds[0])
        first, need, isl_n, isl_a, regions, nl = support_scan(m)
        bed = bed_metrics(first)
        cost = need + 30 * isl_n + 3 * max(0.0, 120 - bed["area"]) + 0.5 * m.extents[2]
        res.append(dict(normal=[round(float(v), 3) for v in n], R=R.tolist(), support=round(need, 1), islands=isl_n,
                        bed=bed, height=round(float(m.extents[2]), 1), cost=round(cost, 1)))
    res.sort(key=lambda r: r["cost"])
    return res

