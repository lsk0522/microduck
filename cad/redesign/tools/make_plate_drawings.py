"""판재 가공 도면 (PDF): 주문용 DXF를 그대로 읽어 치수·구멍표·외곽표·두께·주기·표제란을 그린다.

    python cad/redesign/tools/make_plate_drawings.py <버전 폴더> [커밋]
    예) python cad/redesign/tools/make_plate_drawings.py cad/redesign/dynamixel/v1.0 f7ed33d

입력: <버전 폴더>/parts/<part>/<part>.dxf  (make_plate_outputs.py 가 만든 주문 파일 — 도면의 유일한 기준)
출력: <버전 폴더>/parts/<part>/<part>.pdf  (부품 도면 1장)
      <버전 폴더>/drawings/plates_drawing_set.pdf  (표지 + 부품 4장, 표지에 1:1 확인용 외곽)
A4 가로, 척도대로 그림 (100 % 인쇄 시 자로 잴 수 있음). 글꼴: Noto Sans CJK KR (없으면 Malgun Gothic).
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
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import PathPatch, Polygon, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from matplotlib import font_manager  # noqa: E402

_have = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = [f for f in ("Noto Sans CJK KR", "Noto Sans CJK JP", "Malgun Gothic", "AppleGothic")
                               if f in _have] + ["DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 3   # Noto CJK 는 CFF(OTF) — Type 42 로 넣으면 일부 뷰어에서 깨짐

DENSITY = 2.68e-3            # g/mm³, 5052
PW, PH = 297.0, 210.0        # A4 가로 (mm)
INK, THIN, FILL = "#111", "#333", "#e4e8ee"
BLUE = "#1f5fbf"

# 부품별 정보 (PLATES.md, 조립 가이드)
PLATES = [
    dict(part="upper_leg_rigidity_plate", no="MD-DXL-P01", ko="허벅지 보강판", qty=2, t=1.0, scale=2, step="3단계 허벅지",
         use="허벅지 바깥면, 고관절 피치·무릎 서보 프레임을 잇는다",
         extra=["Ø19 구멍 2개 = 고관절 피치·무릎 축 (베어링 16×22×4 외륜 받침).",
                "M2 구멍 4개 = XL330 프레임 관통 구멍과 동심 → XL330 동봉 M2×6 탭볼트.",
                "장공 2개는 경량용 (치수 공차 ±0.2 허용)."]),
    dict(part="trunk_base", no="MD-DXL-P02", ko="몸통 바닥판", qty=1, t=1.0, scale=2, step="5단계 몸통",
         use="몸통 바닥, 좌·우 고관절 요 서보 아래",
         extra=["Ø19 구멍 2개 = 좌·우 고관절 요 축 (베어링 16×22×4 외륜 받침).",
                "M2 구멍 4개: M2×6 ×2 (서보) + M2×8 ×2 (power_support·서보 관통).",
                "장공 1개는 배선·경량용."]),
    dict(part="bearing_roll", no="MD-DXL-P03", ko="고관절 롤 베어링판", qty=2, t=1.0, scale=3, step="7단계 고관절 롤",
         use="고관절 롤 서보 반대편 축 받침 (좌·우 같은 판)",
         extra=["Ø19 구멍 = 고관절 롤 축 (베어링 16×22×4 외륜 받침).",
                "M2 구멍 4개: M2×6 ×2 (서보) + M2×4 ×2 (yaw2roll 출력물 파일럿 Ø2.05)."]),
    dict(part="neck", no="MD-DXL-P04", ko="목 옆판", qty=2, t=2.0, scale=4, step="9단계 목",
         use="목 피치·머리 피치 서보 2개를 양옆에서 잇는다",
         extra=["M2 구멍 4개 = 두 서보 프레임 관통 구멍과 동심 → M2×6 ×4 (판 1장)."]),
]
HOLE_TOL = {2.2: "±0.10", 2.3: "±0.10", 19.0: "±0.40 (18.6–19.4)"}


# ── DXF 읽기 ─────────────────────────────────────────────────────────────
def bulge_arc(p, q, b):
    """bulge 원호 → (중심, 반지름, 시작각, 쓸기각)."""
    (x1, y1), (x2, y2) = p, q
    th = 4 * math.atan(b)
    c = math.hypot(x2 - x1, y2 - y1)
    r = c / (2 * math.sin(abs(th) / 2))
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    d = math.sqrt(max(r * r - (c / 2) ** 2, 0))
    ux, uy = (x2 - x1) / c, (y2 - y1) / c
    s = 1 if (b > 0) == (abs(th) < math.pi) else -1
    cx, cy = mx - s * uy * d, my + s * ux * d
    a0 = math.atan2(y1 - cy, x1 - cx)
    return (cx, cy), r, a0, th


def poly_points(pts, step=2.0):
    out = []
    n = len(pts)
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
    """bulge=1 반원 2개 + 직선 2개 장공 → 중심, 폭, 전체 길이, 각도."""
    arcs = [(pts[i], pts[(i + 1) % 4]) for i in range(4) if abs(pts[i][2]) > 0.5]
    (a1, b1), (a2, b2) = arcs
    c1 = ((a1[0] + b1[0]) / 2, (a1[1] + b1[1]) / 2)
    c2 = ((a2[0] + b2[0]) / 2, (a2[1] + b2[1]) / 2)
    w = math.hypot(b1[0] - a1[0], b1[1] - a1[1])
    L = math.hypot(c2[0] - c1[0], c2[1] - c1[1]) + w
    ang = math.degrees(math.atan2(c2[1] - c1[1], c2[0] - c1[0])) % 180
    return ((c1[0] + c2[0]) / 2, (c1[1] + c2[1]) / 2), w, L, ang


def plate_geom(part_dir, part):
    outline, circles, slots = read_dxf(part_dir / f"{part}.dxf")
    poly = sg.Polygon(poly_points(outline, 0.5))
    for (c, d) in circles:
        poly = poly.difference(sg.Point(c).buffer(d / 2, 256))
    for s in slots:
        poly = poly.difference(sg.Polygon(poly_points(s, 0.5)))
    holes = [dict(kind="원", c=c, d=d) for c, d in circles]
    holes += [dict(kind="장공", c=si[0], w=si[1], L=si[2], ang=si[3], pts=s) for s in slots for si in [slot_info(s)]]
    holes.sort(key=lambda h: (round(h["c"][0], 1), round(h["c"][1], 1)))
    for i, h in enumerate(holes):
        h["id"] = f"H{i + 1}"
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    ext = poly_points(outline, 0.5)
    W = max(p[0] for p in ext) - min(p[0] for p in ext)
    H = max(p[1] for p in ext) - min(p[1] for p in ext)
    return dict(outline=outline, holes=holes, area=poly.area, W=W, H=H, slots=slots, xs=xs, ys=ys)


# ── 그리기 도우미 (종이 좌표 mm) ──────────────────────────────────────────
def wrap(s, n):
    """한글 폭 기준 줄바꿈 (공백에서)."""
    out, cur = [], ""
    for w in s.split(" "):
        cand = (cur + " " + w).strip()
        if sum(2 if ord(ch) > 0x2E80 else 1 for ch in cand) > n * 1.6 and cur:
            out.append(cur); cur = w
        else:
            cur = cand
    return out + [cur]


def T(ax, x, y, s, size=7, ha="left", va="baseline", color=INK, weight="normal", rot=0):
    ax.text(x, y, s, fontsize=size, ha=ha, va=va, color=color, fontweight=weight, rotation=rot)


def L(ax, xs, ys, lw=0.35, color=INK, ls="-"):
    ax.plot(xs, ys, color=color, lw=lw * 2.835, ls=ls, solid_capstyle="butt")  # lw: mm → pt


def arrow(ax, x0, y0, x1, y1, color=INK):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.12", lw=0.5, color=color,
                                shrinkA=0, shrinkB=0))


def dim_lin(ax, a, b, off, txt, horiz=True):
    """선형 치수: a, b = 종이 좌표 점, off = 치수선 위치 (horiz: y, else x)."""
    if horiz:
        (x0, y0), (x1, y1) = a, b
        L(ax, [x0, x0], [y0, off + (1.2 if off > y0 else -1.2)], 0.18, THIN)
        L(ax, [x1, x1], [y1, off + (1.2 if off > y1 else -1.2)], 0.18, THIN)
        arrow(ax, (x0 + x1) / 2, off, x0, off); arrow(ax, (x0 + x1) / 2, off, x1, off)
        T(ax, (x0 + x1) / 2, off + 0.8, txt, 8, "center")
    else:
        (x0, y0), (x1, y1) = a, b
        L(ax, [x0, off + (1.2 if off > x0 else -1.2)], [y0, y0], 0.18, THIN)
        L(ax, [x1, off + (1.2 if off > x1 else -1.2)], [y1, y1], 0.18, THIN)
        arrow(ax, off, (y0 + y1) / 2, off, y0); arrow(ax, off, (y0 + y1) / 2, off, y1)
        T(ax, off - 0.8, (y0 + y1) / 2, txt, 8, "center", "bottom", rot=90)


def spread(vals, gap):
    """가까운 값들의 글자 위치를 gap 이상 벌린다 (가운데 정렬 유지)."""
    pos = list(vals)
    for _ in range(200):
        moved = False
        for i in range(1, len(pos)):
            if pos[i] - pos[i - 1] < gap:
                d = (gap - (pos[i] - pos[i - 1])) / 2
                pos[i - 1] -= d; pos[i] += d; moved = True
        if not moved:
            break
    return pos


def ordinates(ax, vals, to_paper, base, axis, gap=3.4, feat=None):
    """세로좌표 치수. axis='x': 아래 기준선 y=base 에 x 값들, axis='y': 왼쪽 기준선 x=base 에 y 값들.
    feat: 값 → 특징점의 다른 좌표 (거기서부터 보조선)."""
    vals = sorted(set(round(v, 2) for v in vals))
    pp = [to_paper(v) for v in vals]
    tp = spread(pp, gap)
    for v, p, t in zip(vals, pp, tp):
        s = "0" if abs(v) < 1e-6 else f"{v:.2f}".rstrip("0").rstrip(".")
        f = feat.get(v) if feat else None
        if axis == "x":
            y_from = f if f is not None else base + 4
            L(ax, [p, p], [y_from, base + 1.0], 0.1, "#b0b0b0")
            L(ax, [p, p, t, t], [base + 1.0, base, base - 1.6, base - 2.4], 0.18, THIN)
            T(ax, t, base - 3.0, s, 7, "center", "top", rot=90)
        else:
            x_from = f if f is not None else base + 4
            L(ax, [x_from, base + 1.0], [p, p], 0.1, "#b0b0b0")
            L(ax, [base + 1.0, base, base - 1.6, base - 2.4], [p, p, t, t], 0.18, THIN)
            T(ax, base - 3.0, t, s, 7, "right", "center")


def table(ax, x, y, cols, rows, widths, size=6.8, rh=4.0, head_fill="#1d1d1f"):
    """왼쪽 위 (x, y) 에서 아래로. 반환: 아래 y."""
    tw = sum(widths)
    ax.add_patch(Rectangle((x, y - rh), tw, rh, fc=head_fill, ec=head_fill, lw=0))
    cx = x
    for c, w in zip(cols, widths):
        T(ax, cx + 1.2, y - rh + 1.25, c, size, color="white", weight="bold"); cx += w
    yy = y - rh
    for k, r in enumerate(rows):
        if k % 2:
            ax.add_patch(Rectangle((x, yy - rh), tw, rh, fc="#f3f4f6", ec="none"))
        cx = x
        for v, w in zip(r, widths):
            T(ax, cx + 1.2, yy - rh + 1.25, str(v), size); cx += w
        yy -= rh
    L(ax, [x, x + tw, x + tw, x, x], [y, y, yy, yy, y], 0.2, THIN)
    return yy


def frame(ax, title_rows):
    ax.set_xlim(0, PW); ax.set_ylim(0, PH); ax.axis("off")
    L(ax, [10, PW - 10, PW - 10, 10, 10], [10, 10, PH - 10, PH - 10, 10], 0.5)
    # 표제란 (오른쪽 아래, 폭 165 × 높이 28)
    x0, y0, w, h = PW - 10 - 165, 10, 165, 28
    ax.add_patch(Rectangle((x0, y0), w, h, fc="white", ec=INK, lw=0.5 * 2.835))
    cols = [x0, x0 + 40, x0 + 85, x0 + 125, x0 + w]
    rws = [y0 + h, y0 + 19, y0 + 9.5, y0]
    for yy in rws[1:-1]:
        L(ax, [x0, x0 + w], [yy, yy], 0.2)
    for xx in cols[1:-1]:
        L(ax, [xx, xx], [y0, y0 + h], 0.2)
    for r, row in enumerate(title_rows):
        for c, (lab, val) in enumerate(row):
            xx, yt = cols[c] + 1.3, rws[r]
            T(ax, xx, yt - 2.6, lab, 5.2, color="#666")
            T(ax, xx, yt - 7.3, val, 8.2 if r == 0 else 7.2, weight="bold" if r == 0 else "normal")


# ── 부품 도면 1장 ─────────────────────────────────────────────────────────
def draw_plate(P, g, commit, today):
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    S = P["scale"]
    mass = g["area"] * P["t"] * DENSITY
    frame(ax, [
        [("도면 번호", P["no"]), ("부품", P["part"]), ("이름", P["ko"]), ("척도", f"{S} : 1  (A4 100 % 인쇄)")],
        [("재질", "알루미늄 5052-H32"), ("두께 · 수량", f"t {P['t']:.1f} mm  ×  {P['qty']}장"),
         ("질량 (장당, 계산)", f"{mass:.2f} g"), ("단위 · 투상", "mm · 3각법")],
        [("프로젝트", "마이크로덕 다이나믹셀 v1.0"), ("기준 파일", f"{P['part']}.dxf"),
         ("저장소 커밋", commit), ("날짜", today)],
    ])
    # 본 그림 위치: 왼쪽 영역 (x 30–150), 아래 기준선 여유
    Wp, Hp = g["W"] * S, g["H"] * S
    right = 170 - (P["t"] * S + 12)                 # 옆모습 자리 빼고
    ox = 46 + max(0, (right - 46 - Wp) / 2)
    oy = max(64, 64 + (124 - Hp) / 2)
    tp = lambda x, y: (ox + S * x, oy + S * y)  # noqa: E731

    # 판 + 구멍
    out = [tp(x, y) for x, y in poly_points(g["outline"], 1.0)]
    verts, codes = list(out) + [out[0]], [MPath.MOVETO] + [MPath.LINETO] * (len(out) - 1) + [MPath.CLOSEPOLY]
    for h in g["holes"]:
        if h["kind"] == "원":
            pts = [tp(h["c"][0] + h["d"] / 2 * math.cos(a), h["c"][1] + h["d"] / 2 * math.sin(a))
                   for a in [2 * math.pi * k / 180 for k in range(180)]][::-1]
        else:
            pts = [tp(x, y) for x, y in poly_points(h["pts"], 2.0)][::-1]
        verts += pts + [pts[0]]; codes += [MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 1) + [MPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MPath(verts, codes), fc=FILL, ec=INK, lw=0.5 * 2.835))

    # 중심선 + 구멍 이름
    for h in g["holes"]:
        cx, cy = tp(*h["c"])
        if h["kind"] == "원":
            r = h["d"] / 2 * S + 1.5
            L(ax, [cx - r, cx + r], [cy, cy], 0.13, "#c0392b", (0, (6, 1.5, 1, 1.5)))
            L(ax, [cx, cx], [cy - r, cy + r], 0.13, "#c0392b", (0, (6, 1.5, 1, 1.5)))
            if h["d"] * S > 14:                              # 큰 구멍은 안쪽에
                lx, ly = cx + 1.6, cy + 1.6
            else:
                lx, ly = cx + h["d"] / 2 * S * 0.72 + 0.8, cy + h["d"] / 2 * S * 0.72 + 0.8
        else:
            a = math.radians(h["ang"]); hl = (h["L"] / 2 * S + 1.5)
            L(ax, [cx - hl * math.cos(a), cx + hl * math.cos(a)], [cy - hl * math.sin(a), cy + hl * math.sin(a)],
              0.13, "#c0392b", (0, (6, 1.5, 1, 1.5)))
            lx, ly = cx + h["w"] / 2 * S + 0.8, cy + h["w"] / 2 * S + 0.6
        T(ax, lx, ly, h["id"], 6.5, color=BLUE, weight="bold")

    # 외곽 원호 반지름 (같은 R 은 한 번만, 위치는 호 가운데 바깥)
    n = len(g["outline"]); arcs = []
    for i in range(n):
        x, y, b = g["outline"][i]; nx, ny, _ = g["outline"][(i + 1) % n]
        if abs(b) > 1e-9:
            (ccx, ccy), r, a0, th = bulge_arc((x, y), (nx, ny), b)
            arcs.append(dict(c=(ccx, ccy), r=r, mid=a0 + th / 2, p0=(x, y), p1=(nx, ny)))
    groups = {}
    for a in arcs:
        groups.setdefault(round(a["r"], 2), []).append(a)
    for r_, grp in groups.items():                   # 같은 R 은 한 곳에만 (오른쪽·위를 보는 호), 개수 표시
        a = max(grp, key=lambda q: math.cos(q["mid"]) + 0.5 * math.sin(q["mid"]))
        a = dict(a, n=len(grp))
        mx, my = a["c"][0] + a["r"] * math.cos(a["mid"]), a["c"][1] + a["r"] * math.sin(a["mid"])
        px, py = tp(mx, my)
        qx, qy = px + 8 * math.cos(a["mid"]), py + 8 * math.sin(a["mid"])
        L(ax, [px, qx], [py, qy], 0.15, BLUE)
        ax.plot([px], [py], "o", ms=1.6, color=BLUE)
        lab = f"R{a['r']:.2f}" + (f" ({a['n']}곳)" if a["n"] > 1 else "")
        wtxt = 1.25 * sum(2 if ord(ch) > 0x2E80 else 1 for ch in lab)
        if math.cos(a["mid"]) >= 0 and qx + 0.6 + wtxt > ox + Wp + 10:   # 옆모습과 겹치면 지시선 끝 위로
            T(ax, qx, qy + 1.2, lab, 6.5, "right", "bottom", BLUE)
        else:
            T(ax, qx + (0.6 if math.cos(a["mid"]) >= 0 else -0.6), qy, lab, 6.5,
              "left" if math.cos(a["mid"]) >= 0 else "right", "center", BLUE)

    # 세로좌표 치수 (기준 (0,0) = 외곽 왼쪽 아래)
    xs = [h["c"][0] for h in g["holes"]] + [0, g["W"]]
    ys = [h["c"][1] for h in g["holes"]] + [0, g["H"]]
    featx = {round(h["c"][0], 2): tp(*h["c"])[1] for h in g["holes"]}
    featy = {round(h["c"][1], 2): tp(*h["c"])[0] for h in g["holes"]}
    featx[0.0] = oy; featx[round(g["W"], 2)] = oy
    featy[0.0] = ox; featy[round(g["H"], 2)] = ox
    xb, yb = oy - 6, ox - 6
    ordinates(ax, xs, lambda v: ox + S * v, xb, "x", feat=featx)
    ordinates(ax, ys, lambda v: oy + S * v, yb, "y", feat=featy)
    # 기준점
    ax.plot([ox], [oy], marker="o", ms=4, mfc="white", mec=INK, mew=0.8)
    # 전체 치수
    dim_lin(ax, (ox, oy), (ox + Wp, oy), oy - 22, f"{g['W']:.2f}")
    dim_lin(ax, (ox, oy), (ox, oy + Hp), ox - 22, f"{g['H']:.2f}", horiz=False)
    T(ax, ox + Wp / 2, oy + Hp + 9, "정면 (판 면)", 7.5, "center", color="#444", weight="bold")

    # 옆모습 (두께) — 본 그림 오른쪽
    sx0 = ox + Wp + 12
    tpp = P["t"] * S
    ax.add_patch(Rectangle((sx0, oy), tpp, Hp, fc=FILL, ec=INK, lw=0.5 * 2.835))
    L(ax, [sx0 - 4, sx0], [oy + Hp - 2, oy + Hp - 2], 0.18, THIN); L(ax, [sx0 + tpp + 4, sx0 + tpp], [oy + Hp - 2, oy + Hp - 2], 0.18, THIN)
    arrow(ax, sx0 - 4, oy + Hp - 2, sx0, oy + Hp - 2); arrow(ax, sx0 + tpp + 4, oy + Hp - 2, sx0 + tpp, oy + Hp - 2)
    T(ax, sx0 + tpp / 2, oy + Hp + 2.5, f"t {P['t']:.1f}", 8, "center")
    T(ax, sx0 + tpp / 2, oy - 3, "옆", 7, "center", "top", "#444", "bold")

    # 오른쪽: 구멍표, 외곽표, 주기
    tx = 182
    rows = []
    for h in g["holes"]:
        if h["kind"] == "원":
            rows.append([h["id"], f"{h['c'][0]:.2f}", f"{h['c'][1]:.2f}", f"Ø{h['d']:.2f}",
                         HOLE_TOL.get(round(h["d"], 1), "±0.10"), "관통"])
        else:
            rows.append([h["id"], f"{h['c'][0]:.2f}", f"{h['c'][1]:.2f}", f"장공 {h['w']:.1f}×{h['L']:.1f}",
                         "±0.20", "세로" if abs(h["ang"] - 90) < 1 else ("가로" if h["ang"] < 1 else f"{h['ang']:.0f}°")])
    T(ax, tx, PH - 16, "구멍표", 8.5, weight="bold")
    yy = table(ax, tx, PH - 18, ["ID", "X", "Y", "크기", "공차", "비고"], rows, [9, 13, 13, 25, 27, 13])
    # 외곽 꼭짓점 (DXF 순서) + 다음 구간
    orow = []
    for i, (x, y, b) in enumerate(g["outline"]):
        if abs(b) > 1e-9:
            nx, ny, _ = g["outline"][(i + 1) % n]
            (ccx, ccy), r, a0, th = bulge_arc((x, y), (nx, ny), b)
            seg = f"호 R{r:.2f}  중심 ({ccx:.2f}, {ccy:.2f})"
        else:
            seg = "직선"
        orow.append([f"P{i + 1}", f"{x:.2f}", f"{y:.2f}", seg])
    T(ax, tx, yy - 6, "외곽 꼭짓점 (DXF 순서, 다음 점까지)", 8.5, weight="bold")
    yy = table(ax, tx, yy - 8, ["점", "X", "Y", "→ 다음 구간"], orow, [9, 13, 13, 65], size=6.4, rh=3.7)

    notes = ["단위 mm. 모든 좌표는 외곽 왼쪽 아래 (0,0) 기준점(○) — 세로좌표 치수와 표가 같은 값.",
             f"가공: 레이저 또는 워터젯 절단, 첨부 DXF ({P['part']}.dxf) 그대로. 일반 공차 ±0.10.",
             f"재질: 알루미늄 5052-H32 t{P['t']:.1f} (대체 6061-T6). 표면처리 없음, 거스러미·날카로운 모서리 제거.",
             f"수량 {P['qty']}장{' — 모두 같은 판 (반대쪽은 뒤집어서 조립)' if P['qty'] > 1 else ''}."] + P["extra"]
    if any(round(h.get("d", 0), 1) == 19.0 for h in g["holes"]):
        notes.append("Ø19 구멍은 키우지 말 것: 베어링 내륜(Ø18.06)은 피하고 외륜(Ø19.9) 면을 받친다.")
    T(ax, tx, yy - 6, "주기", 8.5, weight="bold")
    y2 = yy - 10.5
    for k, s in enumerate(notes):
        for j, line in enumerate(wrap(f"{k + 1}. {s}", 58)):
            T(ax, tx + (2.6 if j else 0), y2, line, 6.2); y2 -= 3.5
    for line in wrap(f"쓰는 곳: {P['use']} (조립 가이드 {P['step']}).", 58):
        T(ax, tx, y2 - 1.5, line, 6.2, color="#444"); y2 -= 3.5
    return fig, mass


# ── 표지 ────────────────────────────────────────────────────────────────
def draw_cover(items, commit, today):
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    frame(ax, [
        [("도면 번호", "MD-DXL-P00"), ("문서", "가공 부품 목록 · 표지"), ("부품 수", "4종 7장"), ("척도", "1 : 1 (아래 외곽)")],
        [("재질", "알루미늄 5052-H32"), ("두께", "1.0 mm 5장 · 2.0 mm 2장"), ("일반 공차", "±0.10"), ("단위 · 투상", "mm · 3각법")],
        [("프로젝트", "마이크로덕 다이나믹셀 v1.0"), ("기준 폴더", "cad/redesign/dynamixel/v1.0/parts"),
         ("저장소 커밋", commit), ("날짜", today)],
    ])
    T(ax, 16, PH - 22, "마이크로덕 다이나믹셀 v1.0 — 판재 가공 도면", 15, weight="bold")
    T(ax, 16, PH - 29, "레이저(또는 워터젯) 절단 4종. 견적·주문 때 DXF 4개와 이 PDF를 같이 보낸다. 출력 부품은 가공 대상이 아니다.", 7.5, color="#444")
    rows = [[P["no"], P["part"], P["ko"], f"{P['qty']}", f"t{P['t']:.1f}", f"{g['W']:.2f} × {g['H']:.2f}",
             f"{len(g['holes'])}", f"{m:.2f} g", P["step"]] for P, g, m in items]
    yy = table(ax, 16, PH - 34, ["도면 번호", "부품 (DXF 이름)", "이름", "수량", "두께", "외형 mm", "구멍", "질량/장", "조립"],
               rows, [22, 44, 30, 11, 11, 26, 11, 17, 28], size=7, rh=4.6)
    tot = sum(P["qty"] * m for P, g, m in items)
    T(ax, 16, yy - 4.5, f"합계 7장, 알루미늄 {tot:.1f} g.  주문 메모: 거스러미 제거, Ø19 구멍 18.6–19.4, M2 구멍 2.1–2.4.  "
      "싼 대안: 1 mm 3종은 FR4 1.0 mm PCB 외곽 가공 (목판은 2 mm 알루미늄 유지).", 6.8)

    # 1:1 외곽 (종이로 대어 보기)
    T(ax, 16, yy - 13, "1 : 1 외곽 — 100 % 로 인쇄해 아래 50 mm 자로 배율을 확인한 뒤 실물·서보에 대어 본다", 8, weight="bold")
    x = 18
    ybase = yy - 22 - max(g["H"] for P, g, m in items)
    for P, g, m in items:
        S = 1.0
        out = [(x + p[0], ybase + p[1]) for p in poly_points(g["outline"], 1.0)]
        verts, codes = out + [out[0]], [MPath.MOVETO] + [MPath.LINETO] * (len(out) - 1) + [MPath.CLOSEPOLY]
        for h in g["holes"]:
            if h["kind"] == "원":
                pts = [(x + h["c"][0] + h["d"] / 2 * math.cos(a), ybase + h["c"][1] + h["d"] / 2 * math.sin(a))
                       for a in [2 * math.pi * k / 120 for k in range(120)]][::-1]
            else:
                pts = [(x + px, ybase + py) for px, py in poly_points(h["pts"], 3.0)][::-1]
            verts += pts + [pts[0]]; codes += [MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 1) + [MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), fc=FILL, ec=INK, lw=0.35 * 2.835))
        T(ax, x, ybase - 4, f"{P['no'][-3:]}  {P['ko']} ×{P['qty']}", 6.5)
        x += g["W"] + 9
    # 50 mm 자
    sx, sy = 18, 20
    L(ax, [sx, sx + 50], [sy, sy], 0.35)
    for k in range(6):
        L(ax, [sx + 10 * k, sx + 10 * k], [sy, sy + (2.2 if k % 5 == 0 else 1.3)], 0.25)
    T(ax, sx + 52, sy - 0.8, "50 mm", 7)
    return fig


def main():
    vdir = Path(sys.argv[1])
    commit = sys.argv[2] if len(sys.argv) > 2 else "-"
    today = datetime.date.today().isoformat()
    items = []
    for P in PLATES:
        g = plate_geom(vdir / "parts" / P["part"], P["part"])
        items.append((P, g))
    figs, out = [], []
    for P, g in items:
        fig, m = draw_plate(P, g, commit, today)
        fig.savefig(vdir / "parts" / P["part"] / f"{P['part']}.pdf")
        figs.append(fig); out.append((P, g, m))
        print(f"{P['part']}: {g['W']:.2f} x {g['H']:.2f}, holes {len(g['holes'])}, {m:.2f} g")
    cover = draw_cover(out, commit, today)
    (vdir / "drawings").mkdir(exist_ok=True)
    with PdfPages(vdir / "drawings" / "plates_drawing_set.pdf") as pdf:
        pdf.savefig(cover)
        for f in figs:
            pdf.savefig(f)
    print("→", vdir / "drawings" / "plates_drawing_set.pdf")


if __name__ == "__main__":
    main()
