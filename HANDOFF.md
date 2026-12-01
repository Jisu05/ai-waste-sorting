# 인수인계: 카메라 인식·학습·분류 규칙 (Jisu05 fork)

작성: 2026-12-01. 이 fork(`Jisu05/ai-waste-sorting`)의 **`handoff` 브랜치**에
지금까지의 카메라 쪽 작업이 모두 합쳐져 있습니다. 전체 프로젝트 상태와 Arduino
쪽은 [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md)를 먼저 읽으세요.
원본 저장소는 [lbgreen/ai-waste-sorting](https://github.com/lbgreen/ai-waste-sorting)이고
lbgreen은 원본에서 Arduino 작업을 계속하고 있습니다.

## 1. 저장소 구조와 브랜치

`handoff` = 원본 `main`(2026-12-01 기준 `395e883`) + 아래 브랜치 전부. 합친 상태에서
단위 테스트 21개 통과, 카메라 실행(DirectShow, 포커스/노출 옵션, `--status-json`,
모델 로드)을 확인했습니다. 이후 작업은 `handoff`에서 새 브랜치를 만들어 하세요.

| 브랜치 | 내용 | 원본 반영 상태 |
|---|---|---|
| `windows-c920e-camera` | Windows에서 C920e를 DirectShow+MJPG로 2초 안에 열기 (기본 방식은 약 91초) | **PR #1**, merge 대기. 원본과 충돌 없음 |
| `camera-focus-exposure-lock` | `--focus`, `--exposure`, `--white-balance` 옵션 (자동 초점/노출/화이트밸런스 끄기) | PR 전. PR #1 merge 후 보낼 것 |
| `aihub-cans-round2` | AI Hub 변환 스크립트, 2차 학습 기록 (맥주캔) | fork에만 있음 (실험) |
| `aihub-cups-round3` | 라벨 이름 매핑 오류 수정, 3차 학습 기록 (일회용 플라스틱컵) | fork에만 있음 (실험) |
| `sorting-rules-draft` | 분류 규칙 초안, 규칙 테스트, 라벨링 도구 | fork에만 있음 (초안) |

원본에 반영할 때는 위 순서대로 PR을 보내는 게 충돌이 가장 적습니다.

## 2. 환경 준비 (Windows)

```powershell
git clone https://github.com/Jisu05/ai-waste-sorting.git
cd ai-waste-sorting
git checkout handoff
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests
```

## 3. GitHub에 없는 파일 (일부러 올리지 않음)

| 파일 | 어디서 받나 | 넣을 위치 |
|---|---|---|
| 1차 모델 `small_portions_yolo26n.pt` (현재 기본 모델, SHA-256 `0a2390…ffce8`) | Jisu05 또는 lbgreen에게 **비공개로** 전달받기 ([docs/model_transfer.md](docs/model_transfer.md)) | `weights\` |
| 2차 모델 (SHA-256 `48995ceb…66f66`), 3차 모델 (SHA-256 `f6956b3b…02731`) | Jisu05 PC의 `C:\Users\lucys\waste_data\runs\waste_training\round2_taco_cans\weights\best.pt`, `…\round3_taco_cans_cups\weights\best.pt`. 필요하면 비공개로 전달받기 | 아무 곳 (실험용) |
| AI Hub "생활 폐기물 이미지" | **본인 계정으로 직접 신청해서 받기** (내국인만, 재배포 금지라 전달받으면 안 됨): https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=140 | 저장소 밖 폴더 |
| TACO 데이터 | 스크립트가 자동 다운로드 | 저장소 밖 폴더 |

모델과 데이터는 절대 `git add` 하지 마세요. `weights/`, `datasets/`, `runs/`, `captures/`는
`.gitignore`에 들어 있습니다. 저장소 폴더가 OneDrive 같은 동기화 폴더 안에 있으면
데이터셋과 학습 결과는 **저장소 밖**(예: `C:\Users\<you>\waste_data`)에 만드세요.

## 4. 카메라 실행

```powershell
.venv\Scripts\python.exe -m waste_sorter --camera 2 --weights weights\small_portions_yolo26n.pt --config config\small_portions_demo.json --focus 30 --exposure -6 --white-balance 4000
```

- 카메라 번호는 PC마다 다릅니다. Jisu05 노트북에서 C920e는 2번이었습니다
  (0번 내장 카메라, 1번 가상 카메라). 다시 꽂으면 바뀔 수 있습니다.
- 초점 30 / 노출 -6 / 4000K는 책상 기준 출발값입니다. 쓰레기통 설치 후 다시 정하세요.
  카메라는 다시 열 때마다 이 설정을 잊어버려서, 프로그램이 매번 다시 넣습니다.
- `B` 빈 트레이 기준 저장, `S` 사진 저장(`captures\`), `Q` 종료.
- Arduino 제어 화면과 연결할 때는 `--status-json`을 추가합니다 (lbgreen 작업, 자동 분류는 기본 꺼짐).

## 5. 학습 재현

자세한 과정과 결과: [docs/10_aihub_round2.md](docs/10_aihub_round2.md).

```powershell
cd C:\Users\<you>\waste_data          # 저장소 밖
$R = "<저장소 경로>"
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_taco.py"
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_small_portions.py" --output datasets/taco_small_portions
& "$R\.venv\Scripts\python.exe" "$R\scripts\prepare_aihub.py" --labels-tar "<1.Training 라벨링데이터 tar>" --images-tar "<맥주캔 tar>" --images-tar "<일회용음료수잔 tar>" --output datasets/aihub_cans_cups_v1
& "$R\.venv\Scripts\python.exe" "$R\scripts\combine_datasets.py" datasets/taco_small_portions datasets/aihub_cans_cups_v1 --output datasets/round3_taco_cans_cups
& "$R\.venv\Scripts\python.exe" "$R\scripts\train.py" --data datasets/round3_taco_cans_cups/dataset.yaml --weights "$R\weights\small_portions_yolo26n.pt" --device cpu --epochs 20 --imgsz 416 --batch 4 --small-portions --name round3
```

- AI Hub tar는 풀지 않고 그대로 넣으면 됩니다. 라벨 안의 클래스 이름은 폴더 이름과
  다를 수 있습니다(`페트병`→`페트병류`, `유리병`→`유리병류`, `비닐`→`비닐류`).
  변환 후 `selection.json`의 `unmapped_to_needs_review`가 비어 있는지 꼭 확인하세요.
- 학습용(`1.Training`) 사진은 학습용 라벨과, 검증용(`2.Validation`) 사진은 검증용 라벨과만 짝이 맞습니다.
- CPU(Intel Core Ultra 5)에서 20 epoch에 25~40분 걸렸습니다. 세션이 끊기면
  `YOLO("<run>\weights\last.pt").train(resume=True)`로 이어서 학습할 수 있습니다.

결과 요약 (검증 세트, 테스트 세트는 아직 사용 안 함):

| 모델 | TACO mAP@50 | TACO recall | AI Hub 캔+컵 mAP@50 |
|---|---|---|---|
| 1차 (현재 기본) | 0.197 | 0.160 | 0.345 |
| 2차 (+맥주캔) | 0.221 | 0.153 | 0.539 |
| 3차 (+플라스틱컵) | 0.262 | 0.325 | 0.960 |

AI Hub 점수는 같은 스타일 사진에서 잰 것이라 C920e 실제 성능을 뜻하지 않습니다.
기본 모델은 아직 바꾸지 않았습니다.

## 6. 분류 규칙

[docs/11_sorting_rules_draft.md](docs/11_sorting_rules_draft.md), `config/site_rules_draft.json`.
팀 답변(12/1): 칸 3개를 사람이 따로 수거, 재활용 칸은 나중에 사람이 다시 분류,
페트병·유리병은 차단, "비우고 헹궈서" 안내문으로 준비 상태 대체, 컵은 종이컵/플라스틱컵으로 나눔.
`site_verified: false`라서 아직 적용되지 않습니다. 남은 결정: 설치 장소, C920e로 정한 신뢰도 기준값,
담배꽁초 처리.

## 7. 다음에 할 일 (우선순위)

1. **lbgreen에게 PR #1 merge 요청**, 이어서 `camera-focus-exposure-lock` PR.
2. **종이컵 촬영**: C920e로 서로 다른 종이컵 10~20개 × 5장, 컵 번호 기록
   (같은 컵이 학습/검증에 섞이지 않게). `scripts\label_tool.py`로 박스 확인:
   `.venv\Scripts\python.exe scripts\label_tool.py captures\<세션> --names <dataset.yaml> --weights <모델>`
   (도구는 저장/불러오기만 테스트했고 실제 사진에서 써 본 적은 아직 없음).
   그다음 4차 학습에서 `cup`을 `paper_cup` / `plastic_cup`으로 나누기.
3. **AI Hub 추가 다운로드**: `1.Training/원천데이터/캔류/커피캔`, `종이류/종이봉투·노트·신문지`,
   `2.Validation`의 `페트병/페트병`, `플라스틱류/밀폐용기` + `2.Validation/라벨링데이터`.
4. **실제 설치 환경 테스트**: 카메라 고정, 조명, 초점·노출 값 결정, 실제 쓰레기로 평가 사진 수집.
   이 결과로 신뢰도 기준값을 정하고 기본 모델 교체 여부를 결정.
5. **Arduino 연결**: 신호등/LCD만 먼저 → 모터를 칸막이와 분리한 채 조금씩 → 원점 스위치 → 자동 분류.
   lbgreen과 누가 어느 PC로 테스트할지 먼저 정하세요.

## 8. 작업 규칙 (AGENTS.md 요약)

- 원본 저장소는 공개 상태 유지. 강제 push 금지, 다른 사람 작업 덮어쓰지 않기.
- 의미 있는 변경 후 `DEVELOPMENT_STATUS.md` 업데이트, 테스트 실행, 커밋·push.
- 학습 지표는 정직하게 기록. 인식 지표는 분류 정확도가 아님. 실험 모델이 기본 모델을 몰래 대체하면 안 됨.
- 섞인 쓰레기 차단, 애매하면 일반, 빈 트레이에서는 명령 없음, 한국 분리배출 규칙 유지.
