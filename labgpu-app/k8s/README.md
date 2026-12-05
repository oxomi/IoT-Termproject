# ROSA(OpenShift) 배포

로컬 Docker 없이 OpenShift가 GitHub의 `labgpu-app/Dockerfile`로 이미지를 빌드한다.

이 문서의 수동 명령은 기존 최초 배포 방식이다. 현재 웹앱은 `../gitops/`와 Argo CD로 관리한다.
기존 구성까지 포함한 전체 동작 설명은 [배포 전체 설명서](../DEPLOYMENT_GUIDE.md)의 3절을 참고한다.

| 파일 | 내용 |
|---|---|
| `build.yaml` | ImageStream + BuildConfig (Git → Docker 전략 빌드) |
| `postgres.yaml` | PostgreSQL 16 StatefulSet + PVC 1Gi + Service |
| `app.yaml` | ConfigMap, Deployment(initContainer로 `alembic upgrade head`), Service, Route(HTTPS) |
| `kustomization.yaml` | 기존 최초 배포용 `oc apply -k k8s/` 묶음 (현재 Argo CD 경로는 `../gitops/`) |
| `create-secrets.ps1` | Secret `labgpu-db`, `labgpu-app` 생성 (Git에 넣지 않음) |

## 수동 배포 (최초 1회)

`labgpu-app` 폴더에서 PowerShell:

```powershell
# 0) 로그인: 콘솔 오른쪽 위 계정 → Copy login command 의 명령 실행
oc login --token=... --server=...
oc project <프로젝트 이름>

# 1) 새 환경의 Secret: DB 비밀번호·세션 키는 무작위 생성, AGENT_TOKEN은 .env에 있으면 재사용
#    메일 알림을 켜려면 .env에 SMTP_USERNAME/SMTP_PASSWORD/MAIL_FROM을 넣고 실행
.\k8s\create-secrets.ps1

# 2) 리소스 생성
oc apply -k k8s/

# 3) 이미지 빌드 (끝나면 Deployment가 자동 롤아웃)
oc start-build labgpu-app --follow
oc rollout status deploy/labgpu-app

# 4) GPU 서버 등록
oc exec deploy/labgpu-app -- python -m app.cli add-server --id lab-server-01 --name "연구실 GPU 서버" --source real

# 5) 주소 확인 + 메일 링크 주소 설정
$url = "https://" + (oc get route labgpu-app -o jsonpath='{.spec.host}')
oc set data configmap/labgpu-config APP_BASE_URL=$url
oc rollout restart deploy/labgpu-app
$url
```

## 랩 서버 Agent를 배포 주소로

배포 담당 → Agent 운영자에게 **Route 주소**와 **AGENT_TOKEN**(아래 명령으로 확인, DM으로 전달)만 넘기면 된다.
클러스터에서 랩 서버로 접속할 일은 없다 (Agent가 바깥으로 HTTPS 전송).

```powershell
oc extract secret/labgpu-app --keys=AGENT_TOKEN --to=-
```

랩 서버에서 (터널 불필요):

```bash
read -s AGENT_TOKEN && export AGENT_TOKEN
export SERVER_ID=lab-server-01 LABGPU_API_URL=https://<route 주소>
python3 -m agent.client
```

## 코드 변경 반영

`main`에 push 후 `oc start-build labgpu-app --follow` → 새 이미지로 자동 롤아웃(마이그레이션 포함).
Sprint 3: Tekton(빌드·테스트 자동화) + ArgoCD(이 디렉터리 동기화)로 대체.

`feat/tekton-ci` 브랜치에서는 GitHub Actions가 push를 받아 Tekton 테스트·이미지 빌드를 자동 실행한다.
설정과 검증 결과는 [../ci/README.md](../ci/README.md) 참고.
CI 성공 후 GitOps 이미지 digest를 브랜치에 기록하고 Argo CD가 웹앱을 배포하도록 연결했다.
GitOps 전환 후 웹앱은 `../gitops/`에서 관리하며 이 디렉터리의 수동 배포 설정을 다시 적용하지 않는다.

## 참고

- 기존 Deployment의 `image.openshift.io/triggers`가 이미지 필드를 바꿨다.
  현재 GitOps 정의에서는 이 트리거를 제거하고 Git의 digest를 Argo CD가 반영한다.
- 마이그레이션을 initContainer로 실행하며 현재 replicas는 1이다. 확장할 때는 별도 마이그레이션 Job 등과
  동시 실행·백그라운드 작업의 안전성을 검토해야 한다.
- DB 데이터는 PVC에 남는다. Secret 변경만으로 이미 초기화된 DB 내부 비밀번호까지 변경되지는 않는다.
  운영 데이터가 있다면 DB 사용자 비밀번호와 앱 접속 설정을 일치시키는 절차가 필요하며, 비밀번호 문제 때문에 PVC를 삭제하지 않는다.
- `create-secrets.ps1`은 두 Secret이 모두 존재하고 `-Force`가 없을 때만 건너뛴다.
  한쪽만 없으면 기존 Secret도 재생성할 수 있으므로, 운영 중 부분 복구용으로 그대로 실행하지 않는다.
