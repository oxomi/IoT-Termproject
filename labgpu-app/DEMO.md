# 언제비어? 배포 시연 안내

팀 꼬들대패 · 필수 1·3·4·6번 + 선택 7·8번. 약 6분 분량이다.
2026-12-05에 확인한 실행 기록을 사용하며, 발표 직전에는 현재 상태를 다시 확인한다.

## 미리 열어둘 화면

1. [서비스 로그인](https://labgpu-app-team2.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com/login)
2. [GitHub Actions 성공 실행](https://github.com/oxomi/IoT-Termproject/actions/runs/47498017697)
3. [OpenShift 콘솔](https://console-openshift-console.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com): 프로젝트 `team2`
4. [Argo CD](https://openshift-gitops-server-openshift-gitops.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com): Application `labgpu-app`
5. OpenShift Observe → Metrics / Logs를 각각 별도 탭으로 연다.

서비스 표시 이름은 **언제비어?**, 배포 리소스 이름은 **labgpu-app**이다.
현재 배포 기준은 `feat/tekton-ci` 브랜치의 `labgpu-app/gitops`이며, 아직 main으로 병합하지 않았다.

## 설명할 전체 흐름

```text
앱 코드 push → GitHub Actions → Tekton 테스트 → 컨테이너 이미지 빌드
  → 검증된 이미지 digest를 Git에 자동 커밋 → Argo CD 자동 동기화 → 앱 Pod 교체
  → Prometheus로 지표 조회 / Loki로 요청 로그 조회
```

GitHub Actions는 Tekton 실행과 결과 확인, 배포 버전 커밋을 담당한다.
Tekton은 테스트·빌드를 수행하고, Argo CD는 Git에 기록된 버전을 클러스터에 적용한다.

## 약 6분 시연 순서

| 순서 | 시간 | 보여줄 내용 | 설명 예시 |
|---|---|---|---|
| 1. 서비스·컨테이너 | 45초 | 서비스 화면과 [Dockerfile](Dockerfile) | “공유 GPU 현황·예약 서비스입니다. Python 3.12 앱을 컨테이너 이미지로 만들고 non-root로 실행합니다.” |
| 2. OpenShift 배포 | 45초 | team2의 앱 Deployment, DB StatefulSet, Service, Route | “웹앱과 PostgreSQL이 각각 실행됩니다. 외부 요청은 HTTPS Route와 Service를 거쳐 앱에 도달하고, DB는 PVC에 데이터를 보관합니다.” |
| 3. CI | 90초 | Actions의 두 job 성공, Tekton PipelineRun의 테스트·빌드 단계 | “push한 커밋을 임시 PostgreSQL에서 테스트하고, 성공한 동일 커밋으로 이미지를 만듭니다. 이 실행은 앱 테스트 56개와 CI 스크립트 테스트 9개를 통과했습니다.” |
| 4. GitOps | 60초 | 이미지 갱신 커밋, Argo CD의 Synced / Healthy와 자동 동기화 설정 | “CI가 이미지 digest를 Git에 기록하면 Argo CD가 감지해 배포합니다. 앱과 마이그레이션 컨테이너는 같은 이미지 버전을 사용합니다.” |
| 5. 모니터링 | 60초 | 앱 `up = 1`과 요청 수 그래프 | “Prometheus가 앱 지표를 수집하고 있습니다. 요청 수 변화를 통해 실제 트래픽을 확인할 수 있습니다.” |
| 6. 중앙 로그 | 60초 | Loki의 `http_request` 로그 한 건 | “요청 ID, 경로, 상태 코드, 처리 시간을 중앙에서 조회합니다. 특정 요청 ID로 문제가 발생한 요청을 추적할 수 있습니다.” |

전체 CI를 발표 도중 새로 실행할 필요는 없다. 검증된 실행 기록과 현재 서비스 상태를 연결해 보여준다.
새 push부터의 실시간 시연이 필요하다면 발표 전에 별도로 연습한다. 문서나 GitOps 파일만 바꾼 push는 CI를 실행하지 않는다.

## CI와 배포 버전을 연결해서 보여주기

| 항목 | 검증된 값 |
|---|---|
| 테스트한 소스 커밋 | [b48ffcc](https://github.com/oxomi/IoT-Termproject/commit/b48ffccb4234da8827dbe61e3663f9abda8f8b18) |
| Actions | [47498017697](https://github.com/oxomi/IoT-Termproject/actions/runs/47498017697), `test-and-build` / `publish-image` 성공 |
| Tekton PipelineRun | `labgpu-gh-47498017697-1` |
| OpenShift Build | `labgpu-app-ci-5` |
| 이미지 자동 갱신 커밋 | [336353c](https://github.com/oxomi/IoT-Termproject/commit/336353c) |
| 이미지 digest | `sha256:a28fdd99edbd4d564a4b4baa318f92f66f08ff7350973d7f66ce9627cf033675` |

Actions에서 CI 스크립트 테스트 결과를, OpenShift PipelineRun의 테스트 Step 로그에서 앱 pytest 결과를 보여준다.
Argo CD의 Git revision은 이후 문서 커밋까지 포함할 수 있으므로 위 소스 SHA와 달라도 된다.
배포 이미지의 일치 여부는 [kustomization.yaml](gitops/kustomization.yaml)의 digest와 실제 Deployment 이미지로 확인한다.
나중에 앱이 다시 배포되면 이 표는 과거 검증 기록이며, 최신 실행과 이미지를 따로 맞춰 보여준다.

## 모니터링·로그에 붙여 넣을 쿼리

Observe → Metrics에서 앱 수집 상태 확인:

```promql
up{namespace="team2",job="labgpu-app"}
```

값 `1`은 Prometheus의 메트릭 수집 성공을 뜻한다. 서비스 전체 기능의 성공 여부는 별도다.
이어 누적 요청 수를 확인한다:

```promql
labgpu_http_requests_total{namespace="team2"}
```

로그인 페이지를 몇 번 열고 다음 수집 주기(설정상 30초) 이후 다시 조회한다.
누적값이므로 꾸준히 증가할 수 있고, Pod 재시작 시 초기화된다.
Agent도 주기적으로 요청하므로 전체 증가량이 브라우저 요청 수와 같지는 않다.
응답 시간·오류율·CPU/메모리 추가 쿼리는 [queries.promql](observability/queries.promql)에 있다.

Observe → Logs에서 Application 로그, team2, 최근 15분으로 조회:

```logql
{kubernetes_namespace_name="team2"} |= "http_request"
```

로그 한 건의 `message`에서 다음 필드를 보여준다:

- `event`: `http_request`
- `request_id`: 요청 추적 ID
- `method`, `route`: HTTP 메서드와 경로
- `status_code`: 응답 코드
- `duration_ms`: 처리 시간(ms)

확인된 예시는 2026-12-05 21:18:14 KST의 `POST /api/v1/agent/snapshots`, 응답 `200`, 처리 시간 `18.761ms`다.
수집기가 Kubernetes 메타데이터를 붙이므로 로그가 길다. 앱 JSON은 바깥 로그의 `message` 문자열 안에 있다.

특정 요청 추적까지 보여주려면 다음 명령으로 로그인 페이지를 요청한다:

```powershell
$demoBaseUrl = 'https://labgpu-app-team2.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com'
$demoResponse = Invoke-WebRequest -UseBasicParsing "$demoBaseUrl/login"
$demoResponse.Headers['X-Request-ID']
```

출력된 ID를 복사해 Loki에서 검색한다. 중앙 수집에는 지연이 있을 수 있다.

```logql
{kubernetes_namespace_name="team2"} |= "복사한_요청_ID"
```

이 ID 연계 시연은 발표 전 연습 항목이다. 기존 검증에서는 응답 ID와 Pod 로그의 일치,
새 JSON 로그의 Loki 조회를 각각 확인했으며 동일 요청 ID의 Loki 검색까지 확인한 것은 아니다.

## 저장할 증빙 체크리스트

아래 체크는 실제 캡처를 저장한 뒤 표시한다. 기존 대화에서 확인한 화면도 별도로 저장해 발표 자료에 넣는다.

- [ ] `01-container.png`: Dockerfile의 기반 이미지, USER, 실행 명령 (필수 1번)
- [ ] `03-openshift.png`: team2 앱·DB의 Ready 상태와 서비스 Route (필수 3번, 필요하면 두 장)
- [ ] `04-ci.png`: Actions 두 job 성공과 실행 번호 (필수 4번)
- [ ] `04-tekton.png`: PipelineRun 테스트·빌드 성공 및 pytest 결과 (필수 4번, 필요하면 두 장)
- [ ] `06-gitops.png`: Argo CD Synced / Healthy, 추적 브랜치, 자동 동기화 활성화 (필수 6번)
- [ ] `06-image-commit.png`: 검증 이미지 digest를 갱신한 자동 커밋 (필수 6번)
- [ ] `07-metrics.png`: 쿼리와 team2 앱 결과가 함께 보이는 `up` / 요청 수 그래프 (선택 7번)
- [ ] `08-logs.png`: Loki 조회 화면과 앱 JSON의 상태 코드·처리 시간·요청 ID (선택 8번)

캡처는 결과를 읽을 수 있게 범위를 잡고, 로그인 토큰이나 Secret 화면은 포함하지 않는다.
이 문서에는 실제 스크린샷 파일이 첨부돼 있지 않다.

## 발표 직전 확인

저장소 루트의 PowerShell에서 읽기 전용으로 상태를 확인한다:

```powershell
oc project team2
oc get deploy/labgpu-app statefulset/labgpu-db -n team2
oc get route labgpu-app -n team2
oc get pipelinerun labgpu-gh-47498017697-1 -n team2
oc get deploy labgpu-app -n team2 -o jsonpath='{.spec.template.spec.containers[0].image}'
```

앱과 DB는 `Ready 1/1`, 해당 PipelineRun은 `Succeeded`인지 확인한다.
Argo CD의 Synced / Healthy와 자동 동기화는 브라우저에서 확인한다.
현재 CI 토큰 만료일은 **2027-01-04 16:14:13 KST**이며 갱신 방법은 [CI 문서](ci/README.md)에 있다.

지표·로그 조회 오류가 다시 나면 최신 결과가 나온 것처럼 설명하지 말고,
저장된 검증 화면의 날짜를 밝히고 현재 앱 상태와 구분해 설명한다.

## 구현 범위와 이후 정리

- 기존 공용 OpenShift·Prometheus·Loki·Argo CD를 활용했다. 새 클러스터나 LokiStack을 설치한 작업은 아니다.
- Prometheus 경보 규칙을 정의했지만 실제 경보 발생과 외부 알림 전송은 검증하지 않았다.
- 이번 시연 준비는 문서 작업이다. main 전환은 별도 작업으로 남아 있다.
  전환 시에는 Actions 대상 브랜치, `dispatch.py`와 `promote.py`의 브랜치 제한,
  관련 테스트·CI 기본 ref, Argo CD target revision을 함께 정리해야 한다.
  Argo CD에서 브랜치만 바꾸는 것으로 전체 CI 전환이 끝나지는 않는다.

상세 근거: [CI](ci/README.md) · [GitOps](gitops/README.md) · [모니터링·로그](observability/README.md).
