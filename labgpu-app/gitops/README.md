# Argo CD 배포 준비 (team2)

현재 상태: AppProject `team2`의 Application `labgpu-app` 등록 및 최초 수동 동기화 성공.
사용자가 UI에서 자동 동기화를 활성화했다. CI 성공 이미지의 Git 반영과 Argo CD 자동 배포까지
실제 전체 흐름 검증을 완료했다. 결과는 아래 기록을 참고한다.

## 관리 범위

- ConfigMap `labgpu-config`
- Deployment `labgpu-app`
- Service `labgpu-app`
- HTTPS Route `labgpu-app`
- ServiceMonitor / PrometheusRule `labgpu-app` (선택 항목 7번)

기존 PostgreSQL, PVC, Secret, BuildConfig와 CI 리소스는 이 Application에서 관리하지 않는다.
`app.yaml`은 기존 `k8s/app.yaml`을 바탕으로 작성한 GitOps용 웹앱 정의다.
전환 후 웹앱 설정은 이 디렉터리를 기준으로 수정한다. 기존 `k8s/`를 다시 적용하면
ImageStream 트리거와 빈 APP_BASE_URL이 복원될 수 있으므로 혼용하지 않는다.

## 이미지와 주소

`kustomization.yaml`에서 앱과 마이그레이션 컨테이너의 이미지를 같은 digest로 고정한다.
초기 이미지는 테스트 50개가 통과한 `labgpu-app-ci-2`의 이미지다.
GitOps 정의에서는 OpenShift ImageStream 자동 롤아웃 트리거를 제거했다.
첫 동기화는 앱 Pod를 새 이미지로 교체하고 initContainer의 기존 마이그레이션 명령을 실행한다.
replicas=1이므로 최초 전환 시 상태를 관찰해야 한다. 운영 DB는 그대로 사용한다.
Route 주소와 메일 링크용 APP_BASE_URL은 현재 운영 주소로 고정해 유지한다.

## 공용 Argo CD에 등록

[공용 Argo CD](https://openshift-gitops-server-openshift-gitops.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com)
에서 OpenShift SSO로 로그인한다. 콘솔의 + NEW APP에서 다음 값을 사용한다.

| 필드 | 값 |
|---|---|
| Application Name | `labgpu-app` |
| Project Name | `team2` |
| Sync Policy | Automatic (Prune/Self Heal 비활성) |
| Repository URL | `https://github.com/oxomi/IoT-Termproject.git` |
| Revision | `feat/tekton-ci` |
| Path | `labgpu-app/gitops` |
| Cluster URL | `https://kubernetes.default.svc` |
| Namespace | `team2` |

`application.example.yaml`에 확인된 앱 이름, AppProject와 자동 동기화 설정을 기록했다.
Kubernetes namespace와 Argo CD AppProject는 별개이며 이 수업 환경에서는 둘 다 `team2`다.
team21은 현재 openshift-gitops namespace에 Application을 직접 생성할 Kubernetes 권한이 없다.
Argo CD UI 권한도 없다면 관리자에게 위 설정으로 Application 등록을 요청한다.
새 Argo CD 인스턴스를 만들거나 공용 관리자 권한을 변경하지 않는다.

## 검증 순서

1. 로컬에서 `oc apply --dry-run=server -n team2 -k labgpu-app/gitops` 실행.
2. 브랜치에 파일을 push하고 Argo CD Application을 Manual 정책으로 등록.
3. Argo CD Diff에서 위 리소스, 동일 Route, 앱 이미지 교체와 ImageStream 트리거 제거를 확인.
4. 최초 Sync 후 `Synced / Healthy`, Deployment rollout, `/readyz`, 웹 로그인과 Agent 연동 확인.
5. 최초 동기화가 정상인 뒤 자동 Sync를 설정하고 CI 성공 이미지 digest를 Git에 반영하도록 연결.

CI의 `publish-image` job은 테스트·빌드 성공 후 `kustomization.yaml`의 digest를 GitHub API로
같은 `feat/tekton-ci` 브랜치에 커밋한다. Argo CD는 해당 Git 변경을 감지해 자동 배포한다.
앱과 마이그레이션 컨테이너는 같은 digest를 사용한다.
빌드 중 브랜치가 앞서 나갔다면 해당 빌드의 배포 반영을 건너뛰며, non-fast-forward push는 허용하지 않는다.
자동 커밋은 `ci: 검증된 이미지 배포 버전 갱신 (...)` 형식이다.
GitOps 파일만 바뀐 push는 CI를 실행하지 않아 빌드 반복을 방지한다.

## 검증 기록

- 2026-12-05: ConfigMap, Service, Deployment, Route 서버 dry-run 통과.
- 최초 수동 Sync 완료: 화면 Synced / Healthy, Deployment 롤아웃 완료.
  ImageStream 트리거 제거 확인, `/healthz`, `/readyz`, `/login` 모두 HTTP 200.
- 자동 Sync: 2026-12-05 전체 흐름 검증 성공.
  [Actions 실행 47495342594](https://github.com/oxomi/IoT-Termproject/actions/runs/47495342594)
  에서 CI 스크립트 테스트 9개, 앱 테스트 50개, 이미지 빌드 및 Git 반영 job 모두 통과.
- 검증 소스 커밋: `08290c4856f765e1b9d4459ed9ee8290de4c0e26`.
  자동 배포 버전 커밋: `616f4f616c1f030d4c9cb7dec5df00c279d21bcf`.
- PipelineRun: `labgpu-gh-47495342594-1`, Build: `labgpu-app-ci-4`.
  배포된 digest: `sha256:ab148fa277300ffc2ce45b753b06b17591917cc70856c1c84774761b59f5df93`.
- 수동 SYNC나 `oc apply` 없이 Deployment generation이 9 → 10으로 변경되고 롤아웃 완료.
  앱과 마이그레이션 컨테이너에 동일 digest 적용, DB Ready 1/1,
  `/healthz`, `/readyz`, `/login` HTTP 200 확인.
- `main`은 `6316eaf2e66194d0ba6ec1546e292cda3b5e0c25`로 유지.
- GitOps 이미지: `sha256:44c28145d670dd6053aea6743f5686aee8b4793b0827fc41a58dfba433204d99`.

참고: [Argo CD Applications in any namespace](https://argo-cd.readthedocs.io/en/stable/operator-manual/app-any-namespace/).
팀 namespace에 Application을 만들기만 해서는 충분하지 않으며 공용 컨트롤러와 AppProject 설정이 함께 필요하다.
