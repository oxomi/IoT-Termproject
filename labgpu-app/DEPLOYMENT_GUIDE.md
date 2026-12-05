# 언제비어? 배포 전체 설명서와 발표 예상 질문

> 팀 꼬들대패 · 배포 담당자 학습 및 발표용 · 2026-12-05 기준
>
> 이 문서에서 **“네가 한 작업”은 배포 담당으로 이번 작업 브랜치에서 구성·추가·검증한 범위**를 뜻해.
> 기존 개발자가 만든 서비스와 기본 배포 구성을 이어받았다는 점을 전제로 설명할게.
> **설명해야 할 범위는 기존 구성까지 포함한 배포 전체**야. 작업자를 구분하는 것은 기여를 정확히 말하기 위한 것이고,
> 기존 배포의 동작도 아래에서 단계별로 설명해.
> 설정은 저장소 코드 기준이고, 실행 성공은 기록된 CI 결과와 콘솔 검증 기준이야.

## 0. 가장 먼저 기억할 핵심

**네가 한 일은 “이미 실행 중이던 서비스를, 변경할 때마다 테스트하고 자동으로 배포하며 운영 상태까지 확인할 수 있게 만든 것”이야.**

발표에서는 이렇게 설명하면 돼.

> “기존 팀원이 만든 웹앱과 OpenShift 배포를 인수한 뒤, 배포 자동화와 운영 관측을 담당했습니다.
> GitHub에 코드를 push하면 Tekton이 격리된 DB에서 테스트하고 이미지를 빌드합니다.
> 성공한 이미지 버전을 Git에 기록하면 Argo CD가 자동으로 배포합니다.
> 배포 후에는 Prometheus로 요청 지표를, Loki로 요청 로그를 확인하도록 구성했습니다.”

처음에는 **1~2절**로 구조와 네 역할을 이해하고, **3절 전체**에서 기존 배포를 익혀.
그다음 **4~8절**에서 기존 배포 위에 연결한 자동화와 관측 기능을 보면 돼.
발표 전에 **11절 예상 질문**과 **12절 짧은 발표 흐름**을 읽으면 돼.

---

## 1. 내가 맡은 범위는 어디까지인가?

### 1-1. 기존에 있었던 것과 이번에 추가한 것

| 구분 | 내용 | 발표할 때의 표현 |
|---|---|---|
| 기존 개발자가 준비 | FastAPI 서비스, 웹 화면, GPU Agent, 예약·알림 기능, PostgreSQL, Alembic, 기존 앱 테스트 | “팀원이 개발한 서비스를 이어받았습니다.” |
| 기존 배포 기반 | Dockerfile, OpenShift 앱·DB·Service·Route·PVC·Secret 설정, 수동 빌드 및 배포 | “기존 컨테이너화와 기본 배포 구성을 분석하고 활용했습니다.” |
| 네가 추가한 CI | GitHub Actions → Tekton 실행, 격리된 테스트 DB, 테스트 후 이미지 빌드, 실행 결과 확인 | “코드 변경을 자동으로 검증하고 빌드하도록 구성했습니다.” |
| 네가 추가한 GitOps | GitOps용 웹앱 설정, 이미지 digest 자동 커밋, Argo CD 등록 및 자동 동기화 | “검증된 이미지가 Git을 거쳐 자동 배포되도록 연결했습니다.” |
| 네가 추가한 모니터링 | `/metrics`, 요청 수·응답 시간 지표, ServiceMonitor, PrometheusRule, 조회 쿼리 | “앱의 동작 상태를 수치로 확인할 수 있게 했습니다.” |
| 네가 추가한 로깅 | JSON 요청 로그, 요청 ID, Agent·백그라운드 작업 이벤트 정리, Loki 조회 확인 | “문제 요청을 중앙 로그에서 찾을 수 있게 했습니다.” |
| 네가 수행한 검증 | 실제 CI 성공, 자동 이미지 반영·Pod 교체, 앱 상태, Prometheus 지표, Loki 로그 확인 | “설정 파일 작성에 그치지 않고 실제 실행으로 검증했습니다.” |

기존 Dockerfile을 처음부터 만든 것은 아니야. 이번에는 JSON 로그와 중복되는 Uvicorn 기본 접근 로그를 끄는 변경을 했어.
기존 50개 앱 테스트도 원래 있던 기반이고, 이번 관측 기능 테스트 6개를 추가해 총 56개가 된 거야.
CI 전달·이미지 반영 스크립트에는 별도 테스트 9개를 추가했어.

### 1-2. 수업 항목과 연결

| 번호 | 항목 | 이 프로젝트에서 보여줄 근거 |
|---|---|---|
| 필수 1 | 컨테이너 이해·Docker | 기존 Dockerfile, Docker 전략 BuildConfig, 이미지 빌드·실행 |
| 필수 3 | Pod 배포·구성 | 기존 앱 Deployment와 DB StatefulSet, Service·Route·PVC 및 실행 상태 |
| 필수 4 | CI/CD | GitHub push → Tekton 테스트·빌드 → 성공 결과 확인 |
| 필수 6 | GitOps 배포 자동화 | 검증 이미지의 Git 반영 → Argo CD 자동 동기화 |
| 선택 7 | 모니터링 | Prometheus 앱 지표 수집과 콘솔 그래프 |
| 선택 8 | 로깅 | JSON 요청 로그와 Loki 중앙 조회 |

이 표는 구현과 증빙의 연결이야. 최종 평가 기준 충족 여부는 수업의 세부 기준을 따라야 해.
공용 클러스터를 이용했으므로 “클러스터를 직접 구축했다”거나 “LokiStack을 직접 설치했다”고 설명하면 안 돼.

---

## 2. 전체 구조를 먼저 이해하자

### 2-1. 서비스가 실제로 돌아가는 구조

```mermaid
flowchart LR
    User[사용자 브라우저] -->|HTTPS| Route[OpenShift Route]
    Agent[GPU 서버의 Agent] -->|스냅샷 전송| Route
    Route --> Service[앱 Service :8080]
    Service --> App[FastAPI 앱 Pod]
    App --> DBService[DB Service :5432]
    DBService --> DB[PostgreSQL Pod]
    DB --> PVC[PVC: DB 데이터 보관]
    Prometheus[공용 Prometheus] -->|30초마다 /metrics 수집| Service
    App -->|stdout JSON| Collector[클러스터 로그 수집기]
    Collector --> Loki[공용 Loki]
```

**웹앱은 GPU 연산을 직접 실행하는 서비스가 아니야.** 외부 GPU 서버의 Agent가 사용 현황을 보내면,
웹앱이 이를 저장·판별하고 사용자가 조회·예약할 수 있게 하는 구조야.
따라서 OpenShift 앱 Pod에 GPU가 붙어 있어야 하는 구조는 아니야.

FastAPI가 API와 웹 화면을 함께 제공하므로, 이번 배포에는 별도 프론트엔드 서버가 없어.
GPU Agent의 주기적 전송과 브라우저의 조회도 HTTP 요청 수·로그에 나타나.

### 2-2. 코드를 수정했을 때 배포되는 구조

```mermaid
flowchart TD
    Push[feat/tekton-ci에 앱 코드 push] --> Actions[GitHub Actions]
    Actions --> Unit[CI 스크립트 테스트]
    Unit --> Tekton[Tekton PipelineRun 생성]
    Tekton --> Test[임시 PostgreSQL로 앱 테스트]
    Test --> Build[같은 커밋으로 이미지 빌드]
    Build --> Registry[OpenShift 내부 이미지 레지스트리]
    Build --> Publish[Actions가 이미지 digest를 Git에 커밋]
    Publish --> Argo[Argo CD가 Git 변경 감지]
    Argo --> Deploy[Deployment 갱신 및 Pod 교체]
```

여기서 **실행 중인 서비스의 요청 흐름**과 **새 버전을 배포하는 흐름**은 다른 흐름이야.
사용자가 로그인할 때마다 CI가 실행되는 게 아니고, 개발자가 지정된 브랜치에 코드를 push할 때 CI가 실행돼.

### 2-3. 이름이 헷갈릴 때

| 이름 | 의미 |
|---|---|
| 언제비어? | 사용자에게 보이는 서비스 이름 |
| 꼬들대패 | 팀 이름 |
| `team21` | 사용한 OpenShift 로그인 계정 |
| `team2` | 앱과 CI가 실행되는 OpenShift 프로젝트/namespace |
| Argo CD AppProject `team2` | Argo CD에서 앱의 저장소·배포 대상 등을 묶고 제한하는 별도 객체 |
| `labgpu-app` | 앱 Deployment·Service·Route 및 Argo CD Application 이름 |
| `labgpu-db` | PostgreSQL 관련 리소스 이름 |
| `labgpu-ci` | Tekton 파이프라인 정의 이름 |
| `labgpu-app-ci` | CI 이미지용 BuildConfig·ImageStream 이름 |
| `feat/tekton-ci` | 현재 CI와 Argo CD가 사용하는 작업 브랜치 |

`team21` 계정으로 접속했다고 프로젝트 이름도 team21인 것은 아니야.
또 OpenShift namespace와 Argo CD AppProject는 이름만 같고 서로 다른 설정이야.

---

## 3. 컨테이너와 OpenShift 배포는 어떻게 되어 있나?

### 3-1. Dockerfile → 이미지 → 컨테이너 → Pod

**Dockerfile은 만드는 방법, 이미지는 만들어진 실행 패키지, 컨테이너는 그것을 실행한 상태**라고 생각하면 돼.
OpenShift에서는 컨테이너를 Pod 안에서 실행하고 Deployment가 앱 Pod를 관리해.

현재 Dockerfile은 Red Hat UBI 기반 Python 3.12 이미지를 사용해.
의존성을 설치하고 앱·마이그레이션 파일을 넣은 다음, Uvicorn으로 8080 포트에서 실행해.
루트 사용자가 아닌 UID 1001을 지정하고, 파일 권한은 OpenShift의 임의 UID 실행 환경을 고려했어.

빌드는 OpenShift BuildConfig의 **Docker 전략**을 사용해 Dockerfile을 처리해.
발표에서는 “Dockerfile로 컨테이너 이미지를 빌드했다”고 설명하면 돼.
로컬 PC에서 Docker 데몬을 실행해 배포한 구조는 아니야.

### 3-2. 각 OpenShift 리소스가 필요한 이유

| 리소스 | 쉽게 말하면 | 현재 역할 |
|---|---|---|
| Deployment | 앱 실행 개수와 버전을 관리하는 설정 | 웹앱 1개를 유지하고 새 이미지가 오면 Pod 교체 |
| Pod | 컨테이너가 실행되는 단위 | 웹앱 컨테이너 실행, 시작 전에 마이그레이션 수행 |
| Service | Pod가 교체되어도 유지되는 내부 연결 주소 | 앱 8080, DB 5432로 연결 |
| Route | 외부 사용자가 들어오는 주소 | HTTPS로 앱 Service에 연결 |
| ConfigMap | 일반 설정 보관 | HTTPS 쿠키 설정, SMTP 서버 정보, 서비스 기본 URL 등 |
| Secret | 비밀 설정을 분리하는 객체 | DB 접속 정보, 앱 세션·Agent 관련 비밀 설정 등 |
| StatefulSet | DB처럼 상태가 있는 작업의 실행 관리 | PostgreSQL 16, 복제본 1개 |
| PVC | 저장 공간 사용 요청 | DB 데이터용 1Gi 저장 공간 |

