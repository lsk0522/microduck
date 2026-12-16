"""부품별 출력 설계 변경 (print_dfam.py 가 부품 이름으로 불러 씀).

foot_* : 발 테두리(플랜지) 아래 수평 턱 2.1 mm → 45° 모따기 채움 C=1.3 (남는 턱 ≤ 0.8 mm, 서포트 없이 출력).
sole_* : 경질(ABS/PETG) 출력이라 늘어나 끼워지지 않음 → 발 옆벽과 맞닿는 안쪽 벽에 한쪽 0.15 mm 틈,
         발 채움에 맞춰 위 테두리 안쪽 45° 깎기(틈 0.15 수평). 바닥면·바깥 모양은 그대로.
좌표는 부품 좌표(v1.0 STEP·STL 과 같음). 단면은 v1.0 발 STL(닫힌 메시)에서 얻는다.
"""
from pathlib import Path
import numpy as np
import cadquery as cq
import shapely.geometry as sg
from shapely.ops import unary_union

V10 = Path(__file__).resolve().parent.parent / "dynamixel" / "v1.0"
C = 1.3        # 모따기 다리 길이 (mm)
G = 0.15       # sole ↔ foot 옆 틈 (한쪽, mm)
Z_WALL0 = -22.0  # 발 옆벽이 수직인 구간 아래 끝 (부품 좌표 z, 좌우 같음)


def _mesh(part):
    import trimesh
    return trimesh.load(V10 / "parts" / part / f"{part}.stl", force="mesh")


def _ext(m, z):
    s = m.section([0, 0, 1], [0, 0, z])
    T = np.eye(4); T[2, 3] = -z
    p2, _ = s.to_2D(to_2D=T, check=False)
    U = unary_union(p2.polygons_full)
    return unary_union([sg.Polygon(g.exterior) for g in getattr(U, "geoms", [U])])


def _wp(poly, z):
    pts = list(poly.simplify(0.005).exterior.coords)[:-1]
    return cq.Workplane("XY", origin=(0, 0, z)).polyline(pts).close()


def _geom(side):
    foot = _mesh(f"foot_{side}"); sole = _mesh(f"sole_{side}")
    zf = float(sole.bounds[1][2])              # sole 위 테두리 = 발 플랜지 아랫면
    P = _ext(foot, zf - 0.6)                   # 발 옆벽 윤곽 (수직 구간)
    F = _ext(foot, zf + 0.05)                  # 플랜지 윤곽
    return zf, P, F


def _bevel(P, F, zf, grow):
    """옆벽에서 grow 만큼 바깥에서 시작하는 45° 쐐기 (플랜지 바깥 0.3 안쪽까지)."""
    fr = _wp(P.buffer(grow - 0.3, join_style=1), zf - C - 0.3).extrude(C + 0.8, taper=-45).val()
    Fp = _wp(F.buffer(-0.3, join_style=1), zf - C - 1).extrude(C + 1.5).val()
    Pp = _wp(P.buffer(-0.5, join_style=1), zf - C - 2).extrude(C + 3).val()  # 뒷벽 안쪽 홈(벽 두께 0.74) 피함
    w = fr.intersect(Fp)
    return w.cut(Pp) if grow <= 0 else w


def _foot(side, solid, log):
    zf, P, F = _geom(side)
    fill = _bevel(P, F, zf, 0.0)
    box = lambda z0, z1: cq.Solid.makeBox(500, 500, z1 - z0, cq.Vector(-250, -250, z0))
    fill = fill.intersect(box(zf - C - 1, zf + 0.3))          # 위 0.3 mm 는 플랜지 속으로 (같은 면 겹침 피함)
    below = fill.intersect(box(zf - C - 1, zf)).cut(_wp(P, zf - C - 2).extrude(C + 3).val())  # 옆벽 바깥 부분만
    out = solid.fuse(fill)
    from print_dfam import tvol
    add, exp = tvol(out) - tvol(solid), tvol(below)
    assert abs(add - exp) < 0.03 * exp + 1, (add, exp)          # 플랜지 위로 튀어나온 곳 없음
    log["custom"].append(f"플랜지 아래 45° 채움 C{C} (z {zf:.2f})")
    return out


def _sole(side, solid, log):
    zf, P, F = _geom(side)
    wall = _wp(P.buffer(G, join_style=1), Z_WALL0).extrude(zf + 0.5 - Z_WALL0).val()
    bev = _bevel(P, F, zf, G)
    out = solid.cut(wall).cut(bev)
    log["custom"].append(f"발 옆벽 틈 {G} (z {Z_WALL0}~), 위 테두리 안쪽 45° 깎기 C{C}")
    return out


def foot_left(solid, R, log): return _foot("left", solid, log)
def foot_right(solid, R, log): return _foot("right", solid, log)
def sole_left(solid, R, log): return _sole("left", solid, log)
def sole_right(solid, R, log): return _sole("right", solid, log)
