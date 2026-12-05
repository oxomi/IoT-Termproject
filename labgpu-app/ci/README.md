# Tekton CI (team2)

현재 단계: GitHub 브랜치 push → Tekton 테스트·이미지 빌드 → Actions 결과 표시까지
실제 자동 실행 검증 완료. CI 성공 이미지 digest의 Git 반영과 Argo CD 자동 배포까지 검증했다.

## GitHub push 자동 실행

`.github/workflows/tekton-ci.yaml`은 `feat/tekton-ci`의 앱/CI 코드 변경 push만 처리한다.
Markdown 문서나 GitOps 파일만 수정한 push는 실행하지 않는다. `main`, 다른 브랜치, PR 이벤트는 처리하지 않는다.

```text
feat/tekton-ci push
  → GitHub Actions (전달 스크립트 테스트)
  → OpenShift API로 labgpu-ci PipelineRun 생성
  → Tekton: 테스트 → 검증 이미지 빌드
  → Actions가 최종 성공/실패를 기다리고 결과·이미지 digest 표시
  → publish-image job이 검증된 digest를 작업 브랜치에 커밋
  → Argo CD가 Git 변경을 동기화해 웹앱 배포
```

저장소 webhook 설정은 사용하지 않는다. GitHub Actions에는 다음 Secret이 필요하다.

| 이름 | 용도 |
|---|---|
| `LABGPU_OPENSHIFT_SERVER` | OpenShift API HTTPS 주소 |
| `LABGPU_OPENSHIFT_TOKEN` | team2의 CI 실행 전용 계정 토큰 |

`rbac.yaml`의 `labgpu-ci-dispatcher`는 team2에서 PipelineRun 생성·조회 권한을 가진다.
`labgpu-ci-runner`는 `labgpu-app-ci` 빌드 시작과 빌드 결과 조회에 사용한다.
개인 로그인 토큰과 운영 DB Secret은 Actions로 보내지 않는다.
PipelineRun 생성 권한은 워크로드를 실행할 수 있는 권한이므로 GitHub 저장소 쓰기 권한은 신뢰하는 팀원에게만 부여한다.

설치·연결(접속 토큰의 GitHub 저장에 대한 승인 후):

```powershell
oc apply -n team2 -k labgpu-app/ci
.\labgpu-app\ci\setup-github.ps1
```

설정 스크립트는 최대 30일(720시간) 토큰을 발급하고 Secret으로 전달한다.
실제 만료일은 클러스터 정책에 따라 짧아질 수 있으므로 출력된 UTC 만료일을 확인한다.
2026-12-05 설정한 토큰 만료일: **2027-01-04 16:14:13 KST** (07:14:13 UTC).
만료 전에 같은 스크립트를 실행하면 GitHub Secret을 갱신한다. 이전 토큰은 원래 만료일까지 유효하다.
즉시 전체 폐기가 필요하면 dispatcher ServiceAccount를 삭제한 뒤 재생성하고 Secret을 다시 설정한다.
GitHub 실행 취소는 이미 생성된 Tekton PipelineRun을 취소하지 않으며, 클러스터 실행 제한 시간은 유지된다.
CI YAML을 수정했을 때는 `oc apply -n team2 -k labgpu-app/ci`로 클러스터 정의도 갱신해야 한다.
Actions는 지정된 Pipeline을 실행하며 Git의 CI 정의를 자동 설치하지 않는다.

## 실행 흐름

1. GitHub에 존재하는 전체 커밋 SHA(40자)를 입력한다.
2. 해당 커밋의 소스를 내려받고 Python 3.12에서 `requirements-dev.txt`를 설치한다.
3. TaskRun Pod의 PostgreSQL 16 sidecar에 연결해 `pytest`를 실행한다.
4. 테스트 성공 시 `labgpu-app-ci` BuildConfig로 **같은 커밋**을 빌드한다.
5. PipelineRun 결과에 빌드 이름과 이미지 digest를 남긴다.

테스트 DB는 실행마다 별도 `emptyDir` 볼륨을 사용한다. 운영 DB/PVC/Secret은 사용하지 않는다.
YAML에 있는 테스트 비밀번호는 이 임시 DB 전용이며 운영 자격증명이 아니다.
소스 다운로드는 공개 저장소 `oxomi/IoT-Termproject`를 대상으로 한다.

이미지는 별도 ImageStream `labgpu-app-ci:latest`에 저장하고 실행별 digest를 Git에 기록한다.
웹앱의 기존 ImageStream 롤아웃 트리거는 제거했으며, Argo CD가 Git의 digest를 기준으로 배포한다.
수동 `run.ps1`은 테스트·빌드만 실행한다. Git 반영은 GitHub Actions의 `publish-image` job이 맡는다.
이 job만 `contents: write` 권한을 가지며 기본 테스트 job은 `contents: read`다.
빌드 중 브랜치가 변경되면 오래된 이미지 반영을 건너뛴다. Actions summary의 Published/Skipped를 확인한다.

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
새 PipelineRun은 `labgpu-ci-runner` ServiceAccount를 사용한다.
초기 검증 실행 `labgpu-ci-bcdp6`은 기존 `pipeline` ServiceAccount로 실행한 결과다.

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
- GitHub push 자동 실행: 2026-12-05 **성공**.
  [Actions 실행 47493040494](https://github.com/oxomi/IoT-Termproject/actions/runs/47493040494)
  에서 dispatcher 테스트 4개, Tekton 앱 테스트 50개와 이미지 빌드가 모두 통과했다.
  검증 커밋: `57c4f5f32ceb964a629b57f6aaa2e7e0553aa3e6`.
- 자동 PipelineRun: `labgpu-gh-47493040494-1`, 빌드: `labgpu-app-ci-2`.
  이미지 digest: `sha256:44c28145d670dd6053aea6743f5686aee8b4793b0827fc41a58dfba433204d99`.
- 전용 계정·역할과 GitHub Actions Secret 설치 완료. dispatcher의 직접 Deployment 수정 권한 없음 확인.
  운영 Deployment generation `8`, 웹앱/DB Ready 상태 유지. `main`은 변경하지 않음.
- Argo CD: UI에서 AppProject team2 / Application labgpu-app 등록, 최초 동기화 성공.
  자동 동기화 활성화 완료.
- 전체 자동 배포 검증: [Actions 47495342594](https://github.com/oxomi/IoT-Termproject/actions/runs/47495342594)
  성공. CI 스크립트 테스트 9개 / 앱 테스트 50개 통과, `labgpu-app-ci-4` 빌드 성공,
  Git 배포 버전 커밋 `616f4f6` 자동 생성, Argo CD의 실제 Pod 교체와 상태 응답 확인.
  상세 기록: [GitOps README](../gitops/README.md).

참고: [Tekton Tasks / Sidecars](https://tekton.dev/docs/pipelines/tasks/),
[PipelineRuns](https://tekton.dev/docs/pipelines/pipelineruns/).
