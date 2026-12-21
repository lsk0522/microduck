"""판재 부하 테스트 (선형 탄성 3D FEA, scikit-fem, 2차 사면체).

python plate_fea.py <repo> [판...]   →  v1.0/verify/plate_fea.json, v1.0/verify/img/fea_<판>_<경우>.png
- 형상: 주문용 DXF (cnc/ 와 같음) → triangle 2D 망 → 두께 방향 층으로 돌출 → 프리즘을 사면체 3개로.
- 재질 A6061-T6: E 68.9 GPa, ν 0.33, 항복 276 MPa.
- 하중 (보수적: 판 혼자 모든 하중을 받는다고 봄, 출력 셸·서보 몸체가 나눠 받는 몫 무시):
    W   = 1.0 kg × 9.81 × 3 (착지·넘어짐 동적 계수 3) = 29.4 N  (실제 로봇은 약 0.7 kg)
    Wh  = 머리 0.3 kg × 9.81 × 3 = 8.8 N
    Tst = XL330-M288 정지 토크 0.52 N·m × 1.15 = 0.6 N·m
- 베어링 하중은 Ø19 구멍 둘레에 코사인 분포(반원), 축방향 하중은 외륜 받침 고리(r 9.5–11) 면압.
- 고정: 서보 나사 구멍 둘레(구멍 면 + 나사 머리 자리 r ≤ 1.9 면) 또는 지정한 Ø19 구멍.
판정: 안전율 = 276 / 최대 von Mises (꼭짓점 응력 집중을 고려해 99.9 % 값도 함께).
"""
import sys, json, math
from pathlib import Path
import numpy as np
import ezdxf
from ezdxf import path as ep
import triangle as tr
from shapely.geometry import Polygon, Point
from shapely.ops import unary_union
import skfem
from skfem.models.elasticity import linear_elasticity, lame_parameters
from skfem.helpers import dot

ROOT = Path(sys.argv[1]); V = ROOT / "cad/redesign/dynamixel/v1.0"
E, NU, SY = 68.9e3, 0.33, 276.0      # MPa (N/mm²)
W, WH, TST = 1.0 * 9.81 * 3, 0.3 * 9.81 * 3, 0.6e3   # N, N, N·mm


def dxf_poly(p):
    msp = ezdxf.readfile(V / "parts" / p / f"{p}.dxf").modelspace()
    outer, holes = None, []
    for e in msp:
        if e.dxftype() == "CIRCLE":
            r = e.dxf.radius; holes.append(Point(e.dxf.center[0], e.dxf.center[1]).buffer(r, quad_segs=max(4, int(2 * math.pi * r / 0.3 / 4))))
        elif e.dxftype() == "LWPOLYLINE":
            g = Polygon([(v.x, v.y) for v in ep.make_path(e).flattening(0.01, segments=4)]).simplify(0.005)
            if e.dxf.layer.upper() == "OUTLINE":
                outer = g
            else:
                holes.append(g)
    return outer.difference(unary_union(holes))


def mesh(poly, t, h2d=0.5, nl=2):
    vs, segs, hp = [], [], []
    def ring(coords):
        c = list(coords)[:-1]; i0 = len(vs); vs.extend(c)
        segs.extend([[i0 + i, i0 + (i + 1) % len(c)] for i in range(len(c))])
    ring(poly.exterior.coords)
    for r in poly.interiors:
        ring(r.coords); hp.append(Polygon(r).representative_point().coords[0])
    A = dict(vertices=np.array(vs), segments=np.array(segs))
    if hp:
        A["holes"] = np.array(hp)
    B = tr.triangulate(A, f"pq30a{h2d * h2d * 0.43:.4f}")
    p2, t2 = B["vertices"], B["triangles"]
    n = len(p2); P = np.vstack([np.c_[p2, np.full(n, t * k / nl)] for k in range(nl + 1)])
    tets = []
    for k in range(nl):
        for tri in t2:
            a, b, c = sorted(tri)
            A0, B0, C0 = a + k * n, b + k * n, c + k * n
            A1, B1, C1 = A0 + n, B0 + n, C0 + n
            tets += [[A0, B0, C0, C1], [A0, B0, B1, C1], [A0, A1, B1, C1]]
    M = skfem.MeshTet(P.T, np.array(tets).T)
    M._p2, M._t2, M._nl = p2, t2, nl
    return M


