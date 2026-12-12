# 판재 4종 — 주문 메모 (다이나믹셀 v1.0)

**가공 도면 (2026-12-12)**: [`drawings/plates_drawing_set.pdf`](drawings/plates_drawing_set.pdf) — 표지(부품 목록·1:1 외곽·50 mm 자) + 판마다 1장
(MD-DXL-P01–P04: 세로좌표 치수, 구멍표·공차, 외곽 꼭짓점표, 두께, 주기, 표제란, 척도대로 A4). 판마다 같은 도면이 `parts/<판>/<판>.pdf`.
도면은 주문 DXF 를 그대로 읽어 그린다: `python cad/redesign/tools/make_plate_drawings.py cad/redesign/dynamixel/v1.0 <커밋>`.

| 부품 | 수량 | 두께 | 외형 (mm) | 구멍 | 질량/장 | 파일 |
|---|---|---|---|---|---|---|
| upper_leg_rigidity_plate | 2 | 1.0 | 57.78 × 44.00 | Ø19 ×2, Ø2.2 ×4, 장공 6×13.5·6×16 | 2.77 g | `parts/upper_leg_rigidity_plate/` |
| trunk_base | 1 | 1.0 | 36.15 × 57.00 | Ø19 ×2, Ø2.3 ×4, 장공 6×12 | 3.61 g | `parts/trunk_base/` |
| bearing_roll | 2 | 1.0 | 23.20 × 40.20 | Ø19 ×1, Ø2.2 ×4 | 1.58 g | `parts/bearing_roll/` |
| neck | 2 | 2.0 | 24.30 × 13.30 | Ø2.3 ×4 | 1.56 g | `parts/neck/` |

- 재질: 알루미늄 **5052-H32** (대체 6061-T6). 레이저·워터젯, 공차 ±0.1, 거스러미 제거.
- DXF: mm, 외곽 닫힌 폴리라인(레이어 OUTLINE, 원호는 bulge), 원 구멍 CIRCLE·장공 폴리라인(레이어 HOLES), 치수·문자 없음.
- **Ø19 구멍은 키우지 말 것** (Ø18.6~19.4): 16×22×4 베어링 내륜(Ø18.06)은 피하고 외륜(Ø19.9) 면을 받친다. XL330 혼(Ø16)과 반경 여유 1.5 mm.
- M2 구멍 = XL330 프레임 관통 구멍(Ø2.0)과 동심 → 동봉 M2 탭볼트.
- 가공 검사: 모든 구멍 테두리 ≥ 1.5t, 웹 ≥ t, 안쪽 모서리 R ≥ 0.5 (`tools/make_plate_outputs.py`).
- 싼 대안: 1 mm 3종은 FR4 1.0 mm PCB 외곽 가공 가능.
- **주문은 사용자 확인 뒤** (트랙 미정).
