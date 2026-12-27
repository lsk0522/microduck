"""얇은 벽 보강: 두께 < 1.2 mm 인 벽을 숨은 쪽(조립 안쪽) 면에서 키워 1.2 mm 로 (FDM 0.4 노즐 3줄, 잘 안 부러지게).

python print_thicken.py <repo> <v1.1 dir> [parts...]
 1) scan  : STEP 면마다 두께(안쪽 광선, 자기 메시) · 바깥 여유(바깥 광선, 관절각 0 조립의 다른 모든 부품, 인스턴스마다 최솟값)
 2) choose: 벽 한 장(면 f 와 마주 보는 면 g)마다 한쪽만 키움
            - 여유 ≥ δ + 0.3 mm (조립 틈 유지)
            - 구멍(오목 원통·원뿔)은 키우지 않음 (구멍 지름 유지)
            - 겉면(바깥 광선이 아무것도 안 만남)은 키우지 않음 → 커버 겉모양 그대로
 3) grow  : BRepOffset 으로 면을 δ 두께 판으로 만들어 합침 (δ = 1.2 − 두께, 최대 0.8)
결과: v1.1/parts/<p>/<p>.step·.stl, hardware/printing_3d/stl/<p>.stl 덮어씀, verify/thicken_log.json
"""
import sys, json
from pathlib import Path
import numpy as np, trimesh, cadquery as cq
from trimesh.ray.ray_pyembree import RayMeshIntersector

TARGET, DMAX, CLEAR = 1.2, 0.8, 0.3
ROOT = Path(sys.argv[1]); V11 = Path(sys.argv[2])
argv_parts = sys.argv[3:]
sys.path.insert(0, str(Path(__file__).parent))
from print_dfam import tvol, export  # noqa: E402

sys.argv = [sys.argv[0], str(ROOT), "0"]
exec(open(ROOT / "tools/design/verify_sim/interf_mf.py", encoding="utf-8").read().split("configs = [")[0])
T = poses({})
import fast_simplification as fs  # noqa: E402
W = []
for k in range(len(inst)):
    m = trimesh.load(str(new_path(k)), force="mesh")
    if len(m.faces) > 40000:
        v, f = fs.simplify(np.asarray(m.vertices, np.float32), np.asarray(m.faces), target_reduction=1 - 40000 / len(m.faces))
        m = trimesh.Trimesh(v, f)
    m.apply_scale(1000); m.apply_transform(T[k]); W.append(m)


def concave(face, c, n):
    """구멍 면? (원통·원뿔에서 법선이 축 쪽을 향함)"""
    if face.geomType() not in ("CYLINDER", "CONE"):
        return False
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    s = BRepAdaptor_Surface(face.wrapped)
    ax = s.Cylinder().Axis() if face.geomType() == "CYLINDER" else s.Cone().Axis()
    p0 = np.array([ax.Location().X(), ax.Location().Y(), ax.Location().Z()]); d = np.array([ax.Direction().X(), ax.Direction().Y(), ax.Direction().Z()])
    r = c - p0; r = r - np.outer(r @ d, d)
    return bool(np.mean(np.sum(n * r, axis=1)) < 0)