def solve(m, t, fixed, loads):
    """fixed: list of (kind, args); loads: list of (kind, args, vec/scalar)."""
    e = skfem.ElementVector(skfem.ElementTetP2())
    ib = skfem.Basis(m, e, intorder=4)
    lam, mu = lame_parameters(E, NU)
    K = skfem.asm(linear_elasticity(lam, mu), ib)
    f = np.zeros(ib.N)
    for kind, a, vec in loads:
        fb = skfem.FacetBasis(m, e, facets=sel_facets(m, kind, a, t), intorder=4)
        if kind == "rim":                      # 베어링 반경 하중, 코사인 분포 반원
            c, r = np.array(a[0]), a[1]; d = np.array(vec[:2]); F = np.linalg.norm(d); d = d / F
            def wfun(x):
                rx = (x[0] - c[0]); ry = (x[1] - c[1]); rr = np.sqrt(rx ** 2 + ry ** 2)
                return np.maximum(0.0, (rx * d[0] + ry * d[1]) / rr)
            norm = skfem.asm(skfem.Functional(lambda w: wfun(w.x) * (wfun(w.x) > 0)), skfem.FacetBasis(m, skfem.ElementTetP1(), facets=fb.find, intorder=4))
            # 합력 = ∫ p cosθ dA = F  →  p0 = F / ∫ cos² dA
            norm = skfem.asm(skfem.Functional(lambda w: wfun(w.x) ** 2), skfem.FacetBasis(m, skfem.ElementTetP1(), facets=fb.find, intorder=4))
            L = skfem.LinearForm(lambda v, w: (F / norm) * wfun(w.x) * (d[0] * v[0] + d[1] * v[1]))
        elif kind == "ann":                    # 고리 면 균일 면압, 판 법선 방향 (vec 부호 = +z 쪽)
            area = skfem.asm(skfem.Functional(lambda w: 1.0 + 0 * w.x[0]), skfem.FacetBasis(m, skfem.ElementTetP1(), facets=fb.find, intorder=4))
            q = vec / area
            L = skfem.LinearForm(lambda v, w: q * v[2])
        elif kind == "holes_force":            # 나사 구멍 면에 힘 (각 구멍 같은 몫)
            area = skfem.asm(skfem.Functional(lambda w: 1.0 + 0 * w.x[0]), skfem.FacetBasis(m, skfem.ElementTetP1(), facets=fb.find, intorder=4))
            g = np.array(vec) / area
            L = skfem.LinearForm(lambda v, w: g[0] * v[0] + g[1] * v[1] + g[2] * v[2])
        elif kind == "holes_torque":           # 구멍 면에 접선 면압 → 축 c 둘레 토크
            c = np.array(a[1]); T = vec
            def ux(x): return -(x[1] - c[1]), (x[0] - c[0])
            I = skfem.asm(skfem.Functional(lambda w: (w.x[0] - c[0]) ** 2 + (w.x[1] - c[1]) ** 2), skfem.FacetBasis(m, skfem.ElementTetP1(), facets=fb.find, intorder=4))
            L = skfem.LinearForm(lambda v, w: (T / I) * (ux(w.x)[0] * v[0] + ux(w.x)[1] * v[1]))
        f += skfem.asm(L, fb)
    D = np.unique(np.concatenate([ib.get_dofs(sel_facets(m, k, a, t)).all(['u^3'] if k == "support" else None) for k, a in fixed]))
    u = skfem.solve(*skfem.condense(K, f, D=D))     # 직접 풀이 (자유도 ~5–8만)
    # von Mises at quadrature points
    gb = ib.with_element(skfem.ElementVector(skfem.ElementTetP2()))
    du = ib.interpolate(u).grad
    exx, eyy, ezz = du[0, 0], du[1, 1], du[2, 2]
    exy, eyz, exz = 0.5 * (du[0, 1] + du[1, 0]), 0.5 * (du[1, 2] + du[2, 1]), 0.5 * (du[0, 2] + du[2, 0])
    tr_ = exx + eyy + ezz
    sxx, syy, szz = 2 * mu * exx + lam * tr_, 2 * mu * eyy + lam * tr_, 2 * mu * ezz + lam * tr_
    sxy, syz, sxz = 2 * mu * exy, 2 * mu * eyz, 2 * mu * exz
    vm = np.sqrt(0.5 * ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2) + 3 * (sxy ** 2 + syz ** 2 + sxz ** 2))
    U = u[ib.nodal_dofs].T[: m.p.shape[1]]
    xq = ib.global_coordinates().value
    return vm, xq, np.linalg.norm(U, axis=1).max(), U


