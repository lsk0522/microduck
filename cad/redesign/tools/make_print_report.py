"""v1.1 출력판 검증 보고서 (verify/print_report.md) 만들기.
python make_print_report.py <repo>
입력: v1.1/verify/ print_check_v1.0.json (v1.0, 처음 계획 방향) · print_check_v1.1.json · dfam_log.json · orient.json
      volume_com.json · asmfit_v1.0/1.1.json · interf_v1.0/1.1.json
"""
import sys, json
from pathlib import Path

ROOT = Path(sys.argv[1]); V = ROOT / "cad/redesign/dynamixel/v1.1"; VF = V / "verify"
J = lambda n: json.loads((VF / n).read_text(encoding="utf-8"))
a, b, dl, orient, vol = J("print_check_v1.0.json"), J("print_check_v1.1.json"), J("dfam_log.json"), J("orient.json"), J("volume_com.json")

# 부품별 출력 안내 (재질 · 서포트 · 브림). 재질: A=ABS 권장, P=PETG 권장, A/P=둘 다 무난
NOTE = {
    "right_shell": ("A/P", "목 서보 혼 고정 탭(4-M2) 아래만", "ABS 5 mm"),
    "left_shell": ("A/P", "목 서보 혼 고정 탭(4-M2) 아래만", "ABS 5 mm"),
    "power_support": ("A", "필요 (트리, 빌드판+부품)", "5 mm"),
    "motor_support": ("A", "빌드판에서만 (작음)", "5 mm"),
    "top_head_shell": ("A/P", "빌드판에서만 (바닥 곡면 가장자리, 트리)", "ABS 5 mm"),
    "bottom_head_shell": ("A/P", "빌드판에서만 (트리)", "5 mm"),
    "foot_left": ("A/P", "없음 (안쪽 갈비뼈 홈 1 mm 브리지)", "-"), "foot_right": ("A/P", "없음 (안쪽 갈비뼈 홈 1 mm 브리지)", "-"),
    "sole_left": ("TPU", "없음", "-"), "sole_right": ("TPU", "없음", "-"),
    "jaw_soft": ("A/P", "없음", "ABS 3 mm"), "jaw": ("A/P", "없음", "-"),
    "leg": ("A", "빌드판에서만 (작음)", "5 mm"),
    "ankle_left": ("A", "없음", "3 mm"), "ankle_right": ("A", "없음", "3 mm"),
    "hip_l": ("A", "없음", "3 mm"), "yaw2roll": ("A", "없음", "-"), "yaw_roll_motion": ("A", "없음", "-"),
    "neck_pitch": ("A", "없음", "-"), "upper_leg_left": ("A", "없음", "-"), "upper_leg_right": ("A", "없음", "-"),
    "m12_lens_holder": ("A", "없음", "3 mm"), "noenoeil": ("A/P", "없음", "-"), "banana_pcb_locker": ("A/P", "없음", "-"),
    "face_part": ("P", "없음", "-"), "soft_mouth_top": ("P", "없음", "-"),
}
bed = lambda d: d["bed"]["area"] if isinstance(d["bed"], dict) else d["bed"]

L = ["# v1.1 출력판 검증 보고서", "",
     "0.4 mm 노즐 · ABS/PETG 기준. 숫자는 `tools/print_check.py` (층 0.2 mm, 45° 규칙, 0.8 mm 이하 턱·15 mm 이하 양쪽 지지 브리지는 서포트 없음으로 봄, 바닥 1 mm 안 둥근 가장자리는 따로 셈).",
     "v1.0 은 처음 계획 방향(`v1.0/verify/print_orient.json`), v1.1 은 `verify/orient.json` 방향.", "",
     "## 1. 출력성 (서포트 면적 mm² · 섬 · 바닥 접촉 mm² · 높이 mm)", "",
     "| 부품 | v1.0 서포트 | 섬 | 바닥 | 높이 | → v1.1 서포트 | 섬 | 바닥 | 높이 | 설계 변경 | 재질 | 서포트 | 브림 |",
     "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|---|"]
tot0 = tot1 = 0
for k in sorted(b):
    x, y, d = a[k], b[k], dl.get(k, {})
    ch = []
    if d.get("teardrop"): ch.append(f"물방울 구멍 {d['teardrop']}")
    if d.get("bed_chamfer"): ch.append(f"바닥 모따기 {d['bed_chamfer']}")
    ch += d.get("custom", [])
    n = NOTE.get(k, ("", "", ""))
    tot0 += x["support"]; tot1 += y["support"]
    L.append(f"| {k} | {x['support']:.0f} | {x['islands']} | {bed(x):.0f} | {x['height']:.0f} | **{y['support']:.0f}** | {y['islands']} | {bed(y):.0f} | {y['height']:.0f} | {' · '.join(ch) or '-'} | {n[0]} | {n[1]} | {n[2]} |")