def scan(part, solid):
    own = trimesh.load(V11 / "parts" / part / f"{part}.stl", force="mesh"); oi = RayMeshIntersector(own)
    oth = []
    for k in [k for k in range(len(inst)) if inst[k][1] == part]:
        Ti = np.linalg.inv(T[k])
        oth.append(RayMeshIntersector(trimesh.util.concatenate([W[j].copy().apply_transform(Ti) for j in range(len(inst)) if j != k])))
    rows = []
    for fi, f in enumerate(solid.Faces()):
        if f.Area() < 1.0:
            continue
        try:
            vs, ts = f.tessellate(0.05, 0.3)
        except Exception:
            continue
        if not ts:
            continue
        v = np.array([x.toTuple() for x in vs]); c = v[np.array(ts)].mean(1)
        if len(c) > 60:
            c = c[np.random.default_rng(0).choice(len(c), 60, replace=False)]
        n = np.array([f.normalAt(cq.Vector(*map(float, q))).toTuple() for q in c])

        def ray(I, o, d):
            loc, ir, _ = I.intersects_location(o, d, multiple_hits=False)
            r = np.full(len(o), np.inf); r[ir] = np.linalg.norm(loc - o[ir], axis=1) + 0.15
            return r
        th = ray(oi, c - n * 0.15, -n)
        if not np.isfinite(np.median(th)) or np.median(th) >= TARGET:
            continue
        fr = ray(oi, c + n * 0.15, n)
        for I in oth:                                    # 다른 부품: 면 0.05 안쪽에서 쏨 → 맞닿아 있으면 여유 ≈ 0
            off = min(0.3, 0.5 * float(np.median(th)))      # 벽 속에서 출발 (줄인 메시 오차 흡수)
            o3 = c - n * off
            loc, ir, _ = I.intersects_location(o3, n, multiple_hits=False)
            d0 = np.full(len(c), np.inf); d0[ir] = np.linalg.norm(loc - o3[ir], axis=1) - off
            fr = np.minimum(fr, np.maximum(d0, 0.0))
        rows.append(dict(face=fi, type=f.geomType(), area=round(f.Area(), 2), t=float(np.median(th)),
                         free_p10=float(np.percentile(fr, 10)), free_min=float(fr.min()),
                         exterior=bool(np.mean(~np.isfinite(fr)) > 0.5), hole=concave(f, c, n),
                         opp_pt=(c - n * np.median(th)).mean(0).tolist()))
    return rows


def neighbours(part):
    """부품 좌표로 옮긴 다른 모든 부품 (manifold, 인스턴스마다)."""
    out = []
    for k in [k for k in range(len(inst)) if inst[k][1] == part]:
        Ti = np.linalg.inv(T[k])
        for j in range(len(inst)):
            if j == k:
                continue
            b, man = load(new_path(j))
            if man is None:
                continue
            Tj = Ti @ T[j]
            out.append((bbox(b, Tj), xf(man, Tj)))
    return out


def collides(slab, nb):
    """판이 다른 부품과 0.05 mm³ 넘게 겹치면 True."""
    import manifold3d as mf
    fresh(slab)
    cq.exporters.export(slab, "/tmp/_slab.stl", tolerance=0.01, angularTolerance=0.1)
    m = trimesh.load("/tmp/_slab.stl", force="mesh"); m.merge_vertices(digits_vertex=5)
    try:
        ms = mf.Manifold(mf.Mesh(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.uint32)))
    except Exception:
        return True
    lo, hi = m.bounds
    for (b0, b1), man in nb:
        if np.any(hi < b0) or np.any(b1 < lo):
            continue
        if (ms ^ man).volume() > 0.05:
            return True
    return False


def grow(solid, face, d):
    best = None
    for s in (d, -d):
        try:
            slab = face.thicken(s)
            ov = tvol(slab.intersect(solid)) if slab.intersect(solid).Solids() else 0.0
        except Exception:
            continue
        if best is None or ov < best[0]:
            best = (ov, slab)
    if best is None or best[0] > 0.2 * tvol(best[1]) + 0.05:
        return None
    exp = face.Area() * d
    if not (0.6 * exp <= tvol(best[1]) <= 1.5 * exp + 0.5):   # 판 부피 = 면적 × δ 인지 (잘못 만들어진 판 거름)
        return None
    return best[1]


def fresh(shape):
    """이전 메시(삼각형)가 면에 남아 있으면 이음새가 어긋남 → 지우고 다시 메시."""
    from OCP.BRepTools import BRepTools
    BRepTools.Clean_s(shape.wrapped)
    return shape


def nonmanifold(shape):
    fresh(shape)
    cq.exporters.export(shape, "/tmp/_nm.stl", tolerance=0.01, angularTolerance=0.1)
    m = trimesh.load("/tmp/_nm.stl", force="mesh"); m.merge_vertices(digits_vertex=5)
    m.update_faces(m.nondegenerate_faces())
    _, c = np.unique(m.edges_sorted, axis=0, return_counts=True)
    return int((c != 2).sum())


def thicken_shape(shape, d):
    from OCP.BRepOffset import BRepOffset_MakeOffset, BRepOffset_Skin
    from OCP.GeomAbs import GeomAbs_Intersection
    b = BRepOffset_MakeOffset()
    b.Initialize(shape.wrapped, d, 1.0e-6, BRepOffset_Skin, False, False, GeomAbs_Intersection, True)
    b.MakeOffsetShape()
    if not b.IsDone():
        return None
    return cq.Shape.cast(b.Shape())


