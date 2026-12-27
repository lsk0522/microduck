# Microduck 클론

Pollen Robotics / Hugging Face의 25 cm 2족 오리 로봇 **Microduck**을 개인 목적으로 재현하고 재설계하는 프로젝트.

![reference model](hardware/docs/images/microduck_iso.png)

## 한눈에 보기

| 폴더 | 들어 있는 것 |
|---|---|
| [**`hardware/`**](hardware/) | 하드웨어: [3D 프린팅](hardware/printing_3d/), [설계](hardware/design/), [CNC 가공](hardware/cnc_machining/), [전자](hardware/electronics/hat/), [조립](hardware/assembly/), [부품 목록](hardware/bom/) |
| [**`software/`**](software/) | 소프트웨어: [펌웨어](software/firmware/imu_to_dxl/), [학습](software/training/) |
| [**`tools/`**](tools/) | 도구: 관리 메뉴 프로그램, 설계·Fusion·조립 가이드 스크립트 |
| [**`sim/`**](sim/) | 가상 환경(SIM): MuJoCo 로봇 모델, 점검, 렌더 |
| [**`bat/`**](bat/) | Windows 실행 파일(.bat) 모음과 설명 |
| `START_HERE.bat` | Windows 메인 메뉴. **여기부터 더블클릭** |

### 하고 싶은 일로 찾기

| 하고 싶은 일 | 여는 곳 |
|---|---|
| 3D 프린터로 출력 | [`hardware/printing_3d/bambu_studio/`](hardware/printing_3d/bambu_studio/) (배치된 `.3mf`), [`stl/`](hardware/printing_3d/stl/) (STL 26개) |
| 부품 하나를 CAD로 열기 | [`hardware/design/step_files/parts/`](hardware/design/step_files/parts/) (STEP 26개) |
| 로봇 전체를 CAD로 열기 | [`hardware/design/step_files/assembly/`](hardware/design/step_files/assembly/) (STEP 1개) |
| 알루미늄 판 가공 주문 | [`hardware/cnc_machining/`](hardware/cnc_machining/) (판 4종의 STEP, DXF, 도면) |
| 부품 구매 | [`hardware/bom/BOM.xlsx`](hardware/bom/BOM.xlsx) |
| 조립 | [조립 가이드 PDF](hardware/assembly/Microduck_Assembly_Guide.pdf) |
| 모터 번호·설정, 디버깅, 업데이트 | `START_HERE.bat` ([메뉴 설명](bat/README.md)) |

## 현재 상태 (2026-12-27)

지금은 **다이나믹셀 버전만** 작업하고, 그중 **머리를 먼저** 완성한다 ([`plan-head.md`](hardware/docs/plan-head.md)).

| 항목 | 상태 |
|---|---|
| 출력 부품 26종 | v1.1 설계 완료 (0.4 노즐, ABS·PETG, 발바닥은 TPU). 시험 출력 전 |
| CNC 판 4종 7장 | 도면·STEP·DXF 최종 확인 (A6061-T6). 주문 전 확인은 [`cnc_machining/README.md`](hardware/cnc_machining/README.md) |
| 전체 조립 | v1.1 어셈블리 STEP 완료 |
| 조립 가이드 | PDF 35쪽, 나사 126개 계산·검증 |
| 보유 서보 | XL330-M288-T 6개, XL330-M077-T 3개 |
| 자작 HAT, IMU 브리지 | 사양만 정리, 제작 전 |
| 일반 서보·MG996R 버전 | v1.0에서 멈춤, 나중에 갱신 |

다음 할 일: 공차 쿠폰 출력 → `bottom_head_shell` 시험 출력 → 머리 출력물 9종 → 머리 보드·카메라·서보 벤치 시험.

## 버전 비교

| | 다이나믹셀 (오리지널) | 다이나믹셀 (저렴) | 일반 서보 | MG996R |
|---|---|---|---|---|
| 서보 | XL330-M288-T 15개 | XL330-M288-T 14개 ※ | MG996R + MG90S | MG996R 14개 |
| 크기 | 25 cm | 25 cm | 약 37 cm (1.5배) | 약 37 cm (1.5배) |
| 제어기 | Radxa Zero 3W | Radxa Zero 3W | Raspberry Pi Zero 2W | 일반 서보와 같음 |
| 재료비 | 약 ₩68만 | 약 ₩53만 | 약 ₩24만 | 계산 안 함 |
| 설계 파일 | [`dynamixel/`](hardware/design/dynamixel/) | 같음 | [`hobby_servo/`](hardware/design/hobby_servo/) | [`mg996r/`](hardware/design/mg996r/) |

재료비는 배송비·판재 가공·필라멘트·게임패드를 뺀 값이다.
※ 저렴한 버전도 서보를 15개로 맞추기로 정했다 (2026-12). BOM과 금액에는 아직 반영하지 않았다.

## 폴더 구조

