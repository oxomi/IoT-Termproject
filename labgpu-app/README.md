# 언제비어? (labgpu-app)

연구실 공유 GPU 서버의 **현황 조회 · 예약 · 가용 알림** 서비스. 팀 꼬들대패 · 지능형IoT플랫폼 텀프로젝트 트랙 A.

```
랩 GPU 서버 ── agent/client.py (60초마다 nvidia-smi) ──▶ POST /api/v1/agent/snapshots
                                                           │
브라우저 ── 대시보드 / 예약 / 알림함 (15초 polling) ──▶ FastAPI ── PostgreSQL
```

## 구성

| 경로 | 내용 |
|---|---|
| `app/main.py` | FastAPI 앱, 세션 미들웨어, 10초 주기 상태 재평가 작업 |
| `app/services/state.py` | 상태 판별(UNKNOWN > IN_USE > RESERVED > AVAILABLE > CHECKING), AVAILABLE 전환 시 알림 생성 |
| `app/services/ingest.py` | Agent 스냅샷 수집(중복·역순·누락 처리) |
| `app/services/reservations.py` | 예약(SELECT FOR UPDATE → 겹침 검사 → 409) |
| `app/services/subscriptions.py` | 알림 신청(비면 알림)·취소, 알림함 |
| `app/cli.py` | GPU 서버 등록 CLI (사용자 추가도 가능) |
| `agent/` | GPU 서버용 Agent(표준 라이브러리만 사용), Mock Agent |
| `migrations/` | Alembic 마이그레이션 |
| `tests/` | pytest (상태 판별, 예약 충돌·인접, 알림 중복 방지 등) |

## 로컬 실행 (Windows, Docker 없이)

필요: Python 3.12, PostgreSQL 16

```powershell
# 1) DB 만들기 (psql은 PostgreSQL 설치 폴더의 bin)
psql -U postgres -c "CREATE USER labgpu WITH PASSWORD '비밀번호';"
psql -U postgres -c "CREATE DATABASE labgpu OWNER labgpu;"
psql -U postgres -c "CREATE DATABASE labgpu_test OWNER labgpu;"

# 2) 가상환경 + 패키지
cd labgpu-app
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt

# 3) 설정: .env.example을 .env로 복사하고 CHANGE_ME 값 채우기
copy .env.example .env

# 4) 테이블 생성
alembic upgrade head

# 5) GPU 서버 등록 (계정은 화면의 회원가입에서 아이디·비밀번호로 만든다)
python -m app.cli add-server --id lab-server-01 --name "연구실 GPU 서버" --source real
python -m app.cli add-server --id mock-server-01 --name "Mock 서버" --source mock

# 6) 실행
uvicorn app.main:app --host 0.0.0.0 --port 8080 --workers 1
```

브라우저에서 http://localhost:8080 → 로그인.

### 테스트

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://labgpu:비밀번호@localhost:5432/labgpu_test"
pytest
```
`TEST_DATABASE_URL`의 DB는 테스트마다 초기화되므로 **개발 DB와 다른 전용 DB**를 지정할 것. 지정하지 않으면 DB 테스트는 skip.

## 랩 GPU 서버에서 Agent 실행

랩 서버에는 **설치할 것이 없다** (python3 3.8+ 와 nvidia-smi만 있으면 됨, sudo 불필요).

```bash
# 개발 중: 노트북에서 역방향 터널을 열어 둔다 (랩 서버의 localhost:8080 → 노트북의 8080)
ssh -R 8080:localhost:8080 <계정>@<랩서버>