앱 Pod 이름이나 IP는 배포 때 바뀔 수 있어. Service가 그 앞에서 안정적인 연결 대상을 제공하고,
Route는 사용자가 접근하는 외부 주소를 유지해 주는 거야.

### 3-3. 외부 주소와 HTTPS

[서비스 로그인 페이지](https://labgpu-app-team2.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com/login)

Route는 `edge` TLS 종료를 사용해. **브라우저 → OpenShift 라우터 구간은 HTTPS**이고,
라우터에서 TLS를 처리한 뒤 앱 Service의 HTTP 포트로 전달해. HTTP 접속은 HTTPS로 리다이렉트해.
따라서 “앱 Pod까지 모든 구간을 TLS로 암호화했다”는 설명은 현재 설정과 달라.

`APP_BASE_URL`도 이 운영 주소로 고정해서 메일 등에 들어가는 링크가 실제 서비스 주소를 가리키게 했어.
SMTP 관련 설정이 존재한다는 것과 실제 메일 발송이 검증됐다는 것은 별개야.

### 3-4. DB 데이터와 마이그레이션

앱 Pod를 교체해도 DB는 별도 StatefulSet과 PVC를 사용해 데이터를 유지해.
테스트 때문에 운영 DB를 비우거나 새 DB로 갈아 끼우는 구조가 아니야.
단, **PVC가 있다는 것은 백업이 있다는 뜻은 아니야.** 데이터 오삭제까지 복구하는 백업·복원 체계는 이번 범위에 없어.

앱 Pod가 시작될 때 `migrate`라는 initContainer가 `alembic upgrade head`를 먼저 실행해.
쉽게 말해 “새 앱이 요구하는 DB 테이블 구조를 먼저 준비한 후 앱을 시작한다”는 뜻이야.
initContainer가 실패하면 앱 컨테이너는 시작하지 못해.

GitOps에서 `migrate`와 `app`에 **같은 이미지 digest**를 적용해.
DB 구조를 준비하는 코드와 서비스 코드가 서로 다른 버전이 되는 일을 막기 위한 거야.

### 3-5. 살아 있는지와 요청을 받아도 되는지는 다르다

| 확인 | 현재 경로 | 의미 | 실패했을 때 |
|---|---|---|---|
| Liveness | `/healthz` | 앱이 간단한 요청에 응답하는지 | 설정된 실패 기준을 넘으면 컨테이너 재시작 대상 |
| Readiness | `/readyz` | DB 연결과 Alembic 버전이 준비됐는지 | Ready 상태에서 제외되어 정상 트래픽 대상에서 빠짐 |

`/healthz`가 200이어도 DB가 준비되지 않아 `/readyz`는 503일 수 있어.
DB 장애 때 앱을 계속 재시작시키는 것보다, 요청을 받을 준비가 됐는지 구분하는 게 중요해.

### 3-6. 자원과 보안 설정

앱·DB 각각 CPU 요청량 `100m`(0.1코어), 메모리 요청량 `256Mi`, 메모리 상한 `512Mi`를 설정했어.
요청량은 스케줄링 때 필요한 자원을 판단하는 기준이고, 상한은 사용할 수 있는 최대치에 관한 설정이야.
현재 앱·DB에는 CPU 상한은 별도로 지정하지 않았어.

컨테이너에는 non-root 실행, 권한 상승 금지, Linux capability 제거, 기본 seccomp 적용 설정이 있어.
이것은 기존 배포 기반을 유지한 부분이야.

### 3-7. 처음 서비스 하나를 올릴 때 실제로 어떤 순서였나?

아래는 **기존 `k8s/` 파일과 README에 정의된 최초 배포 흐름**이야.
기존 개발자가 실제로 입력한 모든 명령의 이력이 남아 있는 것은 아니므로, 설정에 따른 동작을 설명하는 것으로 이해하면 돼.
이미 GitOps로 운영 중인 현재 환경에 이 순서를 다시 실행하라는 뜻은 아니야.

| 순서 | 기존 작업 | 실제로 일어나는 일 | 필요한 이유 |
|---|---|---|---|
| 1 | `oc login`, `oc project` | 클러스터에 인증하고 작업 namespace 선택 | 어느 환경에 리소스를 만들지 결정 |
| 2 | `create-secrets.ps1` | DB·앱 Secret 준비 | 앱과 DB가 같은 접속 정보를 사용하도록 연결 |
| 3 | `oc apply -k k8s/` | 빌드·DB·앱·네트워크 리소스를 API에 등록 | 원하는 배포 구성을 클러스터에 전달 |
| 4 | DB Pod·PVC 준비 | PostgreSQL이 저장 공간을 연결하고 기동 | 앱이 사용할 DB 준비 |
| 5 | `oc start-build labgpu-app --follow` | GitHub main 소스를 받아 Dockerfile로 이미지 빌드 | 실행할 앱 패키지 생성 |
| 6 | ImageStreamTag 갱신 | 빌드 결과를 `labgpu-app:latest`에 연결 | 새 이미지가 만들어졌음을 표시 |
| 7 | Deployment 이미지 트리거 | 앱·migrate 이미지 필드 갱신, 새 Pod 생성 | 빌드 결과를 실행 환경에 반영 |
| 8 | migrate → app | Alembic으로 DB 구조 준비 후 Uvicorn 시작 | 새 앱이 사용할 DB 버전 맞추기 |
| 9 | readiness 확인 | DB·마이그레이션이 준비된 앱이 서비스 대상이 됨 | 준비되지 않은 앱으로 요청이 가는 상황 줄이기 |
| 10 | Route 주소·GPU 서버 등록·Agent 연결 | 외부 접속과 실제 데이터 전송 확인 | 화면만 뜨는 상태에서 실제 서비스 상태로 완성 |

`oc apply`는 “이 리소스들이 이런 상태였으면 한다”는 정의를 등록하는 명령이야.
명령이 끝났다고 이미지 빌드, DB 시작, 앱 준비까지 한꺼번에 끝나는 것은 아니야.
각 컨트롤러가 그 정의를 보고 비동기적으로 작업하므로 `rollout status`, Pod 상태, readiness를 따로 확인해.

### 3-8. Dockerfile을 한 줄씩 설명하면?

| 설정 | 쉬운 설명 | 배포상 의미 |
|---|---|---|
| `FROM .../ubi9/python-312:latest` | Python 3.12 실행 환경에서 시작 | Python을 서버마다 수동 설치하지 않고 기반 이미지 활용 |
| `WORKDIR /opt/app-root/src` | 이후 작업과 앱 실행의 기준 폴더 지정 | 앱 모듈·Alembic 파일을 찾는 기준 경로 |
| `COPY ... requirements.txt .` | 필요한 패키지 목록 복사 | 의존성 설치 준비 |
| `RUN pip install ...` | 이미지 빌드 중 패키지 설치 | 컨테이너를 시작할 때마다 설치하지 않도록 이미지에 포함 |
| `COPY ... alembic.ini`, `migrations`, `app` | 실행에 필요한 설정·DB 변경 코드·앱 복사 | 앱과 DB 구조 변경 코드를 같은 이미지에 포함 |
| `--chown=1001:0` | 복사한 파일의 소유자·그룹 지정 | OpenShift의 UID·그룹 권한 모델 고려 |
| `USER 1001` | 이미지 기본 실행 사용자를 non-root로 설정 | 루트 권한으로 앱을 실행할 필요를 줄임 |
| `ENV PYTHONUNBUFFERED=1` | Python 출력 버퍼링을 줄임 | stdout 로그가 늦게 나타나는 현상 줄이기 |
| `EXPOSE 8080` | 이미지가 사용하는 포트를 표시 | 포트 정보이며 외부 공개 설정 자체는 아님 |
| `CMD [...]` | 컨테이너 기본 시작 명령 지정 | Uvicorn으로 FastAPI 앱 실행 |

`RUN`은 **이미지를 만드는 시점**, `CMD`는 **그 이미지로 컨테이너를 시작하는 시점**의 명령이야.
`requirements.txt`를 앱 코드보다 먼저 복사한 구조는 의존성이 그대로인 빌드에서 해당 계층의 캐시를 활용하기 유리해.
실제 캐시 사용 여부는 빌드 환경에 따라 달라.

Uvicorn의 `app.main:app`은 `app/main.py`에 있는 `app` 객체를 실행하라는 뜻이야.
`--host 0.0.0.0`은 컨테이너 내부의 루프백 주소에만 묶지 않고 Pod 네트워크에서 접근 가능하게 해.
`--proxy-headers`는 앞단 라우터가 전달하는 원래 요청 정보를 해석하도록 하는 설정이고,
현재 `--forwarded-allow-ips '*'`로 전달 헤더의 신뢰 범위를 넓게 두고 있어.
이 설정만으로 아무 클라이언트의 전달 헤더도 안전하다는 뜻은 아니며, 실제 접근 경로와 함께 관리해야 해.

`.dockerignore`는 `.env`, 가상환경, 테스트·Agent 폴더 등을 빌드 컨텍스트에서 제외해.
현재 Dockerfile도 필요한 파일만 명시적으로 복사하므로 운영 비밀값을 이미지에 함께 넣는 방식이 아니야.
`.gitignore`와 `.dockerignore`는 각각 Git 추적과 이미지 빌드 컨텍스트라는 서로 다른 대상을 관리해.

### 3-9. BuildConfig·Build·ImageStream·Registry는 어떻게 다른가?

| 이름 | 비유 | 실제 의미 |
|---|---|---|
| BuildConfig | 반복 사용할 제작 방법 | 소스 위치, Dockerfile, 결과 저장 대상을 정의 |
| Build | 제작 작업 한 번 | 실제 실행 및 성공·실패 결과 |
| ImageStream | 이미지 이름·버전 안내판 | OpenShift에서 이미지 참조와 태그 변경을 관리 |
| ImageStreamTag | 안내판의 특정 이름표 | 예: `labgpu-app:latest` |
| Registry | 만들어진 패키지를 보관하는 창고 | 컨테이너 이미지 데이터를 저장·전달 |

기존 BuildConfig `labgpu-app`은 `main`을 보고 `contextDir: labgpu-app`을 기준으로 빌드해.
저장소 루트가 아니라 앱 폴더 안의 Dockerfile과 파일들을 사용한다는 뜻이야.
`runPolicy: Serial`은 이 BuildConfig의 빌드들을 순차 실행하도록 설정한 것이야.

기존 `build.yaml`에는 GitHub push를 받는 빌드 webhook 트리거가 정의돼 있지 않아.
따라서 **main push만으로 빌드가 시작되는 설정은 아니었고**, 사람이 `oc start-build`를 실행해야 했어.
반면 빌드 후 이미지 변경을 앱에 반영하는 트리거는 Deployment에 이미 있었어.

즉, 기존 방식은 **“빌드 시작은 수동, 빌드된 이미지의 반영은 자동”**이야.
기존 배포에 자동화가 전혀 없었다고 말하는 것도 정확하지 않아.

### 3-10. 기존 이미지 트리거와 지금 GitOps의 차이

기존 Deployment의 `image.openshift.io/triggers` annotation은 ImageStreamTag가 바뀌면
`app` 컨테이너와 `migrate` initContainer의 이미지 필드를 바꾸도록 정의돼 있었어.
기존 ImageStream의 `lookupPolicy.local: true`는 프로젝트 안에서 `labgpu-app:latest` 같은 짧은 이미지 이름을 해석하도록 돕는 설정이야.

| 비교 | 기존 `k8s/` 방식 | 현재 `gitops/` 방식 |
|---|---|---|
| 소스 기준 | BuildConfig의 main | push된 feat/tekton-ci의 커밋 SHA |
| 빌드 시작 | 사람이 `oc start-build` 실행 | Actions가 Tekton을 실행 |
| 빌드 전 검증 | 이 수동 배포 정의에는 테스트 단계 없음 | 격리 DB에서 앱 테스트 후 빌드 |
| 이미지 참조 | ImageStreamTag 변경을 트리거로 반영 | 검증 결과 digest를 Git에 기록 |
| Deployment 갱신 주체 | OpenShift 이미지 변경 트리거 | Argo CD |
| 일반 설정 변경 | `oc apply`, `oc set data` 등 | GitOps YAML 변경 후 동기화 |
| DB·Secret 기반 | 기존 DB·PVC·Secret | 그대로 활용, 웹앱 Argo 관리 범위 밖 |

이전 방식의 이미지 트리거를 남긴 채 Argo CD도 이미지 필드를 관리하면, 두 관리 주체가 서로 다른 기준으로 변경할 수 있어.
그래서 지금은 이미지 필드를 무시하는 방식 대신 **트리거를 제거하고 Git을 기준으로 관리**하게 했어.

### 3-11. 환경변수와 Secret은 앱에 어떻게 들어가나?

앱과 migrate 모두 `envFrom`으로 `labgpu-config` ConfigMap과 `labgpu-app` Secret을 읽어.
컨테이너가 시작할 때 그 키들이 환경변수로 전달되고, 앱의 `Settings`가 읽는 구조야.
로컬에서는 `.env`를 쓸 수 있지만 배포 이미지에는 `.env`를 넣지 않아.

| 설정 | 저장 위치/공급 방식 | 왜 필요한가? |
|---|---|---|
| `DATABASE_URL` | 앱 Secret | DB 주소·DB명·계정·비밀번호를 앱에 전달 |
| `POSTGRESQL_USER/PASSWORD/DATABASE` | DB Secret | PostgreSQL 이미지의 초기 DB 설정에 사용 |
| `SESSION_SECRET` | 앱 Secret | 로그인 세션 쿠키의 서명 검증에 사용 |
| `AGENT_TOKEN` | 앱 Secret 및 외부 Agent 환경 | 데이터 전송 Agent 인증 |
| `SESSION_HTTPS_ONLY` | ConfigMap | 세션 쿠키를 HTTPS 요청에만 보내도록 설정 |
| `SMTP_HOST/PORT/SECURITY` | ConfigMap | 메일 서버와 전송 방식 설정 |
| `SMTP_USERNAME/PASSWORD`, `MAIL_FROM` | 설정 시 앱 Secret | 메일 계정과 발신 주소 전달 |
| `APP_BASE_URL` | ConfigMap, 현재는 GitOps patch | 알림 메일 등에서 실제 서비스 주소 생성 |

`DATABASE_URL`의 호스트는 Pod IP가 아니라 **`labgpu-db` Service 이름**이야.
같은 namespace의 클러스터 DNS를 통해 DB Service를 찾으므로 DB Pod가 바뀌어도 앱 설정을 매번 고칠 필요가 없어.

이 앱은 시작 시 환경변수를 읽고 설정 객체를 캐시해.
ConfigMap·Secret의 값을 수정했다고 기존 프로세스의 환경변수가 즉시 새 값이 되는 것은 아니야.
현재 GitOps에도 ConfigMap 변경마다 자동 재시작시키는 checksum annotation이나 별도 reloader는 없어.
**설정 변경을 실행 중인 앱에 반영하려면 적절한 Pod 교체가 필요하다**는 점을 기억하면 돼.

### 3-12. 기존 Secret 생성 스크립트가 실제로 하는 일

1. 현재 프로젝트를 대상으로 하고, 로컬 `labgpu-app/.env`가 있으면 일부 설정을 읽어.
2. DB 사용자·DB명은 `labgpu`로 정하고, DB 비밀번호와 세션 키는 무작위로 새로 만들어.
3. DB 초기화용 Secret `labgpu-db`와 같은 비밀번호를 담은 앱 `DATABASE_URL`을 만들어.
4. Agent 토큰은 `.env`에 있으면 재사용하고, 없으면 새로 만들어.
5. `.env`에 SMTP 계정·비밀번호·발신 주소가 있으면 앱 Secret에 포함해.
6. 값을 임시 파일로 `oc create secret`에 전달하고 임시 파일을 삭제해.

**DB 비밀번호와 세션 키는 `.env`에 있는 값을 재사용하는 구현이 아니야.**
또 서버별 토큰 설정 `AGENT_TOKENS`는 앱에서 지원하지만 이 스크립트가 자동 복사하는 키 목록에는 없어.

두 Secret이 모두 있고 `-Force`가 없으면 종료하지만, **둘 중 하나만 없는 경우에는 있는 쪽까지 재생성할 수 있어.**
현재 DB가 있는 환경에서 최초 설치용 스크립트를 복구 명령처럼 반복 실행하면 안 되는 이유야.

DB Secret의 비밀번호를 바꾸는 것과 이미 초기화된 PostgreSQL 내부 사용자 비밀번호를 바꾸는 것은 별도 작업이야.
둘이 어긋나면 앱의 DB 인증이 실패할 수 있어. 그렇다고 해결을 위해 PVC부터 지우면 데이터가 사라져.
운영 데이터가 있다면 현재 인증 상태를 확인하고 DB 사용자 비밀번호·앱 접속 설정을 일치시키는 절차가 필요해.
세션 키 재생성은 기존 로그인 세션의 무효화, Agent 토큰 변경은 외부 Agent의 인증 실패로도 이어질 수 있어.

### 3-13. PostgreSQL·StatefulSet·PVC를 조금 더 자세히 보면

PostgreSQL 이미지는 OpenShift 임의 UID 환경을 고려한 `quay.io/sclorg/postgresql-16-c9s`를 사용해.
앱 이미지와 DB 이미지는 별개이고, 앱을 다시 빌드한다고 DB 이미지를 다시 빌드하는 것은 아니야.

StatefulSet `labgpu-db`는 DB Pod에 안정된 이름을 부여하고, `volumeClaimTemplates`의 `data`를 바탕으로 PVC를 연결해.
데이터 경로 `/var/lib/pgsql/data`를 그 볼륨에 마운트해 DB 컨테이너의 임시 파일 시스템과 분리했어.

2026-12-05 조회에서 확인한 실제 PVC는 다음과 같아.

| 항목 | 값 | 의미 |
|---|---|---|
| PVC 이름 | `data-labgpu-db-0` | DB의 첫 번째 Pod에 연결된 claim |
| 상태 | `Bound` | 사용할 저장 공간과 연결된 상태 |
| 용량 | `1Gi` | 요청·할당된 저장 공간 |
| 접근 모드 | `ReadWriteOnce` | 한 노드에서 읽기·쓰기 마운트하는 모드. “Pod 하나만 가능”과 완전히 같은 뜻은 아님 |
| StorageClass | `gp3-csi` | 실제 선택된 저장 공간 제공 방식 |

원본 YAML에는 `storageClassName`을 지정하지 않았어. 여기서 `gp3-csi`는 YAML에 직접 쓴 값이 아니라
실제 PVC 조회로 확인한 값이야. 저장소의 백업·암호화·삭제 정책 전체를 검증한 것은 아니야.

DB 상태 확인은 `pg_isready`를 사용해 PostgreSQL의 연결 수신 상태를 확인해.
이는 앱 테이블과 데이터가 올바른지 모두 검사하는 명령은 아니야.
앱이 요구하는 Alembic 버전까지는 앱 `/readyz`가 별도로 확인해.

### 3-14. 라벨·포트·Route를 따라 요청 한 건을 설명하기

사용자가 HTTPS 주소를 열면 다음 연결이 이루어져.

1. OpenShift 라우터가 Route의 호스트 이름에 맞는 요청을 받아 TLS를 처리해.
2. Route의 `to.name: labgpu-app`이 앱 Service를 지정해.
3. Route의 `targetPort: http`는 Service에 이름 붙인 `http` 포트를 선택해.
4. Service의 8080 포트가 Pod의 `targetPort: 8080`으로 연결돼.
5. Service selector `app=labgpu`, `component=web`에 맞는 준비된 앱 Pod가 요청을 받아.
6. FastAPI가 필요하면 `labgpu-db:5432`로 DB에 접근하고 응답해.

**리소스 이름이 같다고 자동으로 연결되는 것이 아니라, Route 대상·포트·selector·Pod 라벨이 맞아야 연결돼.**
DB에도 `app=labgpu`가 붙지만 `component=db`라서 웹 Service의 대상에는 포함되지 않아.

앱과 DB Service는 실제 조회 기준 모두 `ClusterIP`야.
앱은 별도 Route로 외부 공개하고, DB에는 이 배포 정의에서 Route를 만들지 않아.
즉 DB 5432를 인터넷에 직접 공개하는 설정은 아니지만, 별도의 NetworkPolicy로 내부 접근까지 세밀하게 제한한 구성도 아니야.

### 3-15. 배포 후 GPU Agent와 메일을 연결하는 과정

**웹 페이지가 열린다고 실제 GPU 데이터 연동까지 끝난 것은 아니야.**
기존 배포에는 DB에 GPU 서버를 등록하고 외부 Agent에 서비스 주소·서버 ID·토큰을 전달하는 단계가 있어.

`python -m app.cli add-server`는 서버 정보를 DB에 등록·갱신하는 관리 명령이야.
기존 안내에서 `oc exec ... -- python -m app.cli add-server ...`를 사용한 이유는,
배포 앱 컨테이너에 이미 DB 환경과 필요한 코드가 있어서 그 환경에서 명령을 실행하기 위해서야.
GPU 서버 자체를 만들거나 클러스터에 GPU 노드를 추가하는 명령은 아니야.

외부 Agent는 다음 정보를 사용해.

| 설정 | 역할 |
|---|---|
| `LABGPU_API_URL` | 스냅샷을 보낼 서비스 Route 주소 |
| `SERVER_ID` | DB에 등록한 GPU 서버 ID |
| `AGENT_TOKEN` | 앱이 검사하는 Bearer 인증 값 |
| `AGENT_INTERVAL` | 기본 60초인 전송 주기 |
| alias map | 실제 GPU 서버 사용자 계정을 표시용 가명과 연결 |

Agent가 외부로 HTTPS POST를 보내므로, 클러스터가 연구실 서버에 SSH로 들어가 데이터를 가져오는 구조는 아니야.
로컬 개발에서는 터널을 사용할 수 있지만, 배포 후 공개 Route로 접근할 수 있으면 그 터널이 필요 없어.
Agent 프로그램은 앱 이미지에 포함하지 않고 GPU 서버에서 별도로 실행해.
웹앱 배포가 성공해도 Agent 프로세스가 중지됐거나 토큰이 다르면 새 데이터는 들어오지 않아.

메일은 앱 내부 백그라운드 작업이 외부 SMTP 서버로 발송하는 구조야.
코드상 `SMTP_HOST`와 `MAIL_FROM`이 있으면 메일 작업을 활성화하고, 실제 전송에는 SMTP 인증·네트워크 설정이 맞아야 해.
`APP_BASE_URL`은 메일 속 링크에 사용돼. 메일 설정값의 존재와 실제 발송 성공은 별도로 확인해야 해.

### 3-16. Pod 교체·앱 재시작 때 무엇이 다시 실행되나?

Deployment가 관리하는 계층은 **Deployment → ReplicaSet → Pod → 컨테이너**야.
템플릿의 이미지 등이 바뀌면 새 ReplicaSet과 새 Pod로 교체가 진행될 수 있어.
Argo CD 화면에서 이전 ReplicaSet 여러 개가 보이는 것은 이전 배포 이력이 남아 있기 때문일 수 있고,
그 개수만큼 앱이 현재 모두 실행 중이라는 뜻은 아니야. 실제 Pod 수와 Ready 상태를 봐야 해.

새 앱 Pod에서는 migrate가 먼저 실행되고, 성공하면 앱 컨테이너가 시작돼.
앱은 설정을 읽고 FastAPI를 생성한 뒤, 상태 재평가 작업과 조건에 따라 메일 작업을 시작해.
`alembic upgrade head`는 이미 적용한 마이그레이션을 매번 처음부터 반복한다는 뜻이 아니라,
기록된 버전에서 아직 적용되지 않은 변경을 적용하는 명령이야.

반면 같은 Pod 안에서 앱 컨테이너만 재시작하는 상황은 새 Pod 생성과 달라.
이미 성공한 initContainer가 앱 컨테이너 재시작마다 무조건 다시 실행된다고 설명하면 안 돼.

정상 배포에서는 새 앱의 readiness와 기존 앱 종료 과정을 관찰해야 해.
replicas가 1이어도 갱신 중 일시적으로 Pod가 추가될 수 있으므로, 숫자 1이 항상 정확히 하나의 Pod만 존재한다는 보장은 아니야.

### 3-17. 기존 배포를 1분 안에 설명하는 답변

> “기존 서비스는 FastAPI 앱과 PostgreSQL을 OpenShift에 각각 배포한 구조입니다.
> Dockerfile로 Python 실행 환경과 앱 코드를 이미지로 만들고, BuildConfig가 GitHub 소스를 이용해 클러스터에서 빌드합니다.
> 원래는 사람이 빌드를 시작하면 ImageStream 변경 트리거가 Deployment를 갱신했습니다.
> 앱 Pod는 시작 전에 Alembic으로 DB 구조를 맞추고, 준비 상태 확인을 통과한 뒤 요청을 받습니다.
> 외부 요청은 HTTPS Route와 Service를 통해 앱으로 들어오며, DB는 내부 Service와 PVC를 사용합니다.
> 일반 설정은 ConfigMap, 비밀 설정은 Secret으로 전달합니다.
> GPU Agent는 연구실 서버에서 이 Route로 데이터를 전송합니다.
> 저는 이 기반을 유지하면서 테스트·빌드 시작을 자동화하고, 배포 기준을 Git의 이미지 digest와 Argo CD로 전환했습니다.”

---

## 4. 네가 만든 CI/CD는 정확히 어떤 일을 하나?

### 4-1. CI와 CD를 쉽게 구분하기

**CI는 변경한 코드가 테스트를 통과하고 빌드되는지 자동으로 확인하는 과정**이야.
**CD는 검증한 결과를 실제 실행 환경에 전달·배포하는 과정**이야.

이 프로젝트는 GitHub Actions와 Tekton이 검증·빌드를 하고, Git에 배포 버전을 기록한 뒤 Argo CD가 배포해.
CI/CD 전체를 한 도구가 전부 처리하지 않아도 돼.

### 4-2. push부터 이미지가 만들어질 때까지

1. `feat/tekton-ci`에 앱 또는 CI 관련 변경을 push해.
2. GitHub Actions가 CI 스크립트 테스트 9개를 실행해.
3. `dispatch.py`가 OpenShift API에 `labgpu-ci` PipelineRun을 생성해.
4. Tekton이 push된 **전체 커밋 SHA**에 해당하는 소스를 내려받아.
5. Python 3.12에서 의존성을 설치하고, 임시 PostgreSQL을 이용해 앱 테스트를 실행해.
6. 성공하면 `labgpu-app-ci` BuildConfig를 **동일 커밋 SHA**로 실행해 이미지를 만들어.
7. 이미지는 OpenShift 내부 레지스트리에 저장되고, 빌드 이름·이미지 digest가 결과로 반환돼.
8. Actions가 Tekton 결과를 확인하고 다음 `publish-image` job으로 넘겨.

**테스트한 코드와 빌드한 코드가 같아야 한다**는 것이 핵심이야.
단순히 “브랜치 최신 버전”을 다시 가져오면 테스트 도중 새 커밋이 들어왔을 때 다른 코드를 빌드할 수 있어.
그래서 커밋 SHA를 끝까지 전달해.

현재 테스트는 소스 코드 환경에서 수행하고 그 소스로 이미지를 빌드하는 방식이야.
완성된 이미지를 별도의 검증 환경에 띄워 전체 브라우저 E2E 테스트까지 수행하는 파이프라인은 아니야.

### 4-3. 테스트 DB를 따로 만든 이유

앱 테스트는 테이블을 만들고 데이터를 초기화할 수 있어. 운영 DB를 연결하면 실제 데이터가 손상될 수 있지.
그래서 테스트 TaskRun Pod 안에 PostgreSQL 16을 **sidecar**, 즉 함께 실행되는 보조 컨테이너로 붙였어.
테스트는 `127.0.0.1`의 이 DB에만 연결해.

저장은 `emptyDir` 임시 볼륨을 사용해서 운영 PVC를 공유하지 않아.
Pod가 삭제되면 해당 임시 데이터도 사라져. 운영 DB Secret도 테스트에 연결하지 않아.

### 4-4. 왜 Actions와 Tekton을 같이 쓰나?

| 도구 | 맡긴 일 | 이렇게 나눈 이유 |
|---|---|---|
| GitHub Actions | push 감지, CI 스크립트 테스트, Tekton 실행·결과 확인, Git 버전 갱신 | GitHub 코드 변경과 자연스럽게 연결 |
| Tekton | 클러스터 안에서 앱 테스트·빌드 작업 실행 | OpenShift의 파이프라인 기능 활용 |
| OpenShift BuildConfig | Dockerfile 이미지 빌드와 내부 이미지 저장 | 기존 OpenShift 빌드 기반 활용 |
| Argo CD | Git 상태와 실행 환경을 맞추는 배포 | 배포 기준을 Git으로 통일 |

저장소 관리자용 webhook 설정을 추가하지 않고, 이용 가능한 Actions와 OpenShift API를 연결한 구성이야.
Tekton Triggers나 별도 webhook 수신 서버를 설치한 것은 아니야.

### 4-5. 어떤 push가 실행되고, 어떤 것은 실행되지 않나?

- 실행: `feat/tekton-ci`의 `labgpu-app/**` 코드 또는 해당 workflow 변경.
- 제외: Markdown 문서만 변경, `labgpu-app/gitops/**`만 변경.
- 현재 제외: main 및 다른 브랜치 push, PR 이벤트.

문서만 고쳤다고 새 이미지를 만들 필요는 없어.
또 CI가 이미지 digest를 갱신한 커밋 때문에 다시 CI가 돌아가는 반복을 막기 위해 GitOps 경로를 제외했어.
현재 workflow에는 수동 실행용 `workflow_dispatch`도 정의돼 있지 않아.

`ci/run.ps1`로 Tekton을 수동 실행할 수는 있지만, 이 명령은 테스트·빌드까지만 해.
Git 이미지 갱신은 Actions의 `publish-image` job이 맡으므로 수동 PipelineRun 하나가 곧 전체 자동 배포는 아니야.

### 4-6. 실패와 동시 변경은 어떻게 처리하나?

테스트가 실패하면 빌드를 하지 않고, 빌드가 실패하면 Git 배포 버전을 갱신하지 않아.
따라서 CI 단계의 실패 때문에 현재 앱 버전이 즉시 교체되는 구조는 아니야.

빌드 중 브랜치에 다른 커밋이 추가되면 `promote.py`가 오래된 빌드의 이미지 반영을 건너뛰어.
확인 직후에 다른 push가 들어오는 경우도 강제 갱신 없이 처리해서 새 Git 이력을 덮어쓰지 않게 했어.
그래서 **Actions가 성공이어도 summary가 `Skipped`이면 새 버전이 배포된 것이 아니야.**
문서 커밋이 빌드 중 들어와도 브랜치가 앞서간 것으로 판단할 수 있어. 해당 상황에서는 최신 대상 커밋의 CI 여부를 다시 확인해야 해.

---

## 5. GitOps와 Argo CD는 왜 추가했나?

### 5-1. Git이 배포 기준이라는 뜻

**GitOps는 “실행 환경이 어떤 상태여야 하는지 Git에 적고, 그 상태를 실제 환경에 반영하는 방식”이야.**
여기서는 앱 설정과 이미지 버전을 `labgpu-app/gitops`에 저장해 두고 Argo CD가 읽어.

사람이 콘솔에서 이미지만 직접 바꾸면 “누가, 왜, 어떤 버전으로 바꿨는지” 추적하기 어려울 수 있어.
Git 커밋으로 남기면 변경 이력과 배포 기준을 함께 확인할 수 있어.

### 5-2. tag 대신 digest로 고정한 이유

`latest` 같은 tag는 같은 이름이 다른 이미지를 가리키도록 바뀔 수 있어.
`sha256:...` digest는 특정 이미지 내용을 식별하는 값이라 배포 대상을 명확히 고정할 수 있어.

CI 출력에는 `labgpu-app-ci:latest` 태그도 사용하지만, **실제 배포 매니페스트는 digest를 사용해.**
소스 커밋 SHA는 “어떤 코드인가”, 이미지 digest는 “어떤 빌드 결과인가”를 가리켜.

단, 기반 이미지에는 `latest`가 남아 있고 모든 의존성을 해시로 잠근 것도 아니야.
따라서 같은 소스를 나중에 다시 빌드하면 완전히 같은 이미지가 나온다고 보장하는 구성은 아니고,
**이미 빌드된 결과를 digest로 정확히 선택해 배포하는 구성**이야.

### 5-3. CI 성공 후 일어나는 일

`promote.py`가 `gitops/kustomization.yaml`의 digest를 바꿔 GitHub API로 커밋을 만들어.
커밋 메시지는 `ci: 검증된 이미지 배포 버전 갱신 (...)` 형태야.
Argo CD가 변경을 감지하면 Deployment를 갱신하고 새 Pod가 시작돼.

기존 OpenShift ImageStream 자동 롤아웃 트리거는 GitOps용 Deployment에서 제거했어.
ImageStream과 Argo CD가 각각 다른 기준으로 앱 이미지를 바꾸지 않도록, **웹앱 배포 기준을 Git의 digest로 통일한 것**이야.

### 5-4. 현재 Argo CD 설정과 관리 범위

| 항목 | 설정 |
|---|---|
| Application | `labgpu-app` |
| AppProject | `team2` |
| Git 브랜치 | `feat/tekton-ci` |
| Git 경로 | `labgpu-app/gitops` |
| 배포 namespace | `team2` |
| 동기화 | 자동 동기화 활성화 |
| Prune / Self Heal | 둘 다 비활성 |

관리하는 것은 웹앱 ConfigMap·Deployment·Service·Route와 ServiceMonitor·PrometheusRule이야.
**DB·PVC·Secret·CI Pipeline·BuildConfig는 이 Argo Application의 관리 범위 밖**이야.
전체 클러스터의 모든 자원을 GitOps로 관리하는 구성은 아니야.

`application.example.yaml`은 등록 설정을 기록한 참고 파일이고 Kustomize 리소스 목록에는 포함되지 않아.
실제 Application은 공용 Argo CD에서 등록했어.

### 5-5. Synced, Healthy, Auto Sync를 구분하자

- **Synced:** Argo CD가 관리하는 Git의 원하는 상태와 클러스터 상태가 일치한다는 뜻.
- **Healthy:** 관리 리소스가 Argo CD의 상태 판정 기준에서 정상이라는 뜻.
- **Auto Sync:** Git 변경을 감지했을 때 적용 작업을 자동으로 수행한다는 설정.

세 가지는 같은 말이 아니야. Synced라도 앱에 업무 기능 버그가 있을 수 있고,
Healthy라고 모든 예약·메일 기능이 테스트됐다는 의미도 아니야.

**Prune을 껐으므로** Git에서 리소스를 지웠다고 자동으로 클러스터 리소스까지 삭제하지 않아.
**Self Heal을 껐으므로** Git이 그대로인 상태에서 누군가 콘솔로 바꾼 내용을 항상 자동 복구한다고 설명하면 안 돼.
기존 서비스를 인수하는 단계에서 자동 삭제와 원치 않는 수정 복원을 피하도록 선택한 설정이야.

---

## 6. 모니터링은 무엇을 추가했고, 왜 필요한가?

### 6-1. 숫자로 상태를 보는 기능

**모니터링은 “요청이 얼마나 들어오고, 얼마나 느리고, 오류가 얼마나 나는지”를 수치로 보는 거야.**
Pod가 실행 중이어도 응답이 느리거나 500 오류가 많을 수 있어서 앱 자체 지표가 필요해.

`app/observability.py`에 요청을 관찰하는 미들웨어와 `/metrics`를 추가했어.
Prometheus는 `/metrics`에 주기적으로 접근해 숫자를 가져가고, 콘솔은 그 결과를 그래프로 보여줘.

| 지표 | 쉽게 이해하면 | 활용 |
|---|---|---|
| `up` | 해당 대상의 메트릭 수집 성공 여부 | 수집 성공 시 1, 실패 시 0 |
| `labgpu_http_requests_total` | 완료된 HTTP 요청 누적 개수 | 요청량·상태 코드별 요청 변화 |
| `labgpu_http_request_duration_seconds` | 요청 처리 시간의 분포 | 느린 요청 경향과 p95 계산 |
| 프로세스 지표 | 앱 프로세스 CPU·메모리 관련 값 | 앱 자원 사용 확인 |

`up`은 앱이 직접 증가시키는 요청 카운터와 달리 Prometheus가 수집 결과로 만드는 지표야.
대상이 수집 목록에서 사라지면 0 대신 시계열 자체가 없을 수도 있어.

### 6-2. ServiceMonitor와 PrometheusRule

**ServiceMonitor는 “어디서 지표를 가져올지 적은 안내문”**이야.
`app=labgpu`, `component=web` 라벨을 가진 Service의 `http` 포트에서 `/metrics`를 30초마다 수집해.
한 번의 수집 제한 시간은 10초야.

**PrometheusRule은 “어떤 숫자 상태를 문제로 판단할지 적은 규칙”**이야.

- 수집 대상의 `up == 0`이 5분 지속되면 경고.
- 최근 5분 요청이 20건 이상이고 5xx 비율이 5%를 넘는 상태가 5분 지속되면 경고.

규칙을 정의했지만 장애를 일부러 발생시켜 경보 발생을 확인한 것은 아니야.
메일·Slack 등 외부 알림 수신처도 연결하지 않았어.
현재 `up == 0` 규칙만으로 수집 대상 자체가 사라지는 모든 상황까지 감지하지는 못해.

### 6-3. 그래프를 읽는 법

```promql
up{namespace="team2",job="labgpu-app"}
```

값이 1이면 앱 `/metrics` 수집이 성공한 거야. DB와 모든 기능이 정상이라는 보장은 아니야.

```promql
labgpu_http_requests_total{namespace="team2"}
```

이건 **누적값**이라 요청이 들어올수록 증가해. “지금 접속한 사용자 수”가 아니야.
Agent 전송과 브라우저 조회도 포함되고, 앱 Pod가 재시작하면 앱 내부 카운터는 초기화돼.
초당 요청량이 필요하면 `rate(...[5m])`를 사용해.

응답 시간은 Histogram으로 구간별 개수를 모아. p95는 관측된 요청 중 약 95%가 그 시간 이내에 끝났다는 뜻이야.
Histogram에서 계산한 값은 버킷에 기반한 추정치이고, 코드의 측정 구간도 앱 내부 처리 시간이야.
사용자 PC의 네트워크 왕복 시간 전체와 동일하지는 않아.

### 6-4. 왜 요청 ID나 실제 GPU ID를 지표 라벨에 넣지 않았나?

라벨은 지표를 나누어 보는 기준이야. 요청마다 다른 값을 라벨에 넣으면 저장할 시계열 수가 계속 늘어나.
이를 막으려고 경로는 `/gpus/실제ID` 대신 `/gpus/{id}` 같은 라우트 템플릿으로 묶고,
없는 경로는 `__unmatched__`, 비표준 메서드는 `OTHER`로 묶었어.
요청 하나를 찾는 ID는 지표 라벨 대신 로그에 넣어.

`/healthz`, `/readyz`, `/metrics` 경로는 앱 요청량·응답 시간 통계에서 제외해 상태 점검 트래픽이 통계를 채우지 않게 했어.
이 경로의 정상 요청 로그는 생략하지만 실패한 요청 로그는 남겨.
현재 수집 방식은 Pod당 Python worker 1개를 전제로 해. worker를 늘리면 여러 프로세스의 값을 합치는 별도 설계가 필요해.

현재 `/metrics`에는 별도 인증을 붙이지 않았고 앱과 같은 Route로도 접근할 수 있어.
요청 본문이나 토큰을 지표로 내보내지는 않지만 운영 수치는 노출돼.
외부 공개 범위를 줄여야 하는 환경에서는 내부 수집 전용 접근으로 제한하는 것이 추가 개선 사항이야.

### 6-5. 이번에 직접 설치한 범위

공용 Prometheus와 콘솔을 활용하고 앱 계측 코드·수집 설정·경보 규칙을 추가했어.
별도 Prometheus 서버나 Grafana 대시보드를 설치한 것은 아니야.
team21의 직접 ServiceMonitor 관리 권한은 제한돼 있지만,
기존 Argo CD의 team2 관리 역할에는 해당 리소스 관리 권한이 있어 GitOps로 적용했어.

---

## 7. 중앙 로그는 무엇을 추가했고, 왜 필요한가?

### 7-1. 지표와 로그의 차이

**지표는 “오류가 늘었다”를 알려주고, 로그는 “어떤 요청에서 어떤 일이 있었는가”를 보여줘.**
예를 들어 5xx 비율이 올라가면 Loki에서 그 시간대 요청 로그를 찾아 경로·오류 종류를 확인할 수 있어.

앱은 JSON 한 줄을 stdout으로 출력하고, 기존 클러스터 로그 수집기가 이를 Loki로 보내.
앱이 Loki API로 로그를 직접 전송하도록 개발한 구조는 아니야.

### 7-2. JSON으로 남긴 정보

| 필드 | 의미 |
|---|---|
| `timestamp` | 요청 로그를 남긴 시각 |
| `event` | 어떤 종류의 사건인지. 요청 로그는 `http_request` |
| `request_id` | 해당 요청을 찾는 고유 ID |
| `method`, `route` | GET/POST 등 메서드와 경로 템플릿 |
| `status_code` | 200·404·500 등 응답 상태 |
| `duration_ms` | 앱에서 측정한 요청 처리 시간(ms) |
| `error_type` | 예외가 있으면 오류 클래스 이름 |

JSON은 일정한 필드 구조로 남겨서 사람이 읽거나 도구로 처리하기 좋아.
요청마다 ID를 생성하고 응답의 `X-Request-ID`에도 넣어서 응답과 로그를 연결할 수 있게 했어.
이것은 **한 요청의 로그 연계**이며 여러 서비스의 호출을 이어 보는 분산 트레이싱 구현은 아니야.

Agent 수집에는 `agent_snapshot`, 메일·백그라운드 처리 실패에는 `mail_delivery_failed`,
`mail_worker_failed`, `reevaluate_failed` 같은 이벤트도 기록해.

### 7-3. 민감한 정보를 줄인 이유

이번 요청 로그에는 요청 본문, query string, Authorization, Cookie를 넣지 않았어.
경로도 라우트 템플릿으로 기록하고, 예외는 원문 대신 오류 종류를 남기도록 정리했어.
Uvicorn 기본 access log는 꺼서 원시 URL 등이 중복으로 기록되지 않게 했어.

이것은 이번 앱 로그에 대한 설계 설명이야. 클러스터의 모든 로그 경로에 민감한 정보가 절대 없다는 보장은 아니야.

### 7-4. 콘솔의 로그가 길게 보이는 이유

중앙 수집기는 앱 로그에 namespace, Pod, 컨테이너 이미지 등 Kubernetes 정보를 붙여.
그래서 긴 바깥 JSON 안에 앱 JSON이 `message` 문자열로 들어가 있어.
발표에서는 전체를 읽으려 하지 말고 `message`의 요청 필드를 보여주면 돼.

```logql
{kubernetes_namespace_name="team2"} |= "http_request"
```

특정 요청을 찾으려면 요청 ID로 검색해.

```logql
{kubernetes_namespace_name="team2"} |= "찾을_request_id"
```

Loki 조회로 확인한 실제 예시는 `POST /api/v1/agent/snapshots`, 상태 코드 `200`, 처리 시간 `18.761ms`야.
시각은 2026-12-05 21:18:14 KST였고, 요청 ID 필드도 함께 보였어.

---

## 8. 계정·권한과 배포 설정은 어떻게 나눴나?

### 8-1. 사람이 쓰는 계정과 CI 계정

**ServiceAccount는 사람이 로그인하는 계정 대신 자동 작업이 사용할 클러스터 계정**이야.
Role은 허용 작업 목록이고 RoleBinding은 그 권한을 계정에 연결하는 설정이야.

| 계정/토큰 | 사용 위치 | 현재 역할 |
|---|---|---|
| OpenShift `team21` | 사람의 CLI·콘솔 | 팀 프로젝트 조회 및 허용된 관리 |
| `labgpu-ci-dispatcher` | Actions → OpenShift API | team2 PipelineRun 생성·조회 |
| `labgpu-ci-runner` | Tekton 작업 | 지정된 CI BuildConfig 실행, 빌드 결과·로그 조회 |
| GitHub `GITHUB_TOKEN` | Actions job | 소스 조회, publish job의 Git 이미지 버전 갱신 |
| 기존 Argo CD 컨트롤러 계정 | 공용 Argo CD | 허용된 team2 리소스에 Git 설정 적용 |

Actions에 개인 OpenShift 로그인 토큰을 넣지 않고 CI 전용 계정을 사용했어.
CI 실행 계정에 Deployment 직접 수정 권한을 추가하지 않았고, 배포는 기존 Argo CD가 수행해.

다만 PipelineRun 생성 자체가 작업 실행을 허용하는 권한이므로 무해한 조회 권한은 아니야.
“권한을 줄였다”라고 설명해야지, “토큰이 유출돼도 아무 일도 못 한다”라고 말하면 안 돼.
스크립트의 저장소·브랜치 검증도 도움이 되지만 클러스터 권한 제한을 대신하지는 않아.

### 8-2. Secret의 종류

GitHub Actions Secrets에는 `LABGPU_OPENSHIFT_SERVER`, `LABGPU_OPENSHIFT_TOKEN`을 저장해.
클러스터의 앱·DB Secret과는 별개의 저장소야.
GitHub workflow 기본 권한은 `contents: read`이고, 이미지 갱신 job에만 `contents: write`를 줬어.

토큰은 최대 30일로 발급했으며 기록된 만료 시각은 **2027-01-04 16:14:13 KST**야.
만료되면 CI의 클러스터 접속은 실패할 수 있지만 이미 실행 중인 앱이 자동으로 꺼지는 것은 아니야.
갱신 방법은 [CI README](ci/README.md)의 `setup-github.ps1`에 있어.

Secret은 비밀값을 일반 설정과 분리하는 수단이야. 이름이 Secret이라고 접근 통제가 불필요하거나
클러스터 저장소 암호화까지 직접 검증했다는 뜻은 아니야.

---

## 9. 실제로 어디까지 확인했나?

### 9-1. 검증 기록

아래 값은 2026-12-05 검증 당시 기록이야. 이후 새 배포가 생기면 최신 상태와 구분해서 설명하면 돼.

| 확인 항목 | 결과 및 근거 |
|---|---|
| 앱 테스트 | 기존 50개 + 관측 기능 6개 = 56개 통과 |
| CI 스크립트 테스트 | 전달 스크립트 4개 + 이미지 반영 5개 = 9개 통과 |
| GitHub Actions | [47498017697](https://github.com/oxomi/IoT-Termproject/actions/runs/47498017697)의 `test-and-build`, `publish-image` 성공 |
| 테스트한 소스 | [b48ffcc](https://github.com/oxomi/IoT-Termproject/commit/b48ffccb4234da8827dbe61e3663f9abda8f8b18) |
| Tekton PipelineRun | `labgpu-gh-47498017697-1`, `Succeeded` |
| 이미지 빌드 | `labgpu-app-ci-5` |
| Git 자동 반영 | [336353c](https://github.com/oxomi/IoT-Termproject/commit/336353c) |
| 앱·DB 실행 상태 | 각각 Ready 1/1, 앱 상태 경로 정상 응답 |
| Prometheus | 앱 `up = 1`, `labgpu_http_requests_total` 증가 그래프 확인 |
| Loki | 새 JSON 요청 로그의 event·request_id·상태 코드·처리 시간 조회 확인 |

위 빌드의 이미지 digest:

```text
sha256:a28fdd99edbd4d564a4b4baa318f92f66f08ff7350973d7f66ce9627cf033675
```

Argo CD 자동 배포는 앞선 [Actions 47495342594](https://github.com/oxomi/IoT-Termproject/actions/runs/47495342594)에서도
별도로 검증했어. 수동 SYNC나 `oc apply` 없이 Git 이미지 갱신 후 Deployment generation이 9→10으로 바뀌고,
앱·마이그레이션 컨테이너의 동일 digest 적용과 상태 응답을 확인했어.
관측 기능 배포에서는 그 다음 이미지가 적용됐고 지표·로그를 확인한 거야.

### 9-2. 확인 결과를 과장하지 않으려면

| 확인한 것 | 이것만으로 확인했다고 할 수 없는 것 |
|---|---|
| CI 테스트 통과 | 모든 사용자 시나리오·브라우저 E2E 검증 |
| Argo CD Synced / Healthy | 모든 업무 기능의 무결점 동작 |
| `up = 1` | DB·메일·예약 기능 전체 정상 |
| 새 요청 로그의 Loki 조회 | 모든 로그의 영구 보관·유실 없음 |
| 응답 ID와 Pod 로그의 일치 | 같은 ID를 Loki에서 검색하는 전체 연계 시연까지 검증 |
| PVC 사용 | 백업·복구와 고가용성 구현 |
| 경보 규칙 작성 | 실제 경보 발화·메일/Slack 통보 검증 |

이번 Metrics 조회 도중 `Bad Request / Access restricted` 오류가 있었지만 이후 정상 조회됐어.
화면만으로 원인을 확정하지 못했으므로 “우리가 특정 버그나 권한 문제를 해결했다”고 단정하지 않아.
최종적으로 수집 결과가 보였다는 사실을 근거로 설명하면 돼.

---

## 10. 파일 위치와 운영할 때 알아둘 것

### 10-1. 질문이 들어오면 어느 파일을 보면 되나?

| 파일 | 무엇이 들어 있나? | 이번 작업 범위 |
|---|---|---|
| [Dockerfile](Dockerfile) | 앱 이미지 만드는 방법 | 기존 파일, 기본 access log 비활성 변경 |
| [k8s/postgres.yaml](k8s/postgres.yaml) | DB·Service·PVC 설정 | 기존 기반 |
| [GitHub workflow](../.github/workflows/tekton-ci.yaml) | push 조건, CI 실행, 이미지 반영 job | 추가 |
| [ci/pipeline.yaml](ci/pipeline.yaml) | 테스트·빌드 순서와 임시 DB | 추가 |
| [ci/build.yaml](ci/build.yaml) | CI 전용 BuildConfig·ImageStream | 추가 |
| [ci/rbac.yaml](ci/rbac.yaml) | CI 전용 계정·권한 | 추가 |
| [ci/dispatch.py](ci/dispatch.py) | Actions에서 Tekton 실행·결과 대기 | 추가 |
| [ci/promote.py](ci/promote.py) | 성공한 digest를 Git에 커밋 | 추가 |
| [ci/setup-github.ps1](ci/setup-github.ps1) | CI 접속 정보를 GitHub Secret에 설정 | 추가 |
| [gitops/app.yaml](gitops/app.yaml) | GitOps용 웹앱 리소스 | 기존 앱 정의를 바탕으로 추가 |
| [gitops/kustomization.yaml](gitops/kustomization.yaml) | 리소스 조합, digest와 운영 주소 적용 | 추가 |
| [gitops/application.example.yaml](gitops/application.example.yaml) | 실제 등록한 Argo 설정의 참고본 | 추가 |
| [gitops/monitoring.yaml](gitops/monitoring.yaml) | ServiceMonitor·PrometheusRule | 추가 |
| [app/observability.py](app/observability.py) | 앱 지표·JSON 로그·요청 ID | 추가 |
| [tests/test_observability.py](tests/test_observability.py) | 관측 기능과 로그 노출 방지 검증 | 추가 |
| [observability/queries.promql](observability/queries.promql) | 모니터링 조회 예시 | 추가 |

`app/main.py`에는 관측 기능 연결을 추가했고, Agent·메일·재평가 처리 코드에는 구조화된 이벤트 로그를 반영했어.

Kustomize는 여러 YAML을 묶고 이미지·주소 등을 덧씌워 최종 설정을 만드는 도구야.
예를 들어 `gitops/app.yaml`에 `labgpu-app:latest`가 보이더라도 최종 결과는
`kustomization.yaml`의 이미지 변환을 적용하므로 digest로 고정돼.
소스 YAML 한 파일만 보고 실제 배포 이미지가 latest라고 판단하면 안 돼.

### 10-2. 상태를 확인하는 기본 명령

저장소 루트의 PowerShell에서 실행해. 아래는 조회용 명령이야.

```powershell
oc whoami
oc project
oc get deploy/labgpu-app statefulset/labgpu-db -n team2
oc get pods -n team2
oc get route labgpu-app -n team2
oc get pipelineruns -n team2
oc logs -n team2 deploy/labgpu-app -c app --tail=100
oc get deploy labgpu-app -n team2 -o jsonpath='{.spec.template.spec.containers[0].image}'
```

앱의 준비 상태는 `/readyz`, Argo CD 동기화 상태는 브라우저에서 확인해.
시연을 위해 새 로그인 요청과 추적 ID가 필요하면:

```powershell
$demoBaseUrl = 'https://labgpu-app-team2.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com'
$demoResponse = Invoke-WebRequest -UseBasicParsing "$demoBaseUrl/login"
$demoResponse.StatusCode
$demoResponse.Headers['X-Request-ID']
```

### 10-3. 문제가 생기면 어디부터 볼까?

| 증상 | 우선 볼 곳 | 생각할 원인 |
|---|---|---|
| push했는데 CI가 안 뜸 | Actions와 workflow의 branches·paths | 문서/GitOps만 변경했거나 다른 브랜치 |
| Actions에서 클러스터 접속 실패 | Actions 로그, 토큰 만료·Secret 설정 | 인증 만료, API 연결 문제 |
| Tekton 테스트 실패 | 해당 test TaskRun 로그 | 코드 테스트 실패, 의존성 설치, 임시 DB 준비 문제 |
| 이미지 빌드 실패 | OpenShift Build 로그 | Dockerfile, 이미지·패키지 다운로드 문제 |
| CI 성공인데 Git 이미지 그대로 | publish job summary | `Skipped` 여부, 빌드 중 다른 커밋 유입 |
| Git 이미지 변경됐는데 앱 그대로 | Argo CD source·revision·Diff·sync 결과 | 다른 브랜치 참조, 동기화 실패, 권한 문제 |
| 앱 Pod 시작 실패 | Pod 상태·이벤트, migrate 컨테이너 로그 | 이미지 pull, 자원 부족, DB 마이그레이션 실패 |
| 앱은 실행 중인데 Ready 아님 | `/readyz`, 앱·DB 상태 | DB 연결 실패, 마이그레이션 버전 불일치 |
| 메트릭이 안 보임 | 앱 `/metrics`, 수집 설정, 콘솔 조회 범위 | 수집 문제와 조회 권한 문제를 나눠 확인 |
| Pod 로그는 있는데 Loki에 없음 | 시간·namespace·필터, 중앙 수집 경로 | 수집 지연 또는 수집기·저장·조회 문제 |

새 버전이 문제라면 Git의 이미지 digest를 이전에 검증된 이미지로 되돌리는 커밋을 만들어 Argo CD가 반영하게 할 수 있어.
다만 **DB 마이그레이션은 이미지 버전을 되돌린다고 자동으로 되돌아가지 않아.**
이전 앱과 현재 DB 구조가 호환되는지 먼저 확인해야 하고, 이전 이미지가 레지스트리에 남아 있어야 해.
자동 롤백·DB 복원 절차를 실제로 시험한 것은 아니야.

### 10-4. main으로 옮길 때 할 일

현재 자동화는 작업 브랜치 전용이야. main에 단순 병합한 것만으로 main의 자동 배포가 완성되지는 않아.

1. workflow의 대상 브랜치와 `dispatch.py`·`promote.py`의 브랜치 제한을 함께 변경해.
2. 그 제한을 검증하는 테스트와 CI BuildConfig의 기본 ref, 문서도 맞춰.
3. CI 정의 변경은 클러스터의 `labgpu-app/ci` 설정에도 적용해야 해. GitOps 앱이 CI 정의까지 관리하지는 않아.
4. main에 필요한 파일이 준비되고 CI 검증·이미지 반영이 정상인지 확인한 뒤 Argo CD target revision을 전환해.
5. main의 Git 이미지와 실제 배포 이미지, Synced / Healthy를 확인해.

기존 `k8s/app.yaml`을 다시 적용하면 GitOps용 설정과 충돌할 수 있어.
전환 이후 웹앱 배포 설정은 `gitops/`를 기준으로 관리하는 것이 중요해.

---

## 11. 발표 예상 질문과 답변

아래 **짧은 답변**은 바로 말할 수 있는 문장이야. 추가 질문이 들어오면 그 아래 설명까지 덧붙이면 돼.

### Q1. 본인이 직접 맡은 부분은 무엇인가요?

**짧은 답변:** “기존 앱과 기본 배포를 이어받아 CI/CD, Argo CD 자동 배포, 앱 지표와 중앙 로그를 구성하고 검증했습니다.”

보충: Dockerfile과 기본 OpenShift 배포는 기존 팀원 작업이야. 네 기여는 테스트·빌드·배포·운영 확인을 연결한 것이고,
관측 기능을 위해 앱 코드도 일부 추가·변경했어. 공용 인프라 설치까지 네 작업으로 설명하지 않으면 돼.

### Q2. 기존에도 서비스가 되는데 무엇이 좋아졌나요?

**짧은 답변:** “기존에는 사람이 빌드를 시작하면 이미지 트리거가 배포를 갱신했습니다. 저는 push부터 테스트·빌드를 자동화하고, Git으로 배포 이력을 관리하며 운영 상태를 확인할 수 있게 했습니다.”

보충: 테스트 실패 시 배포를 진행하지 않고, 어떤 커밋의 이미지가 배포됐는지 추적할 수 있어.
문제가 생기면 그래프와 로그를 볼 수 있다는 점도 차이야.

### Q3. 왜 GitHub Actions만 쓰지 않고 Tekton도 썼나요?

**짧은 답변:** “GitHub의 push 감지는 Actions가 맡고, OpenShift 안에서 실행할 테스트·빌드는 Tekton에 맡겼습니다.”

보충: 수업의 OpenShift 파이프라인 환경을 활용하면서 GitHub와 연결한 선택이야.
Actions만으로도 다른 구성을 만들 수 있지만, 이번에는 기존 클러스터 도구와 권한 범위에 맞춰 역할을 나눴어.

### Q4. Tekton의 Pipeline과 PipelineRun은 뭐가 다른가요?

**짧은 답변:** “Pipeline은 작업 순서의 정의이고, PipelineRun은 그 정의를 한 번 실행한 기록입니다.”

보충: `labgpu-ci`가 정의이고 `labgpu-gh-47498017697-1`이 특정 실행이야.
실행 안에 test·build Task가 있고 그 실행 단위를 TaskRun으로 확인할 수 있어.

### Q5. 테스트가 실패하면 운영 서비스도 멈추나요?

**짧은 답변:** “CI 실패 시 새 이미지 배포 반영을 하지 않으므로 기존 서비스 버전은 유지됩니다.”

보충: 테스트 DB는 운영 DB와 분리했어. 다만 클러스터 전체 자원 장애처럼 별개의 원인으로 운영 서비스가 영향을 받을 가능성까지 없다는 뜻은 아니야.

### Q6. 테스트가 운영 데이터를 건드리지 않나요?

**짧은 답변:** “테스트 Pod 안의 임시 PostgreSQL과 emptyDir만 사용하며 운영 DB Secret이나 PVC를 연결하지 않습니다.”

보충: 테스트가 DB 스키마를 초기화할 수 있기 때문에 반드시 분리했어. 단순히 DB 이름만 다르게 둔 것보다 실행·저장 영역까지 분리한 구성이야.

### Q7. 테스트한 코드가 실제 배포된 코드라는 것을 어떻게 보장하나요?

**짧은 답변:** “테스트와 빌드에 동일한 커밋 SHA를 전달하고, 그 빌드가 반환한 이미지 digest를 Git에 기록해 배포합니다.”

보충: Actions → PipelineRun → Build → 이미지 갱신 커밋 → Deployment 이미지 순서로 추적하면 돼.
현재는 소스 테스트 후 빌드하는 방식이므로 완성 이미지의 모든 런타임 동작까지 사전 검증한 것은 아니야.

### Q8. 왜 latest로 바로 배포하지 않았나요?

**짧은 답변:** “latest는 가리키는 내용이 바뀔 수 있어서, 실제 배포는 특정 결과를 식별하는 digest로 고정했습니다.”

보충: 태그는 편리한 이름, digest는 빌드 결과를 특정하는 식별자라고 생각하면 돼.
이전 버전을 찾거나 현재 배포 이미지를 비교하기도 쉬워.

### Q9. GitOps와 일반 자동 배포의 차이는 무엇인가요?

**짧은 답변:** “이 구성에서는 CI가 서버 설정을 직접 바꾸는 대신 Git에 배포할 상태를 기록하고, Argo CD가 그 상태를 적용합니다.”

보충: 배포 상태를 Git 이력으로 추적할 수 있고 Git과 실제 환경의 차이를 확인할 수 있어.
현재는 DB·Secret·CI 정의까지 모두 Argo CD가 관리하는 것은 아니야.

### Q10. Argo CD가 이미지를 빌드하나요?

**짧은 답변:** “아니요. 빌드는 Tekton이 OpenShift BuildConfig를 실행해서 하고, Argo CD는 Git의 배포 설정을 적용합니다.”

보충: Argo CD가 모든 새 태그를 감지해서 알아서 버전을 고르는 구성도 아니야.
이번에는 CI가 digest를 Git에 써 주는 연결을 직접 만들었어.

### Q11. 자동 배포를 어떻게 확인했나요?

**짧은 답변:** “CI 성공 후 이미지 digest 자동 커밋이 생기고, 수동 Sync 없이 Deployment와 실제 이미지가 바뀌는 것을 확인했습니다.”

보충: 초기 등록 때는 수동으로 Diff와 Sync를 확인했지만 이후에는 Auto Sync를 켜고 별도 실행으로 검증했어.
최초 수동 Sync 성공만 보고 자동화됐다고 판단한 것은 아니야.

### Q12. Synced와 Healthy는 왜 둘 다 확인하나요?

**짧은 답변:** “Git 설정과 일치하는지와 실행 리소스가 정상인지는 서로 다른 확인이기 때문입니다.”

보충: 버전은 맞아도 Pod가 실행되지 않을 수 있어. 반대로 기존 앱이 건강하게 실행 중이어도 Git의 새 버전을 반영하지 않았을 수 있어.

### Q13. 왜 Prune과 Self Heal은 껐나요?

**짧은 답변:** “기존 서비스를 인수하는 단계라 자동 삭제와 클러스터 수동 변경의 자동 복원을 제한하고, Git 변경에 대한 자동 배포부터 검증했습니다.”

보충: 편의성 대신 보수적인 관리 범위를 선택한 거야. 따라서 Git 삭제의 자동 반영이나 모든 drift 자동 복구를 구현했다고 말하면 안 돼.

### Q14. 두 사람이 동시에 push하면 이전 이미지가 뒤늦게 배포되지 않나요?

**짧은 답변:** “이미지 반영 직전에 브랜치가 테스트한 커밋 그대로인지 확인하고, 변경됐다면 오래된 결과의 반영을 건너뜁니다.”

보충: Git ref 갱신도 force 없이 수행해서 확인 직후의 동시 변경을 덮어쓰지 않아.
건너뛴 경우는 summary에 표시하므로 CI 성공 여부와 실제 배포 여부를 구분해서 확인해.

### Q15. 무중단 배포나 고가용성이 구현됐나요?

**짧은 답변:** “현재 앱과 DB가 각각 1개라 고가용성이나 모든 상황의 무중단을 보장하는 구성은 아닙니다.”

보충: Deployment의 롤링 갱신과 readiness가 있어도 자원 부족, DB 변경, 앱 호환성 문제가 생길 수 있어.
복제본 수 증가뿐 아니라 마이그레이션, 백그라운드 작업, 세션, 메트릭 집계도 검토해야 해.

### Q16. Pod를 여러 개로 늘리면 되는 것 아닌가요?

**짧은 답변:** “앱의 백그라운드 작업과 마이그레이션, 지표 집계 방식도 함께 검토해야 해서 숫자만 늘리는 것으로 끝나지 않습니다.”

보충: 지금은 앱 안에서 상태 재평가·메일 작업도 시작하고, Pod 시작마다 마이그레이션이 실행돼.
중복 실행·동시 실행의 안전성을 확인해야 해. Pod 수 증가와 한 Pod 안의 Python worker 수 증가는 또 다른 변경이야.

### Q17. Pod가 재시작되면 DB 데이터도 사라지나요?

**짧은 답변:** “DB 데이터는 별도 PVC에 보관하므로 일반적인 Pod 교체와 분리돼 있습니다.”

보충: PVC 삭제나 저장소 장애, 데이터 오삭제를 복구하는 문제는 별도야. 이번에는 백업·복원과 DB 복제를 구현하지 않았어.

### Q18. readiness와 liveness는 뭐가 다른가요?

**짧은 답변:** “liveness는 살아 있는지, readiness는 요청을 받아도 되는 상태인지를 확인합니다.”

보충: 여기서는 `/readyz`가 DB 연결과 마이그레이션 버전까지 확인해. DB 문제가 생겼다고 앱을 무조건 반복 재시작하기보다 요청 수신 준비와 구분하는 거야.

### Q19. Prometheus와 Loki를 둘 다 쓰는 이유가 있나요?

**짧은 답변:** “Prometheus는 요청량·오류율 같은 수치와 추세를, Loki는 개별 요청에서 일어난 일을 확인하는 데 사용합니다.”

보충: “오류가 늘었다”는 그래프를 본 뒤 “어떤 경로에서 어떤 상태 코드가 났는가”를 로그로 확인하는 식으로 연결해.

### Q20. up이 1이면 서비스가 정상이라는 뜻 아닌가요?

**짧은 답변:** “해당 메트릭 수집이 성공했다는 뜻입니다. DB나 모든 업무 기능의 정상 여부까지 보장하지는 않습니다.”

보충: readiness, 실제 서비스 요청, 오류 지표를 함께 봐야 해. 수집 대상이 없어지면 0이 아니라 결과 자체가 없을 수도 있어.

### Q21. 요청 수 그래프가 계속 올라가는데 이상한 것 아닌가요?

**짧은 답변:** “누적 카운터라 요청이 들어올수록 올라가는 것이 정상입니다.”

보충: 현재 동시 사용자 수가 아니고 Agent나 브라우저의 주기적 요청도 포함돼.
초당 요청량은 rate로 보고, Pod 재시작으로 카운터가 초기화될 수 있다는 점도 알아두면 돼.

### Q22. p95가 왜 필요한가요?

**짧은 답변:** “평균만 보면 일부 느린 요청이 가려질 수 있어서, 대부분의 요청이 어느 시간 안에 끝나는지도 보려는 것입니다.”

보충: p95가 0.5초면 관측된 요청 약 95%가 0.5초 이내라는 의미야.
여기서는 Histogram 버킷을 이용한 추정치이며 앱 처리 시간을 측정해.

### Q23. 요청 ID를 메트릭에도 넣으면 편하지 않나요?

**짧은 답변:** “요청마다 다른 ID를 라벨로 쓰면 시계열 수가 과도하게 늘어나므로, 개별 요청 추적은 로그에서 하도록 나눴습니다.”

보충: 지표에는 method·route·status_code처럼 제한된 종류의 값을 쓰고, 실제 사용자 입력이나 UUID가 무한히 라벨로 늘어나지 않게 했어.

### Q24. JSON 로그가 보이면 분산 트레이싱도 한 건가요?

**짧은 답변:** “아니요. 요청 ID로 앱 응답과 로그를 연결한 것이고, 여러 서비스의 span을 연결하는 분산 트레이싱은 구현하지 않았습니다.”

보충: 수업 선택 9번을 이번 요청 ID 기능만으로 충족했다고 설명하면 안 돼.

### Q25. Prometheus·Loki·Grafana를 직접 설치했나요?

**짧은 답변:** “기존 공용 Prometheus와 Loki를 활용했고, 앱 계측과 수집 설정, JSON 로그와 조회 검증을 담당했습니다. 별도 Grafana는 설치하지 않았습니다.”

보충: 기존 인프라를 활용해도 애플리케이션 지표를 노출하고 수집 대상을 연결하며 실제 결과를 검증한 작업은 분명한 구현 범위야.

### Q26. 권한과 토큰은 어떻게 관리했나요?

**짧은 답변:** “개인 토큰 대신 전용 ServiceAccount를 사용하고, Actions에는 만료가 있는 토큰을 Secret으로 저장했습니다.”

보충: 실행 요청 계정과 빌드 계정을 분리하고 허용 작업을 Role에 명시했어.
다만 PipelineRun 생성 권한도 실행 권한이므로 저장소 쓰기 권한과 토큰 관리는 중요해.

### Q27. CI 성공인데 앱에 문제가 생기면 자동으로 이전 버전으로 돌아가나요?

**짧은 답변:** “현재 자동 롤백은 없습니다. 상태를 확인하고 Git의 이미지 버전을 되돌리는 방식으로 복구할 수 있습니다.”

보충: Argo CD가 자동 동기화한다고 앱 오류를 판단해 자동 롤백하는 것은 아니야.
DB 마이그레이션을 이미 적용했다면 이전 앱과 DB의 호환성을 먼저 검토해야 해.

### Q28. 지금 구성에서 남은 한계나 개선점은 무엇인가요?

**짧은 답변:** “main 전환, 토큰 갱신 관리, 백업·복구 검증, 경보 통보 연결, 완성 이미지의 E2E 검증 등이 남아 있습니다.”

보충: 고가용성·분산 트레이싱·별도 Grafana·자동 롤백까지 구현한 것은 아니야.
현재 범위에서는 테스트→빌드→GitOps 배포와 앱 지표·중앙 로그 확인까지 검증했어.

### Q29. Dockerfile의 EXPOSE가 있으면 외부에서 접속할 수 있나요?

**짧은 답변:** “아니요. EXPOSE는 이미지가 사용하는 포트 정보이고, 실제 외부 접속은 Service와 Route로 구성했습니다.”

보충: 프로세스가 실제로 8080에 리슨해야 하고 Service 대상 포트와 selector도 맞아야 해.
외부 공개 주소는 Route가 맡아. Pod의 `containerPort` 선언만으로도 외부 주소가 생기지는 않아.

### Q30. 앱과 DB는 IP가 바뀌는데 어떻게 연결하나요?

**짧은 답변:** “앱은 DB Pod IP 대신 `labgpu-db` Service 이름으로 접속합니다.”

보충: 같은 namespace의 DNS가 Service 이름을 해석하고 Service가 준비된 DB Pod로 연결해.
연결 대상은 이름·라벨·selector로 관리하므로 Pod 교체 때 앱 설정을 매번 고칠 필요가 없어.

### Q31. ConfigMap과 Secret을 바꾸면 바로 앱에 반영되나요?

**짧은 답변:** “현재는 환경변수로 읽기 때문에 기존 앱 프로세스에 즉시 반영되지 않습니다. Pod 교체가 필요합니다.”

보충: GitOps에서 ConfigMap이 Synced가 됐다는 것과 앱이 새 환경값으로 실행 중이라는 것은 구분해야 해.
현재 별도 reloader나 설정 checksum을 이용한 자동 재시작은 구성하지 않았어.

### Q32. DB 비밀번호는 어디서 설정하고, 변경할 때는 어떻게 하나요?

**짧은 답변:** “최초 스크립트가 DB와 앱에 일치하는 접속 정보를 Secret으로 넣습니다. 운영 중에는 DB 내부 비밀번호와 앱 설정을 함께 맞춰야 합니다.”

보충: Secret만 바꾸면 이미 초기화된 DB 사용자 비밀번호까지 자동 변경되는 것은 아니야.
기존 스크립트의 강제 재생성은 신규 설치와 구분해야 하고, 비밀번호 문제를 해결하려고 운영 PVC를 삭제하면 안 돼.

### Q33. StatefulSet을 쓰면 DB 복제나 백업도 되나요?

**짧은 답변:** “아니요. 여기서는 DB Pod의 이름과 저장 공간 연결을 관리하며, 복제본은 1개입니다.”

보충: PostgreSQL 복제·장애 전환·백업은 별도 설계가 필요해.
PVC가 Bound인 것은 사용할 저장 공간에 연결됐다는 뜻이지 데이터 복구까지 준비됐다는 뜻은 아니야.

### Q34. initContainer가 하는 일과 실패하면 어떻게 되는지 설명해 주세요.

**짧은 답변:** “앱 시작 전에 Alembic으로 DB 구조를 맞추고, 이 작업이 성공해야 앱 컨테이너가 시작됩니다.”

보충: DB가 준비되지 않았거나 마이그레이션에 문제가 있으면 migrate 로그와 DB 상태를 봐야 해.
여러 Pod가 동시에 시작할 때의 마이그레이션 경쟁 문제까지 이 구성만으로 해결했다고 말하면 안 돼.

### Q35. 왜 운영 서버에서 pip install을 직접 하지 않고 이미지에 넣었나요?

**짧은 답변:** “앱 코드와 실행 의존성을 패키지로 묶어 같은 실행 구성을 배포하기 위해서입니다.”

보충: 이미지 빌드 단계의 RUN으로 설치하므로 앱 컨테이너를 시작할 때마다 패키지를 다시 설치하지 않아.
다만 기반 이미지와 의존성 전체를 완전히 고정한 빌드 재현성까지 보장하는 것은 아니야.

### Q36. GPU 서버도 OpenShift에 배포한 것인가요?

**짧은 답변:** “아니요. GPU 서버는 외부에 있고 Agent가 사용 현황을 OpenShift 웹앱으로 전송합니다.”

보충: 서버 등록 CLI는 DB에 GPU 서버 정보를 등록하는 명령이지 GPU 서버를 생성하는 명령이 아니야.
Agent에는 Route 주소, 서버 ID, 인증 토큰이 필요해.

### Q37. 앱 Pod가 정상인데 GPU 상태가 갱신되지 않으면 어디를 보나요?

**짧은 답변:** “Agent 실행 여부, Route 연결, 서버 ID와 토큰, 스냅샷 요청 로그를 확인합니다.”

보충: 웹앱의 건강 상태와 외부 수집기의 동작은 별개야. 401이면 토큰 설정을,
수집 로그가 없으면 외부 Agent나 통신 경로를 먼저 확인하는 식으로 범위를 좁혀.
수집이 오래 끊기면 앱 상태 판별에서 UNKNOWN으로 바뀔 수 있어.

### Q38. 왜 브라우저에서 HTTPS인데 앱은 8080 HTTP로 실행하나요?

**짧은 답변:** “OpenShift Route에서 TLS를 종료하고 내부 Service의 HTTP 포트로 전달하는 edge 구성이기 때문입니다.”

보충: 앱이 인증서를 직접 관리하지 않는 구성이야. 외부 HTTPS와 내부 구간 암호화는 별개이므로 전 구간 TLS라고 표현하지 않아.

### Q39. Argo CD에 ReplicaSet이 여러 개 보이면 앱도 여러 개 실행 중인가요?

**짧은 답변:** “꼭 그렇지는 않습니다. 이전 버전의 ReplicaSet이 남아 있을 수 있어서 실제 Pod 수와 Ready 상태를 확인해야 합니다.”

보충: Deployment가 버전별 Pod 템플릿과 교체 과정을 관리하면서 생긴 이력이야.
이전 ReplicaSet의 desired/actual replicas가 0이면 그 버전의 앱 Pod는 실행 중이지 않을 수 있어.

### Q40. 빌드 성공, Pod Running, Ready, 실제 서비스 성공은 어떻게 다른가요?

**짧은 답변:** “빌드는 이미지 생성, Running은 Pod 실행 상태, Ready는 요청 수신 준비, 실제 서비스 성공은 사용자 기능 검증입니다.”

보충: 이미지가 만들어졌어도 시작에 실패할 수 있고, Pod가 Running이어도 readiness가 실패할 수 있어.
Ready여도 특정 예약 기능에 버그가 있을 수 있으므로 각 단계를 나눠 확인해.

### Q41. Secret 생성 스크립트를 다시 실행하면 기존 설정이 그대로 유지되나요?

**짧은 답변:** “두 Secret이 모두 있고 Force를 쓰지 않으면 유지하지만, 하나만 없는 경우에도 재생성이 진행될 수 있어 주의가 필요합니다.”

보충: 현재 스크립트는 최초 설치용이야. 기존 데이터가 있는 상태의 부분 복구나 비밀번호 교체를
완전히 안전하게 처리하는 도구는 아니므로, 지금 있는 Secret과 DB 상태를 먼저 확인해야 해.

### Q42. 기존 배포도 자동 배포라고 할 수 있지 않나요?

**짧은 답변:** “기존에도 이미지 변경 후 앱 반영은 자동이었습니다. 이번에는 코드 push부터 테스트·빌드를 자동화하고 GitOps 방식으로 배포 기준을 바꿨습니다.”

보충: “원래는 모든 단계가 수동이었다”보다 “수동 빌드 시작을 포함한 기존 흐름을 CI/CD로 연결했다”가 정확해.
이렇게 설명하면 기존 팀원 작업과 네가 확장한 부분을 모두 명확하게 말할 수 있어.

---

## 12. 발표할 때는 이 순서로 설명하면 된다

1. **서비스 소개:** “언제비어?는 연구실 공유 GPU 현황 조회·예약·알림 서비스입니다.”
2. **내 역할:** “기존 배포를 이어받아 자동화와 운영 상태 확인을 맡았습니다.”
3. **배포 구조:** Route → Service → 앱 → DB, DB는 PVC 사용.
4. **자동화:** push → Actions → Tekton 테스트·빌드 → Git digest 갱신 → Argo CD 배포.
5. **근거:** CI 성공 실행, 자동 커밋, Argo CD 동기화·앱 상태를 연결해서 보여주기.
6. **운영 확인:** Prometheus 요청 그래프와 Loki 요청 로그 보여주기.
7. **범위:** 검증한 내용과 main 전환·백업 등 남은 작업 설명.

발표 자료에는 Dockerfile, 앱·DB 실행 상태, CI 성공, 이미지 자동 커밋, Argo CD,
Prometheus 그래프, Loki 요청 로그 화면을 담으면 돼. 이 문서에는 스크린샷 파일 자체는 첨부하지 않았어.

지금 꼭 기억할 다섯 문장은 다음이야.

> **CI는 코드를 검증하고 이미지를 만든다.**
>
> **Git에 기록된 이미지 digest가 배포 기준이다.**
>
> **Argo CD가 그 기준을 실제 클러스터에 적용한다.**
>
> **Prometheus는 숫자와 추세를, Loki는 개별 요청 기록을 보여준다.**
>
> **내 역할은 기존 서비스를 안전하게 변경·배포하고 상태를 확인할 수 있는 흐름으로 연결한 것이다.**

세부 실행 기록과 설치 명령이 필요하면 [CI 문서](ci/README.md), [GitOps 문서](gitops/README.md),
[모니터링·로그 문서](observability/README.md)를 참고하면 돼.