def grow_group(solid, faces, d):
    """같은 δ 로 키울 면들을 한 셸로 이어 한 번에 두께 → 볼록 모서리에서 판끼리 모서리만 닿는 일(비다양체) 없음."""
    try:
        sh = cq.Shell.makeShell(faces) if len(faces) > 1 else faces[0]
        sol = thicken_shape(sh, d)
        if sol is None:
            return None
        sols = sol.Solids() if sol.ShapeType() != "Solid" else [sol]
        tot = sum(tvol(x) for x in sols); exp = sum(f.Area() for f in faces) * d
        ov = sum(tvol(x.intersect(solid)) if x.intersect(solid).Solids() else 0.0 for x in sols)
        if ov > 0.2 * tot + 0.05 or not (0.6 * exp <= tot <= 1.6 * exp + 0.5):
            return None
        return sols
    except Exception:
        return None


def main():
    parts = argv_parts or sorted(p.name for p in (V11 / "parts").iterdir())
    orient = json.loads((V11 / "verify/orient.json").read_text(encoding="utf-8"))
    logp = V11 / "verify/thicken_log.json"
    logs = json.loads(logp.read_text(encoding="utf-8")) if logp.exists() else {}
    for part in parts:
        solid = cq.importers.importStep(str(V11 / "parts" / part / f"{part}.step")).val()
        if solid.ShapeType() != "Solid":
            solid = solid.Solids()[0]
        v0 = tvol(solid); faces = solid.Faces()
        rows = scan(part, solid); byf = {r["face"]: r for r in rows}
        done, tools, log = set(), [], []
        for r in sorted(rows, key=lambda r: -r["area"]):
            if r["face"] in done:
                continue
            d = min(DMAX, TARGET - r["t"])
            # 마주 보는 면 (얇은 면 중 opp_pt 에 가장 가까운 것)
            vtx = cq.Vertex.makeVertex(*r["opp_pt"]); opp = None
            for g in rows:
                if g["face"] != r["face"] and g["face"] not in done and faces[g["face"]].distance(vtx) < max(0.15, 0.25 * r["t"]):
                    opp = g; break
            done.add(r["face"])
            if opp:
                done.add(opp["face"])
            if d < 0.08:
                continue
            cands = [x for x in ([r, opp] if opp else [r])
                     if not x["hole"] and not x["exterior"] and x["free_p10"] >= d + CLEAR and x["free_min"] >= d + 0.1]
            if not cands:
                log.append(dict(face=r["face"], t=round(r["t"], 2), area=r["area"], skipped="여유 부족·겉면·구멍")); continue
            ch = max(cands, key=lambda x: x["free_p10"])
            tools.append((ch["face"], round(min(DMAX, d), 2)))
            log.append(dict(face=ch["face"], t=round(r["t"], 2), add=tools[-1][1], area=r["area"], free=round(ch["free_p10"], 2)))
        out = solid; bad0 = nonmanifold(out); nb = neighbours(part)
        for (f, dd), lg in zip(tools, [x for x in log if "add" in x]):
            x = grow(out, faces[f], dd)
            if x is None:
                lg["skipped"] = "면 두께 만들기 실패"; continue
            if collides(x, nb):
                lg["skipped"] = "다른 부품과 겹침"; continue
            o2 = out.fuse(x)
            if not (o2.isValid() and len(o2.Solids()) == 1):
                lg["skipped"] = "합치기 실패"; continue
            b2 = nonmanifold(o2)
            if b2 > bad0:                                    # 판이 모서리로만 닿음 → 메시가 열림: 이 면은 건너뜀
                lg["skipped"] = "모서리 접촉(비다양체)"; continue
            out, bad0 = o2, b2
        for lg in log:
            if "add" in lg and "skipped" in lg:
                lg.pop("add")
        if tools:
            export(fresh(out), orient[part]["R"], part, V11)
        logs[part] = dict(volume_before=round(v0, 1), volume=round(tvol(out), 1), valid=out.isValid(),
                          grown=sum(1 for x in log if "add" in x), skipped=sum(1 for x in log if "skipped" in x), walls=log)
        print(part, {k: v for k, v in logs[part].items() if k != "walls"}, flush=True)
        logp.write_text(json.dumps(logs, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
