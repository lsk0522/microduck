# 바로 쓰는 파일 (다이나믹셀 v1.1)

| 폴더 | 내용 | 여는 프로그램 |
|---|---|---|
| [`print_stl/`](print_stl/) | 출력용 STL 26개. 이미 출력 방향이니 **돌리지 말 것** | Bambu Studio에 끌어다 놓기 |
| [`parts_step/`](parts_step/) | 부품별 STEP 26개 (솔리드) | Fusion |
| [`assembly_step/`](assembly_step/) | 로봇 전체 조립 STEP 1개 | Fusion |
| [`cnc_plates/`](cnc_plates/) | 가공 주문용 판 4종: `step/`, `dxf/`, `drawings_pdf/` | 업체에 그대로 보내기 |
| [`assembly_guide/`](assembly_guide/) | 조립 가이드 PDF | PDF 뷰어 |
| `fusion_f3d/` | Fusion 설계 파일. PC에만 있음 (아래 설명) | Fusion |

Fusion에서 STEP 열기: `Ctrl+O` → **내 컴퓨터에서 열기** → 파일 선택.
STEP에는 관절이 들어가지 않는다. 관절이 필요하면 전체 조립 STEP을 연 뒤 [`dyn_60_step_assembly_joints.py`](../cad/fusion/scripts/dyn_60_step_assembly_joints.py) 를 Fusion에서 실행한다.

## 출력 수량과 재질

- 2개씩: `leg`, `hip_l`, `yaw2roll`. 나머지는 1개씩.
- `sole_left`, `sole_right` 는 TPU 95A, `face_part`, `soft_mouth_top` 은 PETG, 나머지는 ABS 또는 PETG.
- 서포트·브림·온도: [`v1.1/README.md`](../cad/redesign/dynamixel/v1.1/README.md)

**머리만 먼저 만들 때 (9개):** `bottom_head_shell`, `top_head_shell`, `motor_support`, `face_part`, `jaw`, `noenoeil`, `m12_lens_holder`, `jaw_soft`, `soft_mouth_top`

## CNC 판 수량 (A6061-T6)

| 파일 이름 | 수량 | 두께 |
|---|---|---|
| `upper_leg_rigidity_plate` | 2 | 1.0 mm |
| `trunk_base` | 1 | 1.0 mm |
| `bearing_roll` | 2 | 1.0 mm |
| `neck` | 2 | 2.0 mm |

도면 한 묶음은 `drawings_pdf/plates_drawing_set.pdf`, 주문 전 주의점은 [`cnc/README.md`](../cad/redesign/dynamixel/cnc/README.md).

## PC에만 있는 Fusion 파일 (`fusion_f3d/`)

| 파일 | 내용 |
|---|---|
| `microduck_dxl_v1.1_joints.f3d` | **가장 최신.** 전체 조립, 관절 포함 |
| `microduck_dxl_v1.1_no_joints.f3d` | 같은 v1.1, 관절 없음 |
| `old_v1.0/` | 2026-10-31 v1.0 복사본 3개 |

`old_v1.0/dynamixel_v1.0.f3d` 는 부품이 외부 참조라 "내 컴퓨터에서 열기"로 열리지 않는다.
Fusion 클라우드 `개인/microduck_dynamixel_v1.0/1_microduck_dynamixel_v1.0` 을 쓴다.

## 이 폴더를 고치는 방법

여기 있는 파일은 `cad/` 와 `docs/` 원본의 복사본이다. 원본을 고친 뒤 `START_HERE.bat` 메뉴 **10 → 12**
(또는 `uv run python cad/tools/collect_ready_files.py`)를 실행하면 다시 맞춰진다. 여기 파일을 직접 고치면 그때 덮어써진다.
