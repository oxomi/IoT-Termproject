# Tekton CI (team2)

현재 단계: 수동 실행용 테스트·이미지 빌드 설정. GitHub push 트리거와 Argo CD 배포 연결은 아직 포함하지 않는다.

## 실행 흐름

1. GitHub에 존재하는 전체 커밋 SHA(40자)를 입력한다.
2. 해당 커밋의 소스를 내려받고 Python 3.12에서 `requirements-dev.txt`를 설치한다.
3. TaskRun Pod의 PostgreSQL 16 sidecar에 연결해 `pytest`를 실행한다.
4. 테스트 성공 시 `labgpu-app-ci` BuildConfig로 **같은 커밋**을 빌드한다.
5. PipelineRun 결과에 빌드 이름과 이미지 digest를 남긴다.

테스트 DB는 실행마다 별도 `emptyDir` 볼륨을 사용한다. 운영 DB/PVC/Secret은 사용하지 않는다.
YAML에 있는 테스트 비밀번호는 이 임시 DB 전용이며 운영 자격증명이 아니다.
소스 다운로드는 공개 저장소 `oxomi/IoT-Termproject`를 대상으로 한다.

이미지는 별도 ImageStream `labgpu-app-ci:latest`에 저장한다. 기존 Deployment는
`labgpu-app:latest`를 감시하므로 이 CI를 실행해도 운영 웹앱은 자동 배포되지 않는다.
추후 GitOps 연결에는 실행별 `image-digest`를 사용해 버전을 고정한다.

## 검증 및 설치

저장소 루트에서 실행한다. `oc`가 team2에 접근할 수 있어야 한다.

```powershell
# 서버 검증만 수행 (저장·실행하지 않음)
oc apply --dry-run=server -n team2 -k labgpu-app/ci

# 실제 설치
oc apply -n team2 -k labgpu-app/ci

# GitHub에 push된 커밋만 지정. 로컬 미커밋 변경은 포함되지 않는다.
$revision = gh api repos/oxomi/IoT-Termproject/commits/feat/tekton-ci --jq .sha
.\labgpu-app\ci\run.ps1 -Revision $revision

oc get pipelineruns -n team2
oc get taskruns -n team2
```

`run.ps1 -Revision <SHA> -DryRun`은 PipelineRun 생성 요청만 서버에서 검증한다.
실제 설치 전에는 참조 Pipeline이 존재하지 않으므로 실행 가능성까지 보장하지 않는다.
PipelineRun은 기존 `pipeline` ServiceAccount를 사용한다. 이 계정에는 team2의
`openshift-pipelines-edit` RoleBinding이 이미 존재한다.

## 결과 확인

```powershell
oc get pipelinerun <실행이름> -n team2 -o yaml
oc logs -n team2 <test TaskRun의 Pod 이름> -c step-pytest
oc logs -n team2 build/<빌드이름>
```

실행 성공 여부는 PipelineRun의 `Succeeded` 조건으로 확인한다. pytest 요약은 테스트
Step 로그에 남고 JUnit XML은 임시 볼륨에만 남는다. 영구 테스트 보고서 업로드는 미구현이다.
빌드 제한 시간은 20분, 전체 PipelineRun 제한 시간은 45분이다.
외부 이미지/패키지/소스 다운로드가 필요하므로 실제 실행으로 네트워크와 이미지 호환성을 확인해야 한다.

## 현재 확인 범위와 다음 작업

- BuildConfig, ImageStream, Pipeline의 서버 dry-run 통과.
- 2026-12-05 실제 PipelineRun `labgpu-ci-bcdp6` 성공: 테스트 50개 통과,
  테스트/빌드 Task 모두 성공. 검증 커밋 `e3b1e52f67edcc029a233913cf1ed64895ec8648`.
- 빌드 `labgpu-app-ci-1`의 이미지 digest:
  `sha256:8ccfd4276c0458d9f8ff84b475b8c26a5f60a46ec46366107f8b62fabe2157f5`.
- 검증 후 운영 Deployment generation은 기존 `8`을 유지했고 웹앱/DB 모두 1개 Ready.
- 작업 브랜치는 `feat/tekton-ci`이며 `main`에는 아직 병합하지 않음.
- GitHub push 트리거: 미구현. 현재 계정은 저장소 push 권한은 있지만 admin 권한은 없으며,
  webhook 조회는 404 및 `admin:repo_hook` scope 필요 안내를 반환함.
  토큰 scope와 저장소 webhook 관리 권한을 확인하거나, 소유자가 webhook을 등록해야 함.
- Argo CD: team2에 관리 RoleBinding과 managed-by 라벨은 있지만, team21은
  openshift-gitops의 Application을 생성하거나 조회할 수 없음. 수업용 Argo CD UI/RBAC 또는
  관리자 제공 Application 등록 방식을 확인한 뒤 연결할 것.

참고: [Tekton Tasks / Sidecars](https://tekton.dev/docs/pipelines/tasks/),
[PipelineRuns](https://tekton.dev/docs/pipelines/pipelineruns/).