def sel_facets(m, kind, a, t):
    x = m.p[:, m.facets]                       # 3 × 3 × nf
    cx, cy, cz = x[0].mean(0), x[1].mean(0), x[2].mean(0)
    bnd = np.zeros(m.facets.shape[1], bool); bnd[m.boundary_facets()] = True
    if kind in ("rim",):
        c, r = a
        rr = np.hypot(x[0] - c[0], x[1] - c[1])
        return np.where(bnd & np.all(np.abs(rr - r) < 0.08, axis=0))[0]
    if kind == "ann":
        c, r0, r1, face = a                    # face 0: z=0, 1: z=t
        rr = np.hypot(cx - c[0], cy - c[1]); zf = 0.0 if face == 0 else t
        return np.where(bnd & (np.abs(x[2] - zf).max(0) < 1e-6) & (rr > r0) & (rr < r1))[0]
    if kind == "support":                      # 서보 몸체 면이 판을 받치는 곳 (판 법선 방향만 고정)
        poly, face = a; zf = 0.0 if face == 0 else t
        from shapely import contains_xy
        return np.where(bnd & (np.abs(x[2] - zf).max(0) < 1e-6) & contains_xy(poly, cx, cy))[0]
    if kind in ("holes", "holes_force", "holes_torque"):
        cs = a[0] if kind != "holes" else a
        out = np.zeros(m.facets.shape[1], bool)
        for c in cs:
            rr = np.hypot(x[0] - c[0], x[1] - c[1])
            out |= bnd & np.all(rr < 1.15, axis=0)                               # 구멍 면
            if kind == "holes":                                                  # 나사 머리·서보 면 받침 (r ≤ 1.9, 양면)
                out |= bnd & (np.abs(x[2] - x[2].mean(0)).max(0) < 1e-6) & np.all(rr < 1.9, axis=0)
        return np.where(out)[0]
    raise ValueError(kind)


def case_fp(p, servo_hole):
    """servo_hole: 그 서보의 Ø19 (또는 나사) 중심 DXF 좌표 → 서보 몸체 접촉면 (다각형, 면 0/1)."""
    from shapely.geometry import Polygon as P_
    prep = json.loads((ROOT / "cad/redesign/tools/build/plate_fea_prep.json").read_text())[p][0]
    sv = {h["servo"] for h in prep["holes"] if abs(h["c2d"][0] - servo_hole[0]) < 0.05 and abs(h["c2d"][1] - servo_hole[1]) < 0.05}
    fps = [f for f in prep["footprints"] if f["servo"] in sv and f["area"] > 300]
    f = max(fps, key=lambda f: f["area"])
    return P_(f["hull"]), f["face"]


