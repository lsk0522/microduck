# .bat 파일 설명

`.bat` 은 Windows에서 더블클릭하면 안에 적힌 명령을 차례로 실행하는 파일이다.
이 저장소에서는 긴 명령을 외우지 않고 번호로 실행하려고 쓴다.

**평소에는 맨 위 폴더의 `START_HERE.bat` 하나만 더블클릭하면 된다.** 메뉴에서 번호를 고르면 아래 파일이 실행된다.

## 자주 쓰는 순서

1. 처음 한 번: 메뉴 **0** (환경 설치)
2. GitHub의 최신 파일 받기: 메뉴 **7**
3. 로봇 모델 보기: 메뉴 **1**
4. 출력·가공 파일 열기: `.bat` 없이 `ready_to_use` 폴더를 바로 연다

## 맨 위 폴더의 파일

| 파일 | 하는 일 |
|---|---|
| `START_HERE.bat` | 메인 메뉴. 번호 외에 `D` README, `G` GitHub 페이지, `F` 폴더 열기, `Q` 끝내기 |
| `install_microduck_to_desktop.bat` | 새 PC에 처음 설치할 때만 쓴다. 바탕화면에 저장소를 받고 바로가기를 만든 뒤 `setup.bat` 을 실행한다. 이미 설치한 PC에서는 필요 없다 (바탕화면이 OneDrive에 있으면 그쪽에 하나 더 생길 수 있음) |

## 메뉴 번호별 파일 (`bat` 폴더)

"파일 변경"은 GitHub에 올라가 있는 파일을 PC에서 다시 만든다는 뜻이다. 실행하면 PC가 GitHub와 달라질 수 있다.

| 메뉴 | 파일 | 하는 일 | 먼저 필요한 것 | 파일 변경 |
|---|---|---|---|---|
| 0 | `setup.bat` | uv(파이썬 관리 도구)와 `.venv` 환경을 설치하고 확인 | 인터넷 | 없음 |
| 1 | `view_model.bat` | MuJoCo 3D 창으로 로봇 모델 보기. 장면 5개 중 선택하거나 경로 입력 | 0 | 없음 |
| 2 | `check_torque.bat` | 서보·전압·자세를 골라 무게와 버티는 힘 계산. 결과는 `logs\` | 0 | 없음 |
| 3 | `build_bom.bat` | 부품 목록을 다시 만들고 Excel로 열기 | 0, Excel 닫기 | **`bom\BOM.xlsx`, CSV** |
| 4 | `plates_dxf.bat` | 원본 메시에서 판 외곽 DXF를 다시 뽑기. **주문용 아님**, 주문용은 `ready_to_use\cnc_plates` | 0 | `cad\plates\dynamixel` |
| 5 | `joint_frames.bat` | 관절 위치·축·링크 길이를 뽑아 Fusion 매개변수 CSV로 저장 (1배, 1.5배) | 0 | `cad\reference`, `cad\hobby_servo`, `cad\fusion\params` 의 CSV·JSON |
| 6 | `render_images.bat` | 모델을 세 방향에서 그린 이미지 저장 (`renders\`) | 0 | 없음 |
| 7 | `update.bat` | GitHub에서 최신 파일을 받고(`git pull`) 파이썬 패키지 갱신 | Git, 인터넷 | GitHub와 같게 맞춤 |
| 8 | `get_reference_repos.bat` | 참고 저장소 3개를 `external\` 에 받기 | Git, 인터넷 | 없음 |
| 9 | `policy_sim.bat` | 학습된 걷기 정책(`.onnx`)을 키보드로 조종. Windows에서는 실험적 | 8 | 없음 |
| 10 | `train_walk.bat` | 걷기 학습. 내 GPU 또는 Hugging Face Jobs(**유료**) | 8, NVIDIA GPU | 없음 |
| 11 | `assembly_guide.bat` | 조립 가이드 PDF 다시 만들기. 구멍·나사 재계산은 선택 | 0, 인터넷 | `docs\assembly` |
| 12 | `collect_files.bat` | 설계가 바뀐 뒤 `ready_to_use` 를 최신 파일로 다시 채우기 | 0 | `ready_to_use` |
| — | `_env.bat` | 다른 파일이 함께 쓰는 설정. 직접 실행하지 않는다 | — | 없음 |

## 주의할 점

- **메뉴 3:** `BOM.xlsx` 를 새로 덮어쓴다. Excel에 직접 적은 가격은 사라지므로 먼저 다른 이름으로 저장한다.
- **메뉴 7이 "Pull failed" 로 멈출 때:** PC에서 바꾼 파일이 GitHub에서도 바뀐 경우다. 파일은 덮어쓰지 않고 그대로 남는다.
- **메뉴 9·10:** Pollen의 `microduck_rl` 이 Linux + CUDA 기준이라 Windows에서 설치가 실패할 수 있다. Ubuntu나 WSL2에서 [`plan.md`](../plan.md) 6절 명령을 쓴다.
- **`logs\` 안의 `.bat`, `.cmd`:** 예전 시험과 커밋에 쓴 파일이다. `*_commit.cmd`, `design_push.cmd` 는 GitHub에 바로 올리므로 실행하지 않는다.
- 배치 파일 안의 메시지는 글자가 깨지지 않게 영어만 쓴다.
