# Argo CD 배포 준비 (team2)

현재 상태: 웹앱 매니페스트 서버 dry-run 통과. Argo CD Application 등록·동기화는 아직 수행하지 않았다.
먼저 공용 Argo CD의 로그인과 사용 가능한 AppProject 이름을 확인해야 한다.

## 관리 범위

- ConfigMap `labgpu-config`
- Deployment `labgpu-app`
- Service `labgpu-app`
- HTTPS Route `labgpu-app`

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
| Application Name | `labgpu-team2` |
| Project Name | team21에 허용된 Project 이름 (확인 필요) |
| Sync Policy | 처음에는 Manual |
| Repository URL | `https://github.com/oxomi/IoT-Termproject.git` |
| Revision | `feat/tekton-ci` |
| Path | `labgpu-app/gitops` |
| Cluster URL | `https://kubernetes.default.svc` |
| Namespace | `team2` |

YAML 등록 시 `application.example.yaml`의 `spec.project`를 실제 값으로 교체한다.
`team2` Kubernetes namespace와 Argo CD AppProject는 다른 개념이므로 이름이 같다고 가정하지 않는다.
team21은 현재 openshift-gitops namespace에 Application을 직접 생성할 Kubernetes 권한이 없다.
Argo CD UI 권한도 없다면 관리자에게 위 설정으로 Application 등록을 요청한다.
새 Argo CD 인스턴스를 만들거나 공용 관리자 권한을 변경하지 않는다.

## 검증 순서

1. 로컬에서 `oc apply --dry-run=server -n team2 -k labgpu-app/gitops` 실행.
2. 브랜치에 파일을 push하고 Argo CD Application을 Manual 정책으로 등록.
3. Argo CD Diff에서 위 4개 리소스, 동일 Route, 앱 이미지 교체와 ImageStream 트리거 제거를 확인.
4. 최초 Sync 후 `Synced / Healthy`, Deployment rollout, `/readyz`, 웹 로그인과 Agent 연동 확인.
5. 최초 동기화가 정상인 뒤 자동 Sync를 설정하고 CI 성공 이미지 digest를 Git에 반영하도록 연결.

현재 CI는 검증용 이미지만 만들며 GitOps 이미지 digest를 자동 수정하지 않는다.
따라서 위 5번까지 완료해야 코드 push부터 GitOps 배포까지 이어진다.

## 검증 기록

- 2026-12-05: ConfigMap, Service, Deployment, Route 서버 dry-run 통과.
- 아직 실제 리소스 적용, ImageStream 트리거 제거, 앱 재배포는 하지 않음.
- GitOps 이미지: `sha256:44c28145d670dd6053aea6743f5686aee8b4793b0827fc41a58dfba433204d99`.

참고: [Argo CD Applications in any namespace](https://argo-cd.readthedocs.io/en/stable/operator-manual/app-any-namespace/).
팀 namespace에 Application을 만들기만 해서는 충분하지 않으며 공용 컨트롤러와 AppProject 설정이 함께 필요하다.