def cases(prep):
    """판마다 하중 경우. 좌표는 DXF (mm), 중력 방향은 fea_prep 에서 구함."""
    C = {}
    # P01 허벅지 보강판: 무릎 Ø19 (11,11), 엉덩이 Ø19 (46.777,33.001). 무릎 서보 나사 (3,33.5),(19,33.5) / 엉덩이 서보 (24.277,25),(24.277,41)
    K, H = (11.0, 11.0), (46.777, 33.001); p_ul = "upper_leg_rigidity_plate"
    ks, hs = [(3.0, 33.5), (19.0, 33.5)], [(24.277, 25.001), (24.277, 41.001)]
    C["upper_leg_rigidity_plate"] = dict(t=1.0, cases=[
        (f"착지: 무릎 베어링 {W:.1f} N {nm}, 엉덩이 Ø19 고정", [("rim", (H, 9.5))],
         [("rim", (K, 9.5), [W * dx, W * dy])]) for nm, dx, dy in [("위", 0, 1), ("앞", 1, 0), ("뒤", -1, 0), ("아래", 0, -1)]] + [
        (f"무릎 정지 토크 {TST/1e3:.1f} N·m (무릎 서보 나사 → 판), 엉덩이 쪽 고정", [("rim", (H, 9.5)), ("holes", hs)],
         [("holes_torque", (ks, K), TST)]),
        (f"옆 충격: 무릎 베어링 축방향 {0.3*W:.1f} N → 서보 몸체 쪽 (판이 몸체에 받쳐짐)", [("holes", ks + hs), ("support", case_fp(p_ul, K))],
         [("ann", (K, 9.5, 11.0, 1 - case_fp(p_ul, K)[1]), (-1 if case_fp(p_ul, K)[1] == 0 else 1) * 0.3 * W)]),
    ])
    # P02 몸통 바닥판: Ø19 (25.15,11),(25.15,46) 고관절 요 베어링, 나사 4
    hs = [(2.65, 3.0), (2.65, 19.0), (2.65, 38.0), (2.65, 54.0)]
    C["trunk_base"] = dict(t=1.0, cases=[
        (f"외발 착지: 고관절 베어링 축방향 {W:.1f} N → 서보 몸체 쪽 (판이 몸체에 받쳐짐)", [("holes", hs), ("support", case_fp("trunk_base", (25.15, 11.0)))],
         [("ann", ((25.15, 11.0), 9.5, 11.0, 1 - case_fp("trunk_base", (25.15, 11.0))[1]), (-1 if case_fp("trunk_base", (25.15, 11.0))[1] == 0 else 1) * W)]),
        (f"옆 힘: 고관절 베어링 반경 {0.3*W:.1f} N, 서보 나사 고정", [("holes", hs)], [("rim", ((25.15, 11.0), 9.5), [0, 0.3 * W])]),
    ])
    # P03 고관절 롤 베어링판: Ø19 (11.6,25.1), 나사 4
    hs = [(3.6, 2.6), (19.6, 2.6), (2.6, 37.6), (20.6, 37.6)]
    C["bearing_roll"] = dict(t=1.0, cases=[
        (f"착지: 롤 베어링 반경 {W:.1f} N {nm}, 나사 4곳 고정", [("holes", hs)], [("rim", ((11.6, 25.1), 9.5), [W * dx, W * dy])])
        for nm, dx, dy in [("위", 0, 1), ("옆", 1, 0)]] + [
        (f"옆 충격: 축방향 {0.3*W:.1f} N → 서보 몸체 쪽 (판이 몸체에 받쳐짐)", [("holes", hs), ("support", case_fp("bearing_roll", (11.6, 25.1)))],
         [("ann", ((11.6, 25.1), 9.5, 11.0, 1 - case_fp("bearing_roll", (11.6, 25.1))[1]), (-1 if case_fp("bearing_roll", (11.6, 25.1))[1] == 0 else 1) * 0.3 * W)]),
    ])
    # P04 목 옆판 (t 2): 서보 A 나사 (4.15,4.15),(20.15,4.15) 고정, 서보 B 나사 (4.15,9.15),(20.15,9.15) 에 머리 무게 + 토크
    a_, b_ = [(4.15, 4.15), (20.15, 4.15)], [(4.15, 9.15), (20.15, 9.15)]
    C["neck"] = dict(t=2.0, cases=[
        (f"머리 무게 {WH:.1f} N + 목 정지 토크 {TST/1e3:.1f} N·m, 한 장이 다 받음", [("holes", a_)],
         [("holes_force", (b_,), [0, WH, 0]), ("holes_torque", (b_, (12.15, 9.15)), TST)]),
        (f"머리 옆 충격 {WH:.1f} N (판 굽힘)", [("holes", a_)], [("holes_force", (b_,), [0, 0, WH])]),
    ])
    return C


