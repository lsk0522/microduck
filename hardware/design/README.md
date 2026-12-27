# 설계

STEP을 열기만 할 때는 `step_files/` 를 쓴다. 작업 방법은 [`FUSION_REDESIGN.md`](FUSION_REDESIGN.md).

```
design/
├── step_files/         ★ 바로 여는 STEP (v1.1)
│   ├── parts/          부품별 26개
│   └── assembly/       로봇 전체 조립 1개
├── dynamixel/          다이나믹셀 XL330 (원본 크기)
│   ├── v1.0/           원작과 같은 형상: parts, drawings, mjcf, verify, BOM
│   └── v1.1/           최신. FDM 출력용으로 고친 판: parts, verify
├── hobby_servo/v1.0/   일반 서보 (MG996R + MG90S, 1.5배)
├── mg996r/v1.0/        14축 전부 MG996R (1.5배)
├── reference/          원본에서 뽑은 치수표 (관절 위치, 부품 크기)
├── reference_1.5x/     같은 치수표의 1.5배
├── plates/             원본에서 뽑은 판 외곽 (주문용은 ../cnc_machining)
└── fusion_f3d/         Fusion 파일. PC에만 있음
```

출력용 STL은 [`../printing_3d/`](../printing_3d/), 가공 주문 파일은 [`../cnc_machining/`](../cnc_machining/), 스크립트는 [`../../tools/design/`](../../tools/design/) 에 있다.

`v1.1/parts` 를 고친 뒤에는 `START_HERE.bat` 메뉴 **10 → 12** (또는 `uv run python tools/design/collect_step_parts.py`)로 `step_files/parts` 를 맞추고 함께 커밋한다.

## Fusion에서 열기

`Ctrl+O` → **내 컴퓨터에서 열기** → 파일 선택.
STEP에는 관절이 들어가지 않는다. 관절이 필요하면 전체 조립 STEP을 연 뒤 [`dyn_60_step_assembly_joints.py`](../../tools/fusion/scripts/dyn_60_step_assembly_joints.py) 를 Fusion에서 실행한다.

`fusion_f3d/` 는 크기가 커서 GitHub에 올리지 않는다.

| 파일 | 내용 |
|---|---|
| `microduck_dxl_v1.1_joints.f3d` | **가장 최신.** 전체 조립, 관절 포함 |
| `microduck_dxl_v1.1_no_joints.f3d` | 같은 v1.1, 관절 없음 |
| `old_v1.0/` | 2026-10-31 v1.0 복사본 3개 |

`old_v1.0/dynamixel_v1.0.f3d` 는 부품이 외부 참조라 "내 컴퓨터에서 열기"로 열리지 않는다.
Fusion 클라우드 `개인/microduck_dynamixel_v1.0/1_microduck_dynamixel_v1.0` 을 쓴다.

## 설계 규칙 (`plan.md` §4)

- 관절 이름·순서·회전 방향·가동 범위는 원본(`sim/models/microduck/robot_walk.xml`)과 동일하게 유지.
- HOME 자세에서 무게중심이 발목 축 위.
- 질량은 실측값을 MJCF에 기입.

## 검증

```bash
uv run --with mujoco --with trimesh python sim/check_model.py hardware/design/dynamixel/v1.0/mjcf/scene_allcollisions.xml
```

## 라이선스

원본 STL을 수정해 만든 메시는 **CC BY-NC-SA 4.0** 를 따르고 Pollen Robotics 출처를 표기한다.
처음부터 새로 그린 부품은 자유롭게 정할 수 있다.