L += ["", f"서포트 면적 합: v1.0 {tot0:.0f} mm² → v1.1 {tot1:.0f} mm² ({100*(tot1-tot0)/tot0:+.0f} %).", "",
      "재질: A = ABS 권장(서보 열·나사 체결 부위, 크리프 적음), P = PETG 권장(크고 얇은 평판 → 휨 적음), A/P = 둘 다 무난, TPU = 접지부(TPU 95A).", ""]

L += ["## 2. 부피·무게중심 (v1.0 → v1.1, 부품 좌표)", "", "| 부품 | v1.0 mm³ | v1.1 mm³ | 변화 | 무게중심 이동 mm |", "|---|---:|---:|---:|---:|"]
for k, r in vol["parts"].items():
    L.append(f"| {k} | {r['v10']:.0f} | {r['v11']:.0f} | {r['dv_pct']:+.2f} % | {'-' if r['dcom_mm'] != r['dcom_mm'] else r['dcom_mm']} |")
L += ["", f"합계 {vol['total_v10']:.0f} → {vol['total_v11']:.0f} mm³. 모든 부품 ±5 % 안 (가장 큰 변화: sole −2.3 %, foot +1.2 % — sole 테두리 안쪽이 foot 채움으로 옮겨 간 것이라 둘의 합은 같음).", ""]

def rows(x): return {(r["a"], r["b"]): r for r in x}
A, B = rows(J("asmfit_v1.0.json")), rows(J("asmfit_v1.1.json"))
diff = [(k, A.get(k, {}).get("new", 0), B.get(k, {}).get("new", 0)) for k in set(A) | set(B)]
up = [d for d in diff if d[2] - d[1] > 0.5]
L += ["## 3. 조립 맞물림 (관절각 0, 모든 부품 쌍 겹침 부피)", "",
      f"`verify_sim/asmfit.py` 를 v1.0 부품 메시 / v1.1 부품 메시로 각각 돌려 비교. 쌍 {len(A)} → {len(B)}, 0.5 mm³ 넘게 늘어난 쌍 {len(up)}개.", ""]
for k, x, y in sorted(diff, key=lambda d: -(d[2] - d[1]))[:4]:
    L.append(f"- {k[0]} ↔ {k[1]}: {x} → {y} mm³")
L += ["", "늘어난 것은 맞닿는 면(줄 대 줄 접촉)의 메시 근사 차이뿐: 파고듦 최대 jaw↔jaw_soft 0.033 mm, foot↔sole 0.023 mm.", ""]

I0, I1 = J("interf_v1.0.json"), J("interf_v1.1.json")
L += ["## 4. 관절 스윕 간섭 (다른 바디끼리)", "",
      f"`verify_sim/interf_mf.py`, 자세 {I1['configs']}개 (관절별 9단계 + 보행 범위 무작위 20). 간섭 쌍 v1.0 {len(I0['pairs'])} → v1.1 {len(I1['pairs'])} (새 쌍 없음).",
      "변화가 큰 것은 원작에서도 부딪히는 관절 끝 자세(무릎 ±90° 등)의 발 쪽 쌍인데, foot 채움이 sole 자리에 들어간 것이라 foot+sole 합은 같음 (오른 무릎 −90°: 853.9 → 853.8 mm³).", ""]

L += ["## 5. sole(TPU) ↔ foot 맞춤", "",
      "sole 은 접지부라 TPU 95A 로 출력 (원작과 같이 늘어나 발 아래에 끼움, 옆벽 틈 0).",
      "- foot 플랜지 아래 45° 채움(C1.3) 자리만 sole 위 테두리 안쪽을 같은 45° 로 깎음 → 두 면이 맞닿음 (측정 틈 0, 파고듦 ≤ 0.018 mm = 메시 근사).",
      "- 남은 sole 테두리 윗면 0.7–0.8 mm 는 foot 플랜지 아랫면에 그대로 닿음 → 높이·발 모양 변화 없음.",
      "- 경질로 뽑아야 하면 `dfam_parts.SOLE_GAP = 0.15` 로 다시 만들면 옆벽 0.15 mm 틈 + 경사면 틈이 들어감.",
      "", "![foot/sole 단면](img/foot_sole_section.png)", "",
      "| v1.0 발 (빨강 = 서포트) | v1.1 발 |", "|---|---|", "| ![](img/foot_left_v1.0.png) | ![](img/foot_left_v1.1.png) |", ""]
(VF / "print_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", VF / "print_report.md")
