# 도구

PC에서 돌리는 프로그램. 대부분 저장소 맨 위의 `START_HERE.bat` 메뉴에서 실행된다.

| 폴더 | 내용 |
|---|---|
| `manager/` | START_HERE 메뉴 프로그램: U2D2·모터 설정, 디버깅, 로봇 설정값 |
| `design/` | 설계 스크립트: 치수 추출, 출력용 형상 만들기, 도면, 간섭·강도 검사 |
| [`fusion/`](fusion/) | Fusion 안에서 실행하는 스크립트, 매개변수 CSV |
| `assembly/` | 조립 가이드 만들기: 구멍·나사 계산, 그림, PDF |

자주 쓰는 명령 (저장소 맨 위에서 실행):

```bash
uv run python tools/design/collect_step_parts.py    # 부품 STEP을 hardware/design/step_files/parts 로 모으기 (--check 는 비교만)
uv run python tools/design/parts_table.py           # 부품 치수표
uv run --with pytest pytest tools/manager/tests     # 메뉴 프로그램 시험
```
