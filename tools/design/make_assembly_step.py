"""다이나믹셀 v1.1 전체 어셈블리 STEP (관절각 0, 몸통 좌표, mm).
출력 부품 = v1.1/parts, 판재·구매품 = v1.0/parts. 위치는 verify_sim/interf_mf 와 같은 MJCF 자세.
python make_assembly_step.py <repo>  →  hardware/design/step_files/assembly/microduck_dxl_v1.1_assembly.step
판재 STEP 은 자기 좌표라 build/<판>_reg.npy (판 STEP → 어셈블리 메시 정합, 겹침 99.96 % 이상)로 옮김.
"""
import sys, json
from pathlib import Path
import numpy as np, cadquery as cq

ROOT = Path(sys.argv[1]); D = ROOT / "hardware/design/dynamixel"
sys.argv = [sys.argv[0], str(ROOT), "0"]
exec(open(ROOT / "tools/design/verify_sim/interf_mf.py", encoding="utf-8").read().split("configs = [")[0])
T = poses({})
MS = json.loads((D / "v1.0/mjcf/MESH_SOURCES.json").read_text(encoding="utf-8"))["meshes"]
PLATES = {"trunk_base", "bearing_roll", "upper_leg_rigidity_plate", "neck"}
ORANGE = {"jaw", "jaw_soft", "soft_mouth_top", "foot_left", "foot_right"}
BUY = {"xl330": (0.18, 0.18, 0.2), "bearing_16x22x4": (0.55, 0.55, 0.58), "bearing_10x15x3": (0.55, 0.55, 0.58),
       "lens": (0.1, 0.1, 0.1), "speaker": (0.2, 0.2, 0.2), "np_f970": (0.25, 0.25, 0.3),
       "elec_rpi_robot_hat_pcb": (0.1, 0.45, 0.2), "pcb__raspberry_pi_zero_2_w": (0.1, 0.45, 0.2)}


def color(p):
    if p in PLATES: return (0.80, 0.81, 0.84)
    if p in BUY: return BUY[p]
    if p.startswith("sole"): return (0.12, 0.12, 0.12)
    if p in ORANGE: return (0.98, 0.55, 0.1)
    return (0.95, 0.94, 0.9)


def loc(Tm):
    from OCP.gp import gp_Trsf
    tr = gp_Trsf(); tr.SetValues(*[float(Tm[i][j]) for i in range(3) for j in range(4)])
    return cq.Location(tr)


shapes, count = {}, {}
asm = cq.Assembly(name="microduck_dxl_v1.1")
bodies = {}
for k, (body, mesh) in enumerate([(x[0], x[1]) for x in inst]):
    p = MS.get(mesh, mesh)
    if p not in shapes:
        f = D / "v1.1/parts" / p / f"{p}.step"
        f = f if f.exists() else D / "v1.0/parts" / p / f"{p}.step"
        s = cq.importers.importStep(str(f)).val()
        if p in PLATES:
            M = np.load(ROOT / f"tools/design/build/{p}_reg.npy")
            s = s.moved(loc(M))
        shapes[p] = s
    count[p] = count.get(p, 0) + 1
    if body not in bodies:
        bodies[body] = cq.Assembly(name="body_" + body)   # add() 는 복사하므로 다 채운 뒤 붙임
    bodies[body].add(shapes[p], name=f"{p}_{count[p]}", loc=loc(T[k]), color=cq.Color(*color(p)))
for b, a in bodies.items():
    asm.add(a, name="body_" + b)
out = ROOT / "hardware/design/step_files/assembly/microduck_dxl_v1.1_assembly.step"
asm.save(str(out), exportType="STEP")
print("parts", sum(count.values()), "unique", len(shapes), "→", out, round(out.stat().st_size / 1e6, 1), "MB")
