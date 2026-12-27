"""출력판(v1.1) 공통 설계 변경 — STEP 솔리드에 바로 적용 (CadQuery/OCC).

    python tools/design/print_dfam.py <원본 버전 폴더> <출력판 폴더> <orient.json> [부품 ...]

부품마다 출력 방향(orient.json: {part: {"R": 3x3, ...}}, 부품 좌표 → 출력 좌표, 출력 Z 위)을 기준으로:
  1. 눈물방울 구멍: 출력 방향에서 가로로 누운 원통 구멍(Ø1.5–8)의 윗부분을 45° 지붕으로 (서포트 없이 뽑힘).
     구멍 지름·위치·아랫부분(나사·핀이 닿는 면)은 그대로. 지붕 끝이 바깥으로 뚫리면 그 구멍은 건너뜀.
  2. 바닥 모따기: 첫 층에 닿는 날카로운 모서리 0.4 × 45° (코끼리 발·모서리 들뜸 방지). 실패한 모서리는 건너뜀.
  3. 부품별 추가 변경: dfam_parts.py 의 함수 (있으면).
결과: <출력판 폴더>/parts/<part>/<part>.step·.stl (부품 좌표, v1.0 과 같은 원점 → 어셈블리 그대로),
      hardware/printing_3d/stl/<part>.stl (출력 방향으로 돌려 바닥 Z=0), <출력판 폴더>/verify/dfam_log.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN

PRINT_STL = Path(__file__).resolve().parents[2] / "hardware/printing_3d/stl"
EF_CHAMFER = 0.4


def tvol(shape, tol=0.02):
    """부피: 메시로 쪼개서 잰다 (OCC 적분은 로프트·스플라인 면에서 크게 틀림 — 셸 부품에서 절반으로 나옴)."""
    vs, ts = shape.tessellate(tol, 0.2)
    v = np.array([x.toTuple() for x in vs]); t = np.array(ts)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def inside(solid, p, tol=1e-4):
    c = BRepClass3d_SolidClassifier(solid.wrapped, gp_Pnt(*map(float, p)), tol)
    return c.State() == TopAbs_IN


def to_print(R, v):
    return np.asarray(R) @ np.asarray(v, float)


def teardrops(solid, R, log):
    """출력 좌표에서 가로 원통 구멍 → 45° 지붕."""
    Rm = np.asarray(R, float)
    up_part = Rm.T @ np.array([0, 0, 1.0])               # 출력 +Z 를 부품 좌표로
    cuts = []
    for f in solid.Faces():
        if f.geomType() != "CYLINDER":
            continue
        cyl = f._geomAdaptor().Cylinder()
        r = cyl.Radius()
        if not (0.75 <= r <= 4.0):
            continue
        ax = cyl.Axis(); d = np.array([ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()])
        o = np.array([ax.Location().X(), ax.Location().Y(), ax.Location().Z()])
        if abs(np.dot(d, up_part)) > 0.15:                 # 출력에서 세로 구멍 → 그대로
            continue
        u = up_part - np.dot(up_part, d) * d; u /= np.linalg.norm(u)
        s = np.cross(d, u)
        # 축 방향 범위 (면 꼭짓점 투영)
        bb = f.BoundingBox()
        corners = np.array([[x, y, z] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)])
        t = (corners - o) @ d
        t0, t1 = t.min(), t.max()
        if t1 - t0 < 0.3:
            continue
        # 구멍(오목)인지, 그리고 맨 위 점이 이 면에 있는지: 위쪽 점이 솔리드 밖(구멍 속)이고 r 바깥 위쪽은 솔리드 안
        mid = o + d * (t0 + t1) / 2
        top_in_hole = mid + u * (r * 0.5)
        above = mid + u * (r + 0.15)
        if inside(solid, top_in_hole) or not inside(solid, above):
            continue
        # 지붕 꼭짓점이 솔리드 안에 있어야 (바깥으로 뚫리지 않게), 축 방향 여러 곳 확인
        apex_h = r * math.sqrt(2)
        ok = True
        for tt in np.linspace(t0 + 0.1, t1 - 0.1, 5):
            p = o + d * tt
            if not inside(solid, p + u * (apex_h + 0.6)) or not inside(solid, p + u * r * 1.05 + s * r * 0.75):
                ok = False; break
        if not ok:
            log["teardrop_skip"] += 1
            continue
        c45 = math.cos(math.radians(45))
        pts2 = [(r * c45, r * c45), (0, apex_h), (-r * c45, r * c45), (0, 0)]   # (s, u)
        base = o + d * (t0 - 0.01)
        plane = cq.Plane(origin=tuple(base), xDir=tuple(s), normal=tuple(d))
        wedge = cq.Workplane(plane).polyline(pts2).close().extrude(t1 - t0 + 0.02).val()
        cuts.append((wedge, r))
    for wedge, r in cuts:                                # 하나씩 깎고, 부피가 이상하거나 솔리드가 깨지면 되돌림
        try:
            v0 = tvol(solid)
            new = solid.cut(wedge)
            new = new if new.ShapeType() == "Solid" else (new.Solids()[0] if len(new.Solids()) == 1 else None)
            if new is None or not new.isValid():
                raise ValueError("invalid")
            dv = v0 - tvol(new)
            if not (-0.5 <= dv <= wedge.Volume() * 1.05 + 0.5):
                raise ValueError(f"dv {dv}")
            solid = new
            log["teardrop"] += 1
            log["teardrop_d"].append(round(2 * r, 2))
        except Exception:
            log["teardrop_skip"] += 1
    return solid


def ok_change(old, new, edges):
    """모따기 결과 확인: 솔리드 유효, 깎인 부피가 모따기 삼각 단면 × 모서리 길이 의 2배 이하."""
    if not new.isValid() or len(new.Solids()) != 1:
        return False
    L = sum(e.Length() for e in edges)
    dv = tvol(old) - tvol(new)
    return -0.5 <= dv <= 2.0 * 0.5 * EF_CHAMFER ** 2 * L + 0.5


def bed_chamfer(solid, R, log):
    """첫 층 모서리 0.4 × 45°. 출력 좌표에서 맨 아래 평면에 놓인 직선·원 모서리, 이웃 면이 거의 세워진 것만."""
    Rm = np.asarray(R, float)
    T = np.eye(4); T[:3, :3] = Rm
    pts = np.array([v.toTuple() for v in solid.Vertices()])
    zmin = (pts @ Rm.T)[:, 2].min()
    edges = []
    for e in solid.Edges():
        a = np.array(e.startPoint().toTuple()); b = np.array(e.endPoint().toTuple()); m = np.array(e.positionAt(0.5).toTuple())
        if max(abs(to_print(Rm, q)[2] - zmin) for q in (a, b, m)) > 0.02:
            continue
        edges.append(e)
    if not edges:
        return solid
    # 바닥 면과 옆면 사이 각이 60° 이상 (세워진 벽)인 모서리만 — 둥근 아래 모서리(필렛)는 이미 경사라 제외
    good = []
    for e in edges:
        faces = [f for f in solid.Faces() if any(e.isSame(x) for x in f.Edges())]
        side = [f for f in faces if abs(to_print(Rm, f.normalAt(e.positionAt(0.5)).toTuple())[2]) < 0.5]
        if side:
            good.append(e)
    done = 0
    shape = solid
    # 한 번에, 실패하면 하나씩
    try:
        mk = BRepFilletAPI_MakeChamfer(shape.wrapped)
        for e in good:
            mk.Add(EF_CHAMFER, e.wrapped)
        mk.Build()
        if mk.IsDone():
            new = cq.Shape.cast(mk.Shape())
            new = cq.Solid(new.wrapped) if new.ShapeType() == "Solid" else new.Solids()[0]
            if ok_change(solid, new, good):
                log["bed_chamfer"] = len(good)
                return new
    except Exception:
        pass
    for e in good:
        try:
            mk = BRepFilletAPI_MakeChamfer(shape.wrapped)
            ee = [x for x in shape.Edges() if x.isSame(e)] or [x for x in shape.Edges()
                                                              if np.allclose(x.positionAt(0.5).toTuple(), e.positionAt(0.5).toTuple(), atol=1e-4)]
            if not ee:
                continue
            mk.Add(EF_CHAMFER, ee[0].wrapped); mk.Build()
            if mk.IsDone():
                new = cq.Shape.cast(mk.Shape())
                new = new.Solids()[0] if new.ShapeType() != "Solid" else cq.Solid(new.wrapped)
                if ok_change(shape, new, [e]):
                    shape = new; done += 1
        except Exception:
            continue
    log["bed_chamfer"] = done
    log["bed_chamfer_fail"] = len(good) - done
    return shape


def export(solid, R, part, out_dir):
    """STEP + 닫힌 STL (부품 좌표) + 출력 방향 STL. 메시가 열리면 허용오차를 바꿔 보고, 그래도 안 되면 작은 수리(편차 0.05 mm 이하)만 씀."""
    import trimesh
    from OCP.BRepTools import BRepTools
    pd = out_dir / "parts" / part; pd.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(solid, str(pd / f"{part}.step"))
    best = None
    for tol, ang in [(0.01, 0.1), (0.005, 0.05), (0.02, 0.2), (0.003, 0.05)]:
        BRepTools.Clean_s(solid.wrapped)                   # 남은 메시 지움 → 면 이음새가 맞는 새 메시
        cq.exporters.export(solid, str(pd / f"{part}.stl"), tolerance=tol, angularTolerance=ang)
        m = trimesh.load(pd / f"{part}.stl", force="mesh")
        m.merge_vertices(digits_vertex=5); m.update_faces(m.nondegenerate_faces()); m.remove_unreferenced_vertices()
        _, c = np.unique(m.edges_sorted, axis=0, return_counts=True); bad = int((c != 2).sum())
        if best is None or bad < best[0]:
            best = (bad, m)
        if bad == 0:
            break
    m = best[1]
    if best[0]:
        try:
            import pymeshfix
            f = pymeshfix.MeshFix(np.asarray(m.vertices), np.asarray(m.faces)); f.repair()
            m2 = trimesh.Trimesh(f.points, f.faces)
            pts = trimesh.sample.sample_surface(m, 30000, seed=1)[0]
            if m2.is_watertight and np.abs(trimesh.proximity.signed_distance(m2, pts)).max() < 0.05:
                m = m2
        except ImportError:
            pass
    m.export(pd / f"{part}.stl")
    T = np.eye(4); T[:3, :3] = np.asarray(R, float); m = m.copy(); m.apply_transform(T)
    m.apply_translation([-m.bounds[0][0], -m.bounds[0][1], -m.bounds[0][2]])
    PRINT_STL.mkdir(parents=True, exist_ok=True)
    m.export(PRINT_STL / f"{part}.stl")


def main():
    src, dst, orient_p = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    orient = json.loads(orient_p.read_text(encoding="utf-8"))
    parts = sys.argv[4:] or sorted(orient)
    sys.path.insert(0, str(Path(__file__).parent))
    try:
        import dfam_parts
    except ImportError:
        dfam_parts = None
    logp = dst / "verify" / "dfam_log.json"
    logs = json.loads(logp.read_text(encoding="utf-8")) if logp.exists() else {}
    for part in parts:
        R = orient[part]["R"]
        solid = cq.importers.importStep(str(src / "parts" / part / f"{part}.step")).val()
        if solid.ShapeType() != "Solid":
            solid = solid.Solids()[0]
        v0 = tvol(solid)
        log = dict(teardrop=0, teardrop_skip=0, teardrop_d=[], bed_chamfer=0, custom=[])
        if dfam_parts and hasattr(dfam_parts, part):
            solid = getattr(dfam_parts, part)(solid, R, log)
        if orient[part].get("teardrop", True):
            solid = teardrops(solid, R, log)
        if orient[part].get("chamfer", True):
            solid = bed_chamfer(solid, R, log)
        log["volume_v10"] = round(v0, 1); log["volume"] = round(tvol(solid), 1); log["valid"] = solid.isValid()
        export(solid, R, part, dst)
        logs[part] = log
        print(part, {k: v for k, v in log.items() if k != "teardrop_d"}, flush=True)
        (dst / "verify").mkdir(parents=True, exist_ok=True)
        logp.write_text(json.dumps(logs, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