# 랩 서버에서: agent/ 폴더를 복사한 뒤, agent/ 가 들어 있는 상위 폴더에서 실행
export LABGPU_API_URL=http://localhost:8080
export SERVER_ID=lab-server-01
export AGENT_TOKEN=<.env의 AGENT_TOKEN>
python3 -m agent.client --dry-run --once      # 전송 없이 수집 결과만 확인
python3 -m agent.client --alias-map aliases.json   # 60초마다 전송 (tmux/nohup으로 유지)
```

- `aliases.json`: `{"리눅스계정": "웹 아이디"}`. 등록된 계정은 가명을 표시하고, 나머지는 리눅스 계정명을 표시한다. 프로세스 소유자를 읽을 수 없을 때만 `확인 불가`로 표시한다.
- GPU를 쓰는 사람의 웹 아이디가 진행 중인 예약의 예약자와 같으면, 그 예약 종료 시각이 "종료 예정"으로 표시된다.
- 배포 후에는 `LABGPU_API_URL`만 ROSA Route의 HTTPS 주소로 바꾸면 된다.

### Mock Agent (랩 서버 없이 시연·개발)

```powershell
$env:AGENT_TOKEN = "<AGENT_TOKENS의 mock 토큰>"
python -m agent.mock_agent --interval 60 --busy-cycles 3 --stop-after 10
```
GPU 0: 사용 중 → idle(알림 확인), GPU 1: 계속 idle, GPU 2: 계속 사용 중, GPU 3: 10주기 후 누락(UNKNOWN). 화면에 MOCK 표시.

## 배포 (ROSA/OpenShift)

`Dockerfile`(UBI Python 3.12, non-root)과 `k8s/` 매니페스트 → [k8s/README.md](k8s/README.md)

모니터링(`/metrics`, Prometheus)·JSON 요청 로그·Loki 검색 방법은 [observability/README.md](observability/README.md) 참고.

배포 전체 구조, 담당 작업과 이유, 쉬운 개념 설명 및 발표 예상 질문은 [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) 참고.

## 상태 판별 규칙

| 상태 | 조건 (위에서부터 우선) |
|---|---|
| UNKNOWN | 수집 오류·누락, 또는 마지막 수집 150초 초과 |
| IN_USE | 프로세스 ≥ 1, VRAM > 256MiB, 사용률 > 10% 중 하나. 단, 연산 사용률이 3분 연속 낮은 유휴 점유는 공유 가능 (종료 초과 작업 제외) |
| RESERVED | 진행 중 예약 또는 10분 안에 시작하는 예약 |
| AVAILABLE | idle_since부터 최신 샘플까지 180초 이상, 또는 종료 초과가 아닌 유휴 점유 (기존 프로세스 재개 가능성 표시) |
| CHECKING | 그 외 |

idle_since는 busy·오류·샘플 간격 90초 초과 시 초기화. 임계값은 모두 환경변수로 조정 가능(`app/config.py`).

## 알림 전달 방식

| 방식 | 조건 |
|---|---|
| 화면 토스트 + 배지 | 사이트가 열려 있을 때 |
| 데스크톱(Windows) 알림 | 사이트 탭이 열려 있고 브라우저 알림 권한 허용 (알림함 또는 '알림 신청' 클릭 시 요청) |
| 메일 | 사용자가 이메일을 등록했고 서버에 SMTP 설정이 있을 때. 사이트를 닫아도 받음 |

메일은 outbox 방식: 상태 전환 트랜잭션에서는 `notifications.email_status='PENDING'`만 기록하고,
백그라운드 워커가 `SELECT … FOR UPDATE SKIP LOCKED`로 하나씩 발송한다(실패 3회 → FAILED, 30분 지난 건 → EXPIRED).
SMTP 설정은 `.env.example` 참고, 확인은 `python -m app.cli send-test-mail --to 주소`.

## API 요약 (`/api/v1`)

| Method | Path | 설명 |
|---|---|---|
| POST | `/auth/signup`, `/auth/login`, `/auth/logout` · GET/PATCH `/auth/me` | 회원가입(아이디·비밀번호·이메일 선택), 세션 쿠키 로그인, 알림 메일 주소 변경 |
| GET | `/gpus`, `/gpus/{id}` | GPU 목록·상태별 counts |
| GET/POST | `/reservations` | 예약 목록 / 생성(겹치면 409) |
| DELETE | `/reservations/{id}` | 본인 예약 취소(시작 전) / 반납(진행 중), 끝난 예약은 409 |
| GET/POST | `/subscriptions` · DELETE `/subscriptions/{id}` | 가용 알림 신청 |
| GET | `/notifications` · PATCH `/notifications/{id}/read` | 알림함 |
| POST | `/agent/snapshots` | Agent 수집 데이터 (Bearer 토큰) |
| GET | `/healthz`, `/readyz` | 프로세스 / DB·마이그레이션 상태 |

오류 형식: `{"error": {"code": "RESERVATION_CONFLICT", "message": "이미 예약된 시간입니다."}}`.
상태를 바꾸는 요청에는 로그인 응답의 `csrf_token`을 `X-CSRF-Token` 헤더로 보낸다.
