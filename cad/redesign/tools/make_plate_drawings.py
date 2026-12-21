"""판재 가공 도면 (PDF, KS 기계 제도 양식): 주문용 DXF를 그대로 읽어 그린다.

    python cad/redesign/tools/make_plate_drawings.py <버전 폴더> [커밋]
    예) python cad/redesign/tools/make_plate_drawings.py cad/redesign/dynamixel/v1.0 26b49d7

양식 (현장 도면 형식): A3 가로, 굵은 윤곽선, 오른쪽 아래 표제란
  - 다듬질 기호표 (CLASS OF FINISH) · 3각법 기호 · 보통 공차표 (GENERAL TOL.(MACHINE))
  - 품번 · 품명 · 재질 · 수량 · 소재 치수 · 비고(표면처리) 줄, 로고 칸, 설계·검도·승인, 단위·척도, 도명, 도번
  - 왼쪽 아래 개정란, 왼쪽 위 전체 다듬질 기호, 오른쪽 여백에 용지 크기·저작 표시
  - 정면도 + 평면도(위) + 우측면도(오른쪽), 누진 치수(기준 A·B), 구멍 지시 "n-Ø THRU", 데이텀, 평면도 공차
입력: <버전 폴더>/parts/<part>/<part>.dxf  (make_plate_outputs.py 가 만든 주문 파일 — 도면의 유일한 기준)
출력: <버전 폴더>/parts/<part>/<part>.pdf, <버전 폴더>/drawings/plates_drawing_set.pdf (부품표 + 4장)
"""
from __future__ import annotations

import datetime
import math
import sys
from pathlib import Path

import ezdxf
import matplotlib
import shapely.geometry as sg

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import Circle, PathPatch, Polygon  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

_have = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = ["DejaVu Sans"] + [f for f in ("Noto Sans CJK KR", "Noto Sans CJK JP", "Malgun Gothic")
                                                 if f in _have]
plt.rcParams["font.style"] = "oblique"          # CAD 글꼴처럼 기울임
plt.rcParams["font.stretch"] = "condensed"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 3                # Noto CJK 는 CFF(OTF) — Type 42 로 넣으면 일부 뷰어에서 깨짐

PW, PH = 420.0, 297.0                            # A3 가로
INK = "#000"
MAT = dict(code="A6061-T6", density=2.70e-3)     # 사용자 2026-12-12: 5052 → 6061 (대체 STS304)
ALT = dict(code="STS304", density=7.93e-3)
REMARK = "CLEAR ANODIZING"
GEN_FINISH = 2                                    # 전체 다듬질 ▽▽ (12.5S): 레이저 절단면 + 거스러미 제거
CL = (0, (8, 1.5, 1.5, 1.5))                      # 중심선 (1점 쇄선)
HID = (0, (2.5, 1.2))                             # 숨은선

PLATES = [
    dict(part="upper_leg_rigidity_plate", no="MD-DXL-P01", item=1, en="UPPER LEG PLATE", ko="허벅지 보강판", qty=2, t=1.0,
         revs=[("B", "무릎 여유 홈 복원 (무릎 가동 61° → 71°)", "2026-12-17"), ("C", "M2 Ø2.2 +0.1/0 · 모서리 R2 2곳 · 홈 R2.5", "2026-12-21")], dimx=[26.28], dimy=[21.5],
         scale=2, step="3단계 허벅지",
         extra=["Ø19 = 고관절 피치·무릎 축 (베어링 16×22×4 외륜 받침), 키우지 말 것.",
                "Ø2.2 +0.1/0 (M2 볼트, 한쪽 틈 0.1) = XL330 프레임 구멍과 동심 → XL330 동봉 M2×6 탭볼트.", "장공 2개는 경량용."]),
    dict(part="trunk_base", no="MD-DXL-P02", item=2, en="TRUNK BASE PLATE", ko="몸통 바닥판", qty=1, t=1.0, scale=2,
         step="5단계 몸통",
         extra=["Ø19 = 좌·우 고관절 요 축 (베어링 16×22×4 외륜 받침), 키우지 말 것.",
                "Ø2.2 +0.1/0 (M2 볼트, 한쪽 틈 0.1): M2×6 ×2 (서보) + M2×8 ×2 (power_support·서보 관통).", "장공은 배선·경량용."]),
    dict(part="bearing_roll", no="MD-DXL-P03", item=3, en="HIP ROLL BEARING PLATE", ko="고관절 롤 베어링판", qty=2, t=1.0,
         scale=3, step="7단계 고관절 롤",
         extra=["Ø19 = 고관절 롤 축 (베어링 16×22×4 외륜 받침), 키우지 말 것.",
                "Ø2.2 +0.1/0 (M2 볼트, 한쪽 틈 0.1): M2×6 ×2 (서보) + M2×4 ×2 (yaw2roll 출력물)."]),
    dict(part="neck", no="MD-DXL-P04", item=4, en="NECK SIDE PLATE", ko="목 옆판", qty=2, t=2.0, scale=5, step="9단계 목",
         extra=["Ø2.2 +0.1/0 (M2 볼트, 한쪽 틈 0.1) = 두 서보 프레임 구멍과 동심 → M2×6 ×4 (판 1장)."]),
]
HOLE_TOL = {19.0: "±0.2", 2.2: "+0.1/0"}           # M2 볼트 구멍: Ø2.2~2.3 → 한쪽 틈 0.1~0.15


# ── DXF 읽기 ─────────────────────────────────────────────────────────────
def bulge_arc(p, q, b):
    (x1, y1), (x2, y2) = p, q
    th = 4 * math.atan(b)
    c = math.hypot(x2 - x1, y2 - y1)
    r = c / (2 * math.sin(abs(th) / 2))
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    d = math.sqrt(max(r * r - (c / 2) ** 2, 0))
    ux, uy = (x2 - x1) / c, (y2 - y1) / c
    s = 1 if (b > 0) == (abs(th) < math.pi) else -1
    cx, cy = mx - s * uy * d, my + s * ux * d
    return (cx, cy), r, math.atan2(y1 - cy, x1 - cx), th


def poly_points(pts, step=2.0):
    out, n = [], len(pts)
    for i in range(n):
        x, y, b = pts[i]
        nx, ny, _ = pts[(i + 1) % n]
        out.append((x, y))
        if abs(b) > 1e-9:
            (cx, cy), r, a0, th = bulge_arc((x, y), (nx, ny), b)
            k = max(4, int(abs(math.degrees(th)) / step))
            out += [(cx + r * math.cos(a0 + th * j / k), cy + r * math.sin(a0 + th * j / k)) for j in range(1, k)]
    return out