```
microduck/
├── README.md
├── START_HERE.bat                 Windows 메인 메뉴
│
├── hardware/                      하드웨어
│   ├── printing_3d/               3D 프린팅
│   │   ├── stl/                   출력용 STL 26개
│   │   └── bambu_studio/          Bambu Studio 배치 파일 (.3mf)
│   ├── design/                    설계
│   │   ├── step_files/            바로 여는 STEP: parts/, assembly/
│   │   ├── dynamixel/             다이나믹셀 설계 원본: v1.0, v1.1(최신)
│   │   ├── hobby_servo/           일반 서보 v1.0
│   │   ├── mg996r/                MG996R v1.0
│   │   ├── reference/             원본에서 뽑은 치수표
│   │   ├── reference_1.5x/        1.5배 치수표
│   │   └── plates/                원본에서 뽑은 판 외곽 (주문용 아님)
│   ├── cnc_machining/             CNC 가공: step/, dxf/, drawings_pdf/
│   ├── electronics/hat/           자작 HAT 계획
│   ├── assembly/                  조립 가이드 PDF, 나사·배선 자료
│   ├── bom/                       부품 목록·가격·구매 링크
│   └── docs/                      계획, 하드웨어 메모, 설계 기록
│
├── software/                      소프트웨어
│   ├── firmware/imu_to_dxl/       IMU 브리지 보드 사양
│   └── training/                  학습 명령, 실험 기록
│
├── tools/                         도구
│   ├── manager/                   START_HERE 메뉴 프로그램 (모터, 설정값, 디버깅)
│   ├── design/                    설계·검증 스크립트
│   ├── fusion/                    Fusion 스크립트, 매개변수
│   └── assembly/                  조립 가이드 만드는 스크립트
│
├── sim/                           가상 환경 (SIM)
│   ├── models/                    Pollen 원본 MuJoCo 모델 (수정 금지)
│   ├── check_model.py             무게·토크 점검
│   └── render.py                  이미지 렌더
│
├── bat/                           .bat 모음과 설명
│
└── pyproject.toml, uv.lock        Python 환경 (맨 위에 있어야 동작)
```

`external/`(참고 저장소), `logs/`, `renders/`, `.venv/`, `local_archive/`, `*.f3d` 는 PC에만 생기고 GitHub에 올라가지 않는다.

**이름 규칙:** 새 폴더와 파일은 영어로 짓고 숫자로 시작하지 않는다 (베어링 품번 `623ZZ` 같은 이름은 예외).

## 설치와 실행 (Windows)

1. [`install_microduck_to_desktop.bat`](bat/install_microduck_to_desktop.bat) 을 내려받아 더블클릭한다. 바탕화면에 `Microduck` 폴더와 바로가기가 생긴다.
2. 그다음부터는 `START_HERE.bat` 만 쓴다. GitHub의 최신 파일은 메뉴 **1** 로 받는다. 모터 설정과 디버깅, 로봇 설정값도 같은 메뉴에 있다.

### 명령줄 (Windows / Linux / macOS)

```bash
uv sync                                                    # Python 환경 설치
uv run python -m mujoco.viewer --mjcf=sim/models/microduck/scene.xml
uv run python sim/check_model.py --servo xl330 --vin 7.4   # xl330 | mg90s | sg90 | mg996r
uv run python hardware/bom/build_bom.py                    # BOM 다시 만들기
uv run python tools/design/collect_step_parts.py           # 부품 STEP 모으기 (--check 는 비교만)
```

## 문서

| 알고 싶은 것 | 문서 |
|---|---|
| 전체 계획, 결정 사항, 시뮬레이션, 학습 | [`plan.md`](hardware/docs/plan.md) |
| 머리 먼저 만들기: 범위, 부품, 시험 순서 | [`plan-head.md`](hardware/docs/plan-head.md) |
| 일반 서보 버전 계획 | [`plan-hobby-servo.md`](hardware/docs/plan-hobby-servo.md) |
| 출력 설정(온도·서포트·브림)과 v1.1에서 바뀐 점 | [`hardware/design/dynamixel/v1.1/README.md`](hardware/design/dynamixel/v1.1/README.md) |
| 조립 가이드 설명과 검증 | [`hardware/assembly/`](hardware/assembly/) |
| 서보 원점, 혼 방향, 배선, 제어 | [`hardware/assembly/OPERATION.md`](hardware/assembly/OPERATION.md) |
| 서보 ID, 레지스터, 버스, 전원 | [`hardware/docs/hardware-notes.md`](hardware/docs/hardware-notes.md) |
| Fusion에서 재설계하는 방법 | [`hardware/design/FUSION_REDESIGN.md`](hardware/design/FUSION_REDESIGN.md) |
| 날짜별 설계 기록 | [`hardware/docs/design-log.md`](hardware/docs/design-log.md) |
| IMU 브리지 / 자작 HAT | [`software/firmware/imu_to_dxl/`](software/firmware/imu_to_dxl/) / [`hardware/electronics/hat/`](hardware/electronics/hat/) |

## 출처와 라이선스

- 원본: [pollen-robotics/microduck](https://github.com/pollen-robotics/microduck) (Apache-2.0),
  [pollen-robotics/microduck_rl](https://github.com/pollen-robotics/microduck_rl) (코드 Apache-2.0).
- `sim/models/**/*.stl` 과 그 수정본(`hardware/design/`, `hardware/printing_3d/`, `hardware/cnc_machining/`, `hardware/assembly/` 의 형상과 그림): **CC BY-NC-SA 4.0**, © Pollen Robotics — 비상업 용도 전용.
- 참고 프로젝트: [Open Duck Mini](https://github.com/apirrone/Open_Duck_Mini) (저장소 Apache-2.0, CAD 라이선스 확인 필요).
- 이 저장소는 Pollen Robotics / Hugging Face와 관련이 없는 개인 프로젝트다.