def main():
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"]:
        if Path(f).exists():
            font_manager.fontManager.addfont(f); plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
    want = sys.argv[2:] or ["upper_leg_rigidity_plate", "trunk_base", "bearing_roll", "neck"]
    C = cases(None); out = {}
    (V / "verify/img").mkdir(parents=True, exist_ok=True)
    for p in want:
        poly = dxf_poly(p); t = C[p]["t"]
        m = mesh(poly, t, h2d=0.8, nl=1 if t <= 1 else 2)
        res = []
        for i, (name, fixed, loads) in enumerate(C[p]["cases"]):
            vm, xq, umax, U = solve(m, t, fixed, loads)
            v = vm.ravel(); smax = float(v.max()); s999 = float(np.percentile(v, 99.9))
            j = np.unravel_index(np.argmax(vm), vm.shape); at = xq[:, j[0], j[1]]
            res.append(dict(case=name, vm_max=round(smax, 1), vm_p999=round(s999, 1), sf=round(SY / smax, 1), umax_mm=round(float(umax), 4),
                            at=[round(float(x), 2) for x in at]))
            print(f"{p:26s} {name:60s} σmax {smax:6.1f} MPa (99.9% {s999:5.1f})  안전율 {SY/smax:5.1f}  변위 {umax*1000:6.1f} µm  @ {np.round(at,1)}", flush=True)
            # 그림: 요소별 최대 응력, 윗면에서 본 지도
            el = vm.max(1); nt = len(m._t2)
            per = el.reshape(m._nl, nt, 3).max(axis=(0, 2))          # 2D 삼각형마다 두께 방향 최대
            fig, ax = plt.subplots(figsize=(6, 4.6))
            pc = ax.tripcolor(m._p2[:, 0], m._p2[:, 1], m._t2, facecolors=per, cmap="turbo", vmin=0, vmax=max(smax, 1))
            ax.set_aspect("equal")
            fig.colorbar(pc, ax=ax, label="von Mises [MPa]")
            ax.set_title(f"{p}\n{name}\nσmax {smax:.1f} MPa · 안전율 {SY/smax:.1f}", fontsize=8)
            fig.tight_layout(); fig.savefig(V / f"verify/img/fea_{p}_{i}.png", dpi=110); plt.close(fig)
        out[p] = dict(t=t, nodes=int(m.p.shape[1]), tets=int(m.t.shape[1]), cases=res)
    J = V / "verify/plate_fea.json"
    old = json.loads(J.read_text(encoding="utf-8")) if J.exists() else {}
    old.update(out); old["_assumptions"] = dict(material="A6061-T6 E 68.9 GPa nu 0.33 Sy 276 MPa", W_N=round(W, 1), W_head_N=round(WH, 1), T_stall_Nmm=TST,
                                                 note="판 혼자 하중 (보수적), 동적 계수 3, 질량 1.0 kg(실제 약 0.7 kg)")
    J.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