def read_dxf(path):
    doc = ezdxf.readfile(path)
    outline, circles, slots = None, [], []
    for e in doc.modelspace():
        if e.dxftype() == "LWPOLYLINE":
            pts = [(float(x), float(y), float(b)) for x, y, b in e.get_points("xyb")]
            if e.dxf.layer == "OUTLINE":
                outline = pts
            else:
                slots.append(pts)
        elif e.dxftype() == "CIRCLE":
            circles.append(((float(e.dxf.center[0]), float(e.dxf.center[1])), float(e.dxf.radius) * 2))
    return outline, circles, slots


def slot_info(pts):
    arcs = [(pts[i], pts[(i + 1) % 4]) for i in range(4) if abs(pts[i][2]) > 0.5]
    (a1, b1), (a2, b2) = arcs
    c1 = ((a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2)
    c2 = ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2)
    w = math.hypot(b1[0] - a1[0], b1[1] - a1[1])
    L_ = math.hypot(c2[0] - c1[0], c2[1] - c1[1]) + w
    ang = math.degrees(math.atan2(c2[1] - c1[1], c2[0] - c1[0])) % 180
    return ((c1[0] + c2[0]) / 2, (c1[1] + c2[1]) / 2), w, L_, ang, c1, c2


def plate_geom(part_dir, part):
    outline, circles, slots = read_dxf(part_dir / f"{part}.dxf")
    poly = sg.Polygon(poly_points(outline, 0.5))
    for (c, d) in circles:
        poly = poly.difference(sg.Point(c).buffer(d / 2, 256))
    for s in slots:
        poly = poly.difference(sg.Polygon(poly_points(s, 0.5)))
    holes = [dict(kind="원", c=c, d=d) for c, d in circles]
    for s in slots:
        c, w, L_, ang, c1, c2 = slot_info(s)
        holes.append(dict(kind="장공", c=c, w=w, L=L_, ang=ang, c1=c1, c2=c2, pts=s))
    ext = poly_points(outline, 0.5)
    W = max(p[0] for p in ext) - min(p[0] for p in ext)
    H = max(p[1] for p in ext) - min(p[1] for p in ext)
    arcs, n = [], len(outline)
    for i in range(n):
        x, y, b = outline[i]; nx, ny, _ = outline[(i + 1) % n]
        if abs(b) > 1e-9:
            (cx, cy), r, a0, th = bulge_arc((x, y), (nx, ny), b)
            arcs.append(dict(c=(cx, cy), r=r, mid=a0 + th / 2))
    return dict(outline=outline, holes=holes, area=poly.area, W=W, H=H, arcs=arcs, ext=ext)


# ── 그리기 도우미 (종이 좌표 mm, 선 굵기 mm, 글자 높이 mm) ────────────────
def T(ax, x, y, s, size=3.0, ha="left", va="baseline", rot=0, weight="normal", style=None):
    kw = dict(fontsize=size * 2.835 * 1.38, ha=ha, va=va, rotation=rot, color=INK, fontweight=weight,
              rotation_mode="anchor")
    if style:
        kw["fontstyle"] = style
    ax.text(x, y, s, **kw)


def L(ax, xs, ys, lw=0.25, ls="-"):
    ax.plot(xs, ys, color=INK, lw=lw * 2.835, ls=ls, solid_capstyle="butt", dash_capstyle="butt")


def box(ax, x, y, w, h, lw=0.25):
    L(ax, [x, x + w, x + w, x, x], [y, y, y + h, y + h, y], lw)


def arrowhead(ax, x, y, ang, size=2.4):
    a = math.radians(ang)
    bx, by = x - size * math.cos(a), y - size * math.sin(a)
    px, py = -math.sin(a) * size * 0.17, math.cos(a) * size * 0.17
    ax.add_patch(Polygon([(x, y), (bx + px, by + py), (bx - px, by - py)], closed=True, fc=INK, ec=INK, lw=0.2))


def tri(ax, x, y, s, lw=0.25):
    L(ax, [x, x + s, x + s / 2, x], [y, y, y - s * 0.87, y], lw)


def finish_sym(ax, x, y, n, s=2.6):
    """다듬질 기호 ▽ × n, (x, y) = 왼쪽 위."""
    for k in range(n):
        tri(ax, x + k * s, y, s)


def dim_h(ax, x0, x1, y, txt, ext_from=None, tsize=3.0):
    if ext_from:
        for xx, yf in ((x0, ext_from[0]), (x1, ext_from[1])):
            L(ax, [xx, xx], [yf + (1 if y > yf else -1), y + (1.5 if y > yf else -1.5)], 0.18)
    L(ax, [x0, x1], [y, y], 0.18)
    arrowhead(ax, x0, y, 180); arrowhead(ax, x1, y, 0)
    T(ax, (x0 + x1) / 2, y + 0.8, txt, tsize, "center")


def dim_v(ax, y0, y1, x, txt, ext_from=None, tsize=3.0, inside=True):
    if ext_from:
        for yy, xf in ((y0, ext_from[0]), (y1, ext_from[1])):
            L(ax, [xf + (1 if x > xf else -1), x + (1.5 if x > xf else -1.5)], [yy, yy], 0.18)
    if inside:
        L(ax, [x, x], [y0, y1], 0.18)
        arrowhead(ax, x, y0, 270); arrowhead(ax, x, y1, 90)
    else:                                                 # 좁으면 화살표를 밖에서 안으로
        L(ax, [x, x], [y0 - 5, y1 + 5], 0.18)
        arrowhead(ax, x, y0, 90); arrowhead(ax, x, y1, 270)
    T(ax, x - 0.8, (y0 + y1) / 2, txt, tsize, "center", "bottom", rot=90)


def spread(vals, gap):
    pos = list(vals)
    for _ in range(400):
        moved = False
        for i in range(1, len(pos)):
            if pos[i] - pos[i - 1] < gap:
                d = (gap - (pos[i] - pos[i - 1])) / 2
                pos[i - 1] -= d; pos[i] += d; moved = True
        if not moved:
            break
    return pos


