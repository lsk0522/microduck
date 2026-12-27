# 재설계 결과

출력·가공에 바로 쓰는 파일만 필요하면 [`../../ready_to_use/`](../../ready_to_use/) 를 연다. 여기는 원본이다.
작업 방법: [`../FUSION_REDESIGN.md`](../FUSION_REDESIGN.md)

```
redesign/
├── dynamixel/          다이나믹셀 XL330 (원본 크기)
│   ├── v1.0/           원작과 같은 형상: parts, drawings, mjcf, verify, BOM
│   ├── v1.1/           ★ 최신. FDM 출력용으로 고친 판: print, parts, assembly, verify
│   └── cnc/            판 4종 주문용 STEP·DXF·도면
├── hobby_servo/v1.0/   일반 서보 (MG996R + MG90S, 1.5배)
├── mg996r/v1.0/        14축 전부 MG996R (1.5배)
└── tools/              설계·검증 스크립트
```

`v1.1` 이나 `cnc` 를 고친 뒤에는 `uv run python cad/tools/collect_ready_files.py` 로 `ready_to_use/` 도 맞추고 함께 커밋한다.

## 설계 규칙 (`plan.md` §4)

- 관절 이름·순서·회전 방향·가동 범위는 원본(`../reference/microduck/robot_walk.xml`)과 동일하게 유지.
- HOME 자세에서 무게중심이 발목 축 위.
- 질량은 실측값을 MJCF에 기입.

## 검증

```bash
uv run --with mujoco --with trimesh python sim/check_model.py cad/redesign/dynamixel/v1.0/mjcf/scene_allcollisions.xml
```

## 라이선스

원본 STL을 수정해 만든 메시는 **CC BY-NC-SA 4.0** 를 따르고 Pollen Robotics 출처를 표기한다.
처음부터 새로 그린 부품은 자유롭게 정할 수 있다.