def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def running_dim(ax, vals, to_p, base, axis, feat, tsize=2.8):
    """누진 치수 (KS): 기점 ○ 에서 한 줄, 각 위치에 화살표, 값은 화살표 옆에 세워 쓴다."""
    vals = sorted(set(round(v, 2) for v in vals))
    pp = [to_p(v) for v in vals]
    tp = spread(pp, tsize * 1.3)
    if axis == "x":
        L(ax, [pp[0], pp[-1]], [base, base], 0.18)
        ax.plot([pp[0]], [base], "o", ms=3.4, mfc="white", mec=INK, mew=0.7, zorder=5)
        for v, p, t in zip(vals, pp, tp):
            L(ax, [p, p], [feat.get(v, base + 4) - 1.0, base - 1.0], 0.13)
            if v != vals[0]:
                arrowhead(ax, p, base, 0)
            if abs(t - p) > 0.3:
                L(ax, [p, t], [base - 1.0, base - 2.6], 0.13)
            T(ax, t + tsize * 0.36, base - 3.2, fmt(v), tsize, "right", "center", rot=90)
    else:
        L(ax, [base, base], [pp[0], pp[-1]], 0.18)
        ax.plot([base], [pp[0]], "o", ms=3.4, mfc="white", mec=INK, mew=0.7, zorder=5)
        for v, p, t in zip(vals, pp, tp):
            L(ax, [feat.get(v, base + 4) - 1.0, base - 1.0], [p, p], 0.13)
            if v != vals[0]:
                arrowhead(ax, base, p, 90)
            if abs(t - p) > 0.3:
                L(ax, [base - 1.0, base - 2.6], [p, t], 0.13)
            T(ax, base - 3.2, t - tsize * 0.36, fmt(v), tsize, "right", "baseline")


def leader(ax, x, y, tx, ty, txt, sub=None, tsize=3.0):
    """지시선: 형상 점(x, y) → 꺾임(tx, ty) → 밑줄 위 글자."""
    right = tx >= x
    w = max(len(txt), len(sub or "") * 1.4) * tsize * 0.55 + 1.5
    L(ax, [x, tx], [y, ty], 0.18)
    L(ax, [tx, tx + (w if right else -w)], [ty, ty], 0.18)
    arrowhead(ax, x, y, math.degrees(math.atan2(y - ty, x - tx)), 2.2)
    T(ax, tx + (0.8 if right else -0.8), ty + 0.8, txt, tsize, "left" if right else "right")
    if sub:
        T(ax, tx + (0.8 if right else -0.8), ty - 1.0, sub, tsize * 0.8, "left" if right else "right", "top")


def crosses(g, me, a, b, tp, S):
    """종이 좌표 선분 a→b 가 자기 말고 다른 구멍(원·장공)을 지나는지."""
    seg = sg.LineString([a, b])
    for h in g["holes"]:
        if h is me:
            continue
        if h["kind"] == "원":
            shp = sg.Point(tp(*h["c"])).buffer(h["d"] / 2 * S + 0.5)
        else:
            shp = sg.Polygon([tp(x, y) for x, y in poly_points(h["pts"], 3.0)]).buffer(0.5)
        if seg.intersects(shp):
            return True
    return False


def datum(ax, x, y, side, label):
    """데이텀 삼각형 + 네모 문자. side: 'left' / 'bottom' (형상 바깥 방향)."""
    s = 1.7
    if side == "left":
        ax.add_patch(Polygon([(x, y - s), (x, y + s), (x - s * 1.5, y)], closed=True, fc=INK, ec=INK, lw=0.2))
        L(ax, [x - s * 1.5, x - 6], [y, y], 0.18)
        box(ax, x - 11, y - 2.5, 5, 5, 0.25); T(ax, x - 8.5, y - 1.3, label, 3.0, "center", style="normal")
    else:
        ax.add_patch(Polygon([(x - s, y), (x + s, y), (x, y - s * 1.5)], closed=True, fc=INK, ec=INK, lw=0.2))
        L(ax, [x, x], [y - s * 1.5, y - 6], 0.18)
        box(ax, x - 2.5, y - 11, 5, 5, 0.25); T(ax, x, y - 9.8, label, 3.0, "center", style="normal")


def flatness_frame(ax, x, y, val, tsize=3.0):
    """평면도 공차 기입틀 ▱ | val."""
    h, w1, w2 = 5.0, 6.0, 3 + len(val) * 1.9
    box(ax, x, y, w1 + w2, h, 0.25); L(ax, [x + w1, x + w1], [y, y + h], 0.25)
    L(ax, [x + 1.2, x + 3.8, x + 4.8, x + 2.2, x + 1.2], [y + 1.5, y + 1.5, y + 3.5, y + 3.5, y + 1.5], 0.25)
    T(ax, x + w1 + w2 / 2, y + 1.3, val, tsize, "center")
    return x + w1 + w2


def wrap(s, n):
    out, cur = [], ""
    for w in s.split(" "):
        cand = (cur + " " + w).strip()
        if sum(2 if ord(ch) > 0x2E80 else 1 for ch in cand) > n * 1.6 and cur:
            out.append(cur); cur = w
        else:
            cur = cand
    return out + [cur]


# ── 윤곽·표제란·개정란 ────────────────────────────────────────────────────
def sheet(ax, P, commit, today, rows, scale_txt, dwg, title1, title2="MICRODUCK DYNAMIXEL v1.0"):
    ax.set_xlim(0, PW); ax.set_ylim(0, PH); ax.axis("off")
    box(ax, 10, 10, PW - 20, PH - 20, 0.7)
    T(ax, PW - 4.5, PH - 12, "A3(297x420)", 2.5, "right", "center", rot=90)
    T(ax, PW - 4.5, 12, "THIS DRAWING IS PART OF lsk0522/microduck (CC BY-NC-SA 4.0, BASED ON POLLEN ROBOTICS "
      "MICRODUCK). NOT FOR COMMERCIAL USE.", 2.0, "left", "center", rot=90)
    finish_sym(ax, 17, PH - 17, GEN_FINISH, 4.4)

    RH, nrow = 4.6, 9
    X0, Y0 = PW - 10 - 250, 10
    xf, xg, xm = X0, X0 + 30, X0 + 70
    # 다듬질 기호표
    box(ax, xf, Y0, 30, RH * nrow, 0.5)
    T(ax, xf + 15, Y0 + RH * 8 + 1.2, "CLASS OF FINISH", 2.4, "center", style="normal")
    L(ax, [xf, xf + 30], [Y0 + RH * 8] * 2, 0.25)
    L(ax, [xf + 15, xf + 15], [Y0 + RH * 3, Y0 + RH * 8], 0.25)
    for k, (sym, ra) in enumerate([("~", "-"), (1, "50 S"), (2, "12.5 S"), (3, "3.2 S"), (4, "0.8 S")]):
        yy = Y0 + RH * (7 - k)
        L(ax, [xf, xf + 30], [yy, yy], 0.25)
        if sym == "~":
            T(ax, xf + 7.5, yy + 1.0, "~", 3.2, "center", style="normal")
        else:
            finish_sym(ax, xf + 7.5 - sym * 1.3, yy + RH - 1.0, sym, 2.6)
        T(ax, xf + 22.5, yy + 1.1, ra, 2.6, "center")
    L(ax, [xf, xf + 30], [Y0 + RH * 3] * 2, 0.25)
    cx, cy = xf + 9, Y0 + RH * 1.5                       # 3각법 기호
    L(ax, [cx - 5, cx + 3.5, cx + 3.5, cx - 5, cx - 5], [cy - 2, cy - 3.4, cy + 3.4, cy + 2, cy - 2], 0.25)
    L(ax, [cx - 6.5, cx + 5], [cy, cy], 0.13, CL)
    c2 = xf + 22
    for r in (1.6, 3.4):
        ax.add_patch(Circle((c2, cy), r, fill=False, lw=0.25 * 2.835, ec=INK))
    L(ax, [c2 - 5, c2 + 5], [cy, cy], 0.13, CL); L(ax, [c2, c2], [cy - 5, cy + 5], 0.13, CL)
    # 보통 공차표
    box(ax, xg, Y0, 40, RH * nrow, 0.5)
    T(ax, xg + 20, Y0 + RH * 8 + 1.2, "GENERAL TOL.(MACHINE)", 2.3, "center", style="normal")
    L(ax, [xg, xg + 40], [Y0 + RH * 8] * 2, 0.25)
    L(ax, [xg + 29, xg + 29], [Y0, Y0 + RH * 8], 0.25)
    T(ax, xg + 14.5, Y0 + RH * 7 + 1.2, "NOMINAL DIM.(MM)", 2.2, "center", style="normal")
    T(ax, xg + 34.5, Y0 + RH * 7 + 1.2, "TOL.", 2.2, "center", style="normal")
    gt = [("OVER 0.5", "UNDER 6", "±0.1"), ("6", "30", "±0.2"), ("30", "120", "±0.3"), ("120", "315", "±0.5"),
          ("315", "1000", "±0.8"), ("1000", "2000", "±1.2"), ("OVER 2000", None, "±1.5")]
    for k, (a, b, t) in enumerate(gt):
        yy = Y0 + RH * (6 - k)
        L(ax, [xg, xg + 40], [yy + RH, yy + RH], 0.25)
        if b:
            L(ax, [xg + 14.5, xg + 14.5], [yy, yy + RH], 0.25)
            T(ax, xg + 7.2, yy + 1.1, a, 2.4, "center"); T(ax, xg + 21.8, yy + 1.1, b, 2.4, "center")
        else:
            T(ax, xg + 14.5, yy + 1.1, a, 2.4, "center")
        T(ax, xg + 34.5, yy + 1.1, t, 2.4, "center")
    # 본표: 부품 줄(들) + 항목 이름 줄 + 표제 6줄
    cols = [0, 12, 70, 102, 114, 150, 180]
    lab = ["NO", "DESCRIPTION", "MATERIAL", "Q'TY", "SIZE", "REMARKS"]
    ytb = Y0 + RH * 6
    top = ytb + RH * (1 + len(rows))
    box(ax, xm, Y0, 180, top - Y0, 0.5)
    L(ax, [xm, xm + 180], [ytb, ytb], 0.5)
    for j in range(1, 6):
        L(ax, [xm + cols[j]] * 2, [ytb, top], 0.25)
    for j in range(6):
        T(ax, xm + (cols[j] + cols[j + 1]) / 2, ytb + 1.1, lab[j], 2.3, "center", style="normal")
    for r_i, r in enumerate(rows):
        y1 = ytb + RH * (1 + r_i)
        L(ax, [xm, xm + 180], [y1, y1], 0.25)
        for j, v in enumerate(r):
            if j == 1:
                T(ax, xm + cols[1] + 2, y1 + 1.0, str(v), 3.0, "left", weight="bold")
            else:
                T(ax, xm + (cols[j] + cols[j + 1]) / 2, y1 + 1.0, str(v), {4: 2.6, 5: 2.1}.get(j, 3.0), "center", weight="bold")
    xs, xt = xm + 40, xm + 96
    L(ax, [xs, xs], [Y0 + RH * 2, ytb], 0.25)
    L(ax, [xt, xt], [Y0, ytb], 0.5)
    L(ax, [xm, xt], [Y0 + RH * 2] * 2, 0.25)
    T(ax, xm + 20, Y0 + RH * 4.3, "MICRODUCK", 3.4, "center", "center", weight="bold", style="normal")
    T(ax, xm + 20, Y0 + RH * 2.8, "lsk0522/microduck", 2.3, "center", "center")
    sw = (xt - xs) / 3
    L(ax, [xs, xt], [ytb - RH] * 2, 0.25)
    for k, s in enumerate(["DESIGNED", "CHECKED", "APPROVED"]):
        if k:
            L(ax, [xs + sw * k] * 2, [Y0 + RH * 2, ytb], 0.25)
        T(ax, xs + sw * (k + 0.5), ytb - RH + 1.1, s, 2.3, "center", style="normal")
    T(ax, xs + sw * 0.5, Y0 + RH * 3.6, "LSK", 3.0, "center"); T(ax, xs + sw * 0.5, Y0 + RH * 2.4, today, 2.0, "center")
    cu = [0, 10, 22, 32, 44, 54, 96]
    for k in range(1, 6):
        L(ax, [xm + cu[k]] * 2, [Y0, Y0 + RH * 2], 0.25)
    for k, (s, big) in enumerate([("UNIT", False), ("MM", True), ("SCALE", False), (scale_txt, True),
                                   ("REF.\nNO", False), (commit, True)]):
        T(ax, xm + (cu[k] + cu[k + 1]) / 2, Y0 + RH, s, (4.0 if k != 5 else 3.0) if big else 2.1, "center", "center",
          weight="bold" if big else "normal", style=None if big else "normal")
    L(ax, [xt, xm + 180], [Y0 + RH * 2] * 2, 0.25)
    L(ax, [xt + 12, xt + 12], [Y0, ytb], 0.25)
    T(ax, xt + 6, Y0 + RH * 4, "TITLE", 2.3, "center", "center", style="normal")
    T(ax, xt + 6, Y0 + RH, "DWG.\nNO", 2.2, "center", "center", style="normal")
    T(ax, xt + 48, Y0 + RH * 5.0, title1, 4.6 if len(title1) < 20 else 4.0, "center", "center")
    L(ax, [xt + 15, xm + 177], [Y0 + RH * 4.0] * 2, 0.18)
    T(ax, xt + 48, Y0 + RH * 3.0, title2, 3.8, "center", "center")
    T(ax, xt + 44, Y0 + RH, dwg, 5.0, "center", "center")
    L(ax, [xm + 160, xm + 160], [Y0, Y0 + RH * 2], 0.25)
    T(ax, xm + 170, Y0 + RH, rev_list(P)[-1][0], 4.0, "center", "center")
    # 개정란
    revs = rev_list(P)
    nr = max(2, len(revs))
    rx, rw = 10, 130
    rc = [0, 12, 82, 106, 130]
    box(ax, rx, 10, rw, RH * (nr + 1), 0.5)
    for k in range(1, nr + 1):
        L(ax, [rx, rx + rw], [10 + RH * k] * 2, 0.25)
    for k in (1, 2, 3):
        L(ax, [rx + rc[k]] * 2, [10, 10 + RH * (nr + 1)], 0.25)
    for k, s in enumerate(["NO", "REVISION", "DATE", "APPROVED"]):
        T(ax, rx + (rc[k] + rc[k + 1]) / 2, 10 + 1.1, s, 2.3, "center", style="normal")
    for k, (lt, txt, day) in enumerate(revs, start=1):
        ax.add_patch(Polygon([(rx + 3.4, 10 + RH * k + 0.8), (rx + 8.6, 10 + RH * k + 0.8), (rx + 6, 10 + RH * (k + 1) - 0.5)],
                             closed=True, fill=False, ec=INK, lw=0.25 * 2.835))
        T(ax, rx + 6, 10 + RH * k + 1.2, lt, 1.8, "center", style="normal")
        T(ax, rx + 14, 10 + RH * k + 1.1, txt, 2.4)
        T(ax, rx + 94, 10 + RH * k + 1.1, day, 2.3, "center")


def rev_list(P):
    """개정 이력 (A 최초 + 부품별/공통). P=None 이면 표지용 묶음."""
    a = [("A", "최초 작성 · 재질 A5052-H32 → A6061-T6", "2026-12-12")]
    common = ("M2 구멍 Ø2.2 +0.1/0 (한쪽 틈 0.1)", "2026-12-19")
    if P is None:
        return a + [("B", "P01 무릎 여유 홈 복원", "2026-12-17"), ("C", "P01–P04 " + common[0], common[1])]
    return a + (P["revs"] if P.get("revs") else [("B",) + common])


# ── 부품 도면 1장 ─────────────────────────────────────────────────────────
def draw_plate(P, g, commit, today):
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    S, t = P["scale"], P["t"]
    mass = g["area"] * t * MAT["density"]
    size = f"{t:g}X{g['H']:.1f}X{g['W']:.1f}"
    sheet(ax, P, commit, today, [(P["item"], P["en"], MAT["code"], P["qty"], size, REMARK)],
          f"{S}/1", P["no"], P["en"])

    Wp, Hp, tp_ = g["W"] * S, g["H"] * S, t * S
    ox = 64 + max(0, (170 - Wp) / 2)
    oy = 86 + max(0, (150 - Hp - tp_ - 28) / 2)
    tp = lambda x, y: (ox + S * x, oy + S * y)  # noqa: E731
    pts_out = g["ext"]

    # 정면도
    out = [tp(x, y) for x, y in poly_points(g["outline"], 1.0)]
    ax.add_patch(Polygon(out, closed=True, fill=False, ec=INK, lw=0.5 * 2.835))
    for h in g["holes"]:
        if h["kind"] == "원":
            cx, cy = tp(*h["c"])
            ax.add_patch(Circle((cx, cy), h["d"] / 2 * S, fill=False, ec=INK, lw=0.5 * 2.835))
            r = h["d"] / 2 * S + 2.5
            L(ax, [cx - r, cx + r], [cy, cy], 0.13, CL); L(ax, [cx, cx], [cy - r, cy + r], 0.13, CL)
        else:
            ax.add_patch(Polygon([tp(x, y) for x, y in poly_points(h["pts"], 2.0)], closed=True, fill=False, ec=INK,
                                 lw=0.5 * 2.835))
            (x1, y1), (x2, y2) = tp(*h["c1"]), tp(*h["c2"])
            a = math.atan2(y2 - y1, x2 - x1); e = h["w"] / 2 * S + 2.5
            L(ax, [x1 - e * math.cos(a), x2 + e * math.cos(a)], [y1 - e * math.sin(a), y2 + e * math.sin(a)], 0.13, CL)
            for (qx, qy) in ((x1, y1), (x2, y2)):
                L(ax, [qx - e * math.sin(a), qx + e * math.sin(a)], [qy + e * math.cos(a), qy - e * math.cos(a)], 0.13, CL)

    # 두께를 보이는 투상: 높이가 낮으면 평면도(위), 높으면 우측면도(오른쪽) — 3각법
    side = Hp > 125
    if not side:
        ty0 = oy + Hp + 24
        vrect = (ox, ty0, Wp, tp_)
        box(ax, ox, ty0, Wp, tp_, 0.5)
        for h in g["holes"]:
            xsl = ([h["c"][0] - h["d"] / 2, h["c"][0] + h["d"] / 2] if h["kind"] == "원"
                   else [min(p[0] for p in poly_points(h["pts"], 2.0)), max(p[0] for p in poly_points(h["pts"], 2.0))])
            for xx in xsl:
                L(ax, [ox + S * xx] * 2, [ty0, ty0 + tp_], 0.18, HID)
        dim_v(ax, ty0, ty0 + tp_, ox + Wp + 7, f"{t:g}", ext_from=(ox + Wp, ox + Wp), inside=tp_ > 8)
        fx0 = ox + Wp * 0.3
        fx = flatness_frame(ax, fx0, ty0 + tp_ + 6, "0.1")
        L(ax, [fx0 + 3, fx0 + 3], [ty0 + tp_ + 6, ty0 + tp_ + 2.2], 0.18)
        arrowhead(ax, fx0 + 3, ty0 + tp_, 270, 2.2)
        T(ax, fx + 2, ty0 + tp_ + 7.2, "판 면 전체", 2.5)
        view_keep = sg.box(ox - 2, ty0 - 2, ox + Wp + 12, ty0 + tp_ + 13)
    else:
        sx0 = ox + Wp + 16
        ty0 = PH                                   # 위쪽 평면도 없음
        box(ax, sx0, oy, tp_, Hp, 0.5)
        for h in g["holes"]:
            ysl = ([h["c"][1] - h["d"] / 2, h["c"][1] + h["d"] / 2] if h["kind"] == "원"
                   else [min(p[1] for p in poly_points(h["pts"], 2.0)), max(p[1] for p in poly_points(h["pts"], 2.0))])
            for yy in ysl:
                L(ax, [sx0, sx0 + tp_], [oy + S * yy] * 2, 0.18, HID)
        yt = oy + Hp + 6
        L(ax, [sx0, sx0], [oy + Hp + 1, yt + 1.5], 0.18); L(ax, [sx0 + tp_, sx0 + tp_], [oy + Hp + 1, yt + 1.5], 0.18)
        L(ax, [sx0 - 6, sx0 + tp_ + 6], [yt, yt], 0.18)
        arrowhead(ax, sx0, yt, 0); arrowhead(ax, sx0 + tp_, yt, 180)
        T(ax, sx0 + tp_ + 7, yt - 1.2, f"{t:g}", 3.0)
        fx = flatness_frame(ax, sx0 + tp_ + 6, oy + Hp * 0.75, "0.1")
        L(ax, [sx0 + tp_ + 6, sx0 + tp_ + 2.2], [oy + Hp * 0.75 + 2.5] * 2, 0.18)
        arrowhead(ax, sx0 + tp_, oy + Hp * 0.75 + 2.5, 180, 2.2)
        T(ax, sx0 + tp_ + 6, oy + Hp * 0.75 - 4, "판 면 전체", 2.5)
        view_keep = sg.box(sx0 - 3, oy - 3, fx + 3, oy + Hp + 12)

    # 누진 치수 (기점 = 외곽 왼쪽 아래 = 데이텀 A·B 교점)
    xs = [h["c"][0] for h in g["holes"]] + [0, g["W"]] + P.get("dimx", [])   # dimx/dimy: 외곽 홈 모서리
    ys = [h["c"][1] for h in g["holes"]] + [0, g["H"]] + P.get("dimy", [])
    featx = {round(h["c"][0], 2): tp(*h["c"])[1] - (h["d"] / 2 if h["kind"] == "원" else h["w"] / 2) * S
             for h in g["holes"]}
    featy = {round(h["c"][1], 2): tp(*h["c"])[0] - (h["d"] / 2 if h["kind"] == "원" else h["w"] / 2) * S
             for h in g["holes"]}
    featx.setdefault(0.0, oy + S * min(p[1] for p in pts_out if p[0] < 0.05))
    featx.setdefault(round(g["W"], 2), oy + S * min(p[1] for p in pts_out if p[0] > g["W"] - 0.05))
    featy.setdefault(0.0, ox + S * min(p[0] for p in pts_out if p[1] < 0.05))
    featy.setdefault(round(g["H"], 2), ox + S * min(p[0] for p in pts_out if p[1] > g["H"] - 0.05))
    for v in P.get("dimx", []):
        featx.setdefault(round(v, 2), oy + S * min(p[1] for p in pts_out if abs(p[0] - v) < 0.05))
    for v in P.get("dimy", []):
        featy.setdefault(round(v, 2), ox + S * min(p[0] for p in pts_out if abs(p[1] - v) < 0.05))
    running_dim(ax, xs, lambda v: ox + S * v, oy - 14, "x", featx)
    running_dim(ax, ys, lambda v: oy + S * v, ox - 14, "y", featy)
    dim_h(ax, ox, ox + Wp, oy - 31, fmt(g["W"]), ext_from=(oy - 19, oy - 19))
    dim_v(ax, oy, oy + Hp, ox - 33, fmt(g["H"]), ext_from=(ox - 21, ox - 21))
    segs = []
    o = g["outline"]
    for i in range(len(o)):
        (x1, y1, b1), (x2, y2, _) = o[i], o[(i + 1) % len(o)]
        if abs(b1) < 1e-9 and math.hypot(x2 - x1, y2 - y1) > 3:
            segs.append(((x1, y1), (x2, y2)))
    sa = min((q for q in segs if abs(q[1][0] - q[0][0]) < 0.15 * abs(q[1][1] - q[0][1])), key=lambda q: (q[0][0] + q[1][0]))
    sbs = [q for q in segs if abs(q[1][1] - q[0][1]) < 0.15 * abs(q[1][0] - q[0][0]) and q[0][1] + q[1][1] < 1.0]
    sb = sbs[0] if sbs else None
    def far_frac(sg_, vals, k):                          # 변 위에서 치수 보조선(구멍 위치)과 가장 먼 자리
        fr = [0.2 + 0.05 * i for i in range(13)]
        return max(fr, key=lambda f: min(abs(sg_[0][k] + (sg_[1][k] - sg_[0][k]) * f - v) for v in vals))
    fa = far_frac(sa, ys, 1)
    fb = far_frac(sb, xs, 0) if sb else 0.5
    ax_, ay_ = sa[0][0] + (sa[1][0] - sa[0][0]) * fa, sa[0][1] + (sa[1][1] - sa[0][1]) * fa
    datum(ax, *tp(ax_, ay_), "left", "A")
    if sb:                                                # 아래가 곡선뿐이면 B 없음 (기점은 외접 사각형 왼쪽 아래)
        bx_, by_ = sb[0][0] + (sb[1][0] - sb[0][0]) * fb, sb[0][1] + (sb[1][1] - sb[0][1]) * fb
        datum(ax, *tp(bx_, by_), "bottom", "B")

    # 구멍 지시·외곽 R: 후보 자리(오른쪽 열, 위 두 줄) 중 지시선이 다른 구멍·지시선·글자를 덜 지나는 곳 (탐욕 배치)
    part_poly = sg.Polygon(out)
    hole_shapes = []
    for h in g["holes"]:
        if h["kind"] == "원":
            hole_shapes.append((h, sg.Point(tp(*h["c"])).buffer(h["d"] / 2 * S + 0.4)))
        else:
            hole_shapes.append((h, sg.Polygon([tp(x, y) for x, y in poly_points(h["pts"], 3.0)]).buffer(0.4)))
    keep_out = [view_keep,                                                    # 평면도·측면도 + 평면도 공차
                sg.box(285, 150, PW, PH), sg.box(0, 0, PW, 60), sg.box(0, 0, ox - 3, PH)]
    placed_boxes, placed_lines = [], []
    items = []
    groups = {}
    for h in g["holes"]:
        key = ("원", round(h["d"], 2)) if h["kind"] == "원" else ("장공", round(h["w"], 1), round(h["L"], 1))
        groups.setdefault(key, []).append(h)
    for key, hs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        n = len(hs)
        if key[0] == "원":
            d = key[1]
            tol = (" " + HOLE_TOL[round(d, 1)]) if round(d, 1) in HOLE_TOL else ""
            txt = (f"{n}-" if n > 1 else "") + f"Ø{fmt(d)}{tol} THRU"
            sub = "베어링 외륜 받침" if round(d, 1) == 19.0 else ("M2 볼트" if d < 3 else None)
        else:
            txt, sub = (f"{n}-" if n > 1 else "") + f"{fmt(key[1])}X{fmt(key[2])} SLOT THRU", None
        items.append(dict(kind="hole", txt=txt, sub=sub, hs=hs))
    rg = {}
    for a_ in g["arcs"]:
        rg.setdefault(round(a_["r"], 2), []).append(a_)
    for r_, grp in rg.items():
        items.append(dict(kind="R", txt=f"R{fmt(grp[0]['r'])}" + (f" ({len(grp)}곳)" if len(grp) > 1 else ""), sub=None, arcs=grp))

    colx = (view_keep.bounds[2] + 6) if side else ox + Wp + 12
    cands = [(colx, y) for y in [oy + 2 + 6.5 * k for k in range(int((Hp + 10) / 6.5) + 1)]]
    cands += [(x, y) for y in (oy + Hp + 7, oy + Hp + 14) for x in [ox - 4 + 9 * k for k in range(int(Wp / 9) + 1)]]

    def attach(it, inst, ax_, ay_):
        if it["kind"] == "R":
            a_ = inst
            return tp(a_["c"][0] + a_["r"] * math.cos(a_["mid"]), a_["c"][1] + a_["r"] * math.sin(a_["mid"]))
        h = inst
        if h["kind"] == "원":
            cx, cy = tp(*h["c"]); r = h["d"] / 2 * S
            an = math.atan2(ay_ - cy, ax_ - cx)
            return cx + r * math.cos(an), cy + r * math.sin(an)
        ring = sg.Polygon([tp(x, y) for x, y in poly_points(h["pts"], 3.0)]).exterior
        q = ring.interpolate(ring.project(sg.Point(ax_, ay_)))
        return q.x, q.y

    items = [i for i in items if i["kind"] == "R"] + [i for i in items if i["kind"] == "hole"]
    for it in items:
        best = None
        tw = max(len(it["txt"]) * 3.0 * 0.66, len(it["sub"] or "") * 2.4 * 1.15) + 4.0
        for inst in (it["hs"] if it["kind"] == "hole" else it["arcs"]):
            for (cx_, cy_) in cands:
                px, py = attach(it, inst, cx_, cy_)
                right = cx_ >= px
                tb = sg.box(cx_ if right else cx_ - tw, cy_ - (4.2 if it["sub"] else 0.8), (cx_ + tw) if right else cx_, cy_ + 4.2)
                seg = sg.LineString([(px, py), (cx_, cy_)])
                cost = seg.length
                ang = abs(math.degrees(math.atan2(cy_ - py, cx_ - px)))
                if min(ang, 180 - ang) < 12:
                    cost += 40
                for hh, shp in hole_shapes:
                    if it["kind"] == "hole" and hh is inst:
                        continue
                    if seg.intersects(shp):
                        cost += 1000
                if it["kind"] == "R" and seg.length > 1 and sg.LineString([(px + (cx_ - px) * 0.05, py + (cy_ - py) * 0.05), (cx_, cy_)]).intersects(part_poly):
                    cost += 800
                for ln in placed_lines:
                    if seg.crosses(ln):
                        cost += 400
                    if tb.intersects(ln):
                        cost += 1000
                for bx_ in placed_boxes + keep_out:
                    if tb.intersects(bx_):
                        cost += 1000
                for bx_ in placed_boxes + [view_keep]:
                    if seg.intersects(bx_):
                        cost += 1000
                if tb.intersects(part_poly):
                    cost += 1000
                if best is None or cost < best[0]:
                    best = (cost, px, py, cx_, cy_, tb, seg)
        _, px, py, cx_, cy_, tb, seg = best
        placed_boxes.append(tb.buffer(0.8)); placed_lines.append(seg)
        leader(ax, px, py, cx_, cy_, it["txt"], it["sub"], tsize=3.0 if it["kind"] == "hole" else 2.8)

    # NOTES (오른쪽 위)
    nx, ny = 300, PH - 20
    T(ax, nx, ny, "NOTES", 3.4, weight="bold", style="normal")
    notes = [f"재질 {MAT['code']} t{t:g} 판재, 레이저 절단 (워터젯 가능). 기준 DXF: {P['part']}.dxf",
             "치수 기점 ○ = 외형에 외접하는 사각형의 왼쪽 아래 (DXF 원점).",
             "지시 없는 치수 공차는 보통 공차표 (구멍 위치 ±0.1).",
             "모든 모서리 거스러미 제거 (C0.2 이하).",
             f"표면처리 {REMARK} (막 두께 10–15 µm, 구멍 지름은 처리 후 치수).",
             f"수량 {P['qty']}" + (" — 같은 판 (반대쪽은 뒤집어서 조립)." if P["qty"] > 1 else "."),
             f"질량 {mass:.2f} g/장 (계산)."] + P["extra"] + [
             f"대체 {ALT['code']} 같은 치수 가능: {g['area'] * t * ALT['density']:.1f} g/장 (약 2.9배). 다리 질량 분포가 바뀌어 권장하지 않음."]
    yy = ny - 6.5
    for k, s in enumerate(notes):
        for j, line in enumerate(wrap(f"{k + 1}. {s}", 40)):
            T(ax, nx + (3.0 if j else 0), yy, line, 2.5); yy -= 4.0
    T(ax, nx, yy - 2, f"쓰는 곳: {P['ko']} — 조립 가이드 {P['step']}", 2.5)
    return fig, mass


# ── 부품표 (P00) ─────────────────────────────────────────────────────────
def draw_cover(items, commit, today):
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    rows = [(P["item"], P["en"], MAT["code"], P["qty"], f"{P['t']:g}X{g['H']:.1f}X{g['W']:.1f}", REMARK)
            for P, g, m in items]
    sheet(ax, None, commit, today, rows, "1/1", "MD-DXL-P00", "PLATE PARTS LIST")
    T(ax, 30, PH - 32, "PLATE PARTS LIST — 판재 가공 부품표", 6.0, weight="bold", style="normal")
    T(ax, 30, PH - 40, f"레이저 절단 4종 7장. 재질 {MAT['code']} (A5052-H32 에서 바꿈, 대체 {ALT['code']}). 견적 때 DXF 4개와 이 도면 묶음을 보낸다.", 3.0)
    hdr = ["NO", "DWG. NO", "DESCRIPTION", "품명", "Q'TY", "t", "외형 (mm)", "구멍", "질량/장", f"{ALT['code']} 이면", "조립 단계"]
    cw = [10, 26, 48, 34, 12, 10, 32, 12, 22, 24, 34]
    x0, y = 30, PH - 48
    nrow = len(items) + 1
    box(ax, x0, y - 6 * nrow, sum(cw), 6 * nrow, 0.5)
    xx = x0
    for c, w in zip(hdr, cw):
        T(ax, xx + w / 2, y - 4.2, c, 2.6, "center", style="normal"); xx += w
        L(ax, [xx, xx], [y, y - 6 * nrow], 0.25)
    for k, (P, g, m) in enumerate(items):
        yy = y - 6 * (k + 1)
        L(ax, [x0, x0 + sum(cw)], [yy, yy], 0.5 if k == 0 else 0.25)
        vals = [P["item"], P["no"], P["en"], P["ko"], P["qty"], f"{P['t']:g}", f"{g['W']:.2f} X {g['H']:.2f}",
                len(g["holes"]), f"{m:.2f} g", f"{g['area'] * P['t'] * ALT['density']:.1f} g", P["step"]]
        xx = x0
        for v, w in zip(vals, cw):
            T(ax, xx + w / 2, yy - 4.3, str(v), 2.8, "center"); xx += w
    tot = sum(P["qty"] * m for P, g, m in items)
    tot2 = sum(P["qty"] * g["area"] * P["t"] * ALT["density"] for P, g, m in items)
    leg = sum(P["qty"] * g["area"] * P["t"] * (ALT["density"] - MAT["density"]) for P, g, m in items if P["item"] in (1, 3))
    yb = y - 6 * nrow - 7
    T(ax, x0, yb, f"합계 7장 {MAT['code']} {tot:.1f} g.  {ALT['code']} 이면 {tot2:.1f} g (+{tot2 - tot:.1f} g, 그중 다리 쪽 +{leg:.1f} g).", 3.0)
    T(ax, x0, yb - 6, "가공 조건 (레이저, 6061-T6·STS304 공통): 구멍 Ø ≥ t, 구멍 테두리 ≥ 1.5t, 웹 ≥ t, 안쪽 모서리 R ≥ 0.5 — 4종 모두 만족.", 3.0)
    T(ax, x0, yb - 16, "1 : 1 — A3 100 % 로 인쇄해 50 mm 자로 배율을 확인한 뒤 실물·서보에 대어 본다", 3.4, weight="bold", style="normal")
    x, ybase = x0 + 2, yb - 26 - max(g["H"] for P, g, m in items)
    for P, g, m in items:
        ax.add_patch(Polygon([(x + p[0], ybase + p[1]) for p in poly_points(g["outline"], 1.0)], closed=True, fill=False,
                             ec=INK, lw=0.4 * 2.835))
        for h in g["holes"]:
            if h["kind"] == "원":
                ax.add_patch(Circle((x + h["c"][0], ybase + h["c"][1]), h["d"] / 2, fill=False, ec=INK, lw=0.3 * 2.835))
            else:
                ax.add_patch(Polygon([(x + px, ybase + py) for px, py in poly_points(h["pts"], 3.0)], closed=True,
                                     fill=False, ec=INK, lw=0.3 * 2.835))
        T(ax, x, ybase - 5, f"{P['item']}. {P['en']} ×{P['qty']}", 2.6)
        x += max(g["W"], len(f"{P['item']}. {P['en']} ×{P['qty']}") * 1.75) + 10
    sx, sy = x + 6, ybase
    L(ax, [sx, sx + 50], [sy, sy], 0.35)
    for k in range(6):
        L(ax, [sx + 10 * k] * 2, [sy, sy + (2.5 if k % 5 == 0 else 1.5)], 0.25)
    T(ax, sx + 52, sy - 0.8, "50 mm", 2.8)
    return fig


def main():
    vdir = Path(sys.argv[1])
    commit = sys.argv[2] if len(sys.argv) > 2 else "-"
    today = datetime.date.today().isoformat()
    figs, out = [], []
    for P in PLATES:
        g = plate_geom(vdir / "parts" / P["part"], P["part"])
        fig, m = draw_plate(P, g, commit, today)
        fig.savefig(vdir / "parts" / P["part"] / f"{P['part']}.pdf")
        figs.append(fig); out.append((P, g, m))
        print(f"{P['part']}: {g['W']:.2f} x {g['H']:.2f}, holes {len(g['holes'])}, {m:.2f} g ({MAT['code']})")
    cover = draw_cover(out, commit, today)
    (vdir / "drawings").mkdir(exist_ok=True)
    with PdfPages(vdir / "drawings" / "plates_drawing_set.pdf") as pdf:
        pdf.savefig(cover)
        for f in figs:
            pdf.savefig(f)
    print("→", vdir / "drawings" / "plates_drawing_set.pdf")


if __name__ == "__main__":
    main()
