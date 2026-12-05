# 모니터링·로깅 (선택 7·8번)

목표: 언제비어?의 요청량·응답 시간·오류율을 확인하고, 문제가 생긴 요청을 Loki 로그에서 찾는다.
기존 OpenShift Prometheus와 LokiStack을 활용한다. 별도 Grafana/Loki 서버를 설치하지 않는다.

## 구성과 현재 상태

- 앱: `/metrics`에 Prometheus 형식의 요청 수·응답 시간·프로세스 자원 지표 제공.
- 요청 로그: stdout에 한 줄 JSON으로 출력. `event`, `request_id`, `method`, `route`,
  `status_code`, `duration_ms`로 검색한다. 응답의 `X-Request-ID`와 로그를 연결한다.
- 앱 이벤트: `agent_snapshot`, `mail_delivery_failed`, `mail_worker_failed`, `reevaluate_failed`.
- GitOps: `gitops/monitoring.yaml`의 ServiceMonitor가 앱 Service의 `http` 포트 `/metrics`를 30초마다 수집한다.
  PrometheusRule에 수집 실패·지속적인 5xx 오류율 경보를 정의했다. 외부 메일/Slack 통보는 구성하지 않는다.
- team21은 ServiceMonitor 직접 생성·조회 권한이 없지만, 기존 Argo CD의 team2 관리 역할에는
  `monitoring.coreos.com` 리소스 관리 권한이 명시적으로 위임돼 있어 GitOps로 배포한다.
  실제 Prometheus 수집 성공은 콘솔의 `up = 1`과 앱 요청 지표 그래프로 확인했다.
- 로깅 Operator, Loki Operator, logging-view-plugin과 team2 로그 조회 RoleBinding은 설치돼 있다.
  Loki에서 새 JSON 요청 로그의 request_id·상태 코드·응답 시간을 조회해 중앙 수집을 확인했다.

## 지표 확인

```powershell
$url = 'https://labgpu-app-team2.apps.rosa.inst3-rosa.8kej.p3.openshiftapps.com'
$response = Invoke-WebRequest "$url/login"
$response.Headers['X-Request-ID']
Invoke-RestMethod "$url/metrics"
oc adm top pods -n team2
```

OpenShift의 Observe → Metrics에서 `queries.promql`의 쿼리를 하나씩 실행한다.
먼저 `up{namespace="team2",service="labgpu-app"}`가 1인지 확인한다.
`rate(...[5m])`는 여러 번의 scrape가 쌓여야 하므로 배포 직후에는 1~2분 기다린다.
지표가 없다면 앱 `/metrics`, Argo CD의 ServiceMonitor 동기화 상태,
클러스터의 사용자 워크로드 모니터링 활성화 여부를 순서대로 확인한다.

HTTP 지표의 route 라벨은 `/api/v1/gpus/{gpu_id}` 같은 경로 템플릿을 사용한다.
존재하지 않는 경로는 `__unmatched__`, 비표준 메서드는 `OTHER`로 묶어 라벨 수 증가를 막는다.
정상 `/healthz`, `/readyz`, `/metrics` 요청은 요청량·응답 시간 통계와 요청 로그에서 제외한다.
실패한 상태 확인 요청은 로그에 남긴다. `/metrics`는 DB 접근 없이 메모리의 집계값을 반환한다.
현재 앱과 같이 Pod당 Python worker 1개를 전제로 하며, worker를 늘릴 때는 multiprocess 수집 설계가 필요하다.
Pod 재시작 시 counter가 초기화되므로 절대값보다 `rate`/`increase`로 해석한다.

## 중앙 로그 확인

OpenShift Observe → Logs에서 로그 유형 Application, namespace team2, 최근 1시간을 선택한다.

```logql
{kubernetes_namespace_name="team2"}
```

앱 요청만 검색:

```logql
{kubernetes_namespace_name="team2"} |= "http_request"
```

메일 오류 / Agent 수집 이벤트:

```logql
{kubernetes_namespace_name="team2"} |= "mail_delivery_failed"
{kubernetes_namespace_name="team2"} |= "agent_snapshot"
```

응답에서 얻은 request ID를 그대로 검색하면 해당 요청 하나를 찾을 수 있다.

```logql
{kubernetes_namespace_name="team2"} |= "응답에서_복사한_request_id"
```

Loki에서 안 보일 때 앱 stdout과 비교:

```powershell
oc logs -n team2 deploy/labgpu-app -c app --tail=100
```

Pod 로그에 있는데 Loki에 없으면 앱 배포 문제가 아닌 수집·보관·조회 경로 문제다.
클러스터 관리자에게 team2 application 로그의 ClusterLogForwarder 입력/필터/출력,
logging-loki 저장소 상태와 조회 권한을 확인해달라고 요청한다.
운영 Pod에 개인 로그인 토큰을 전달해 중앙 로그 API를 우회 조회하지 않는다.

새 HTTP 로그는 요청 본문, query string, Authorization, Cookie, 실제 URL의 사용자 식별자를 기록하지 않는다.
메일 오류도 수신자 주소·SMTP 오류 원문 대신 오류 종류와 시도 횟수를 기록한다.
컨테이너 실행에서는 uvicorn의 기본 access log를 끄고 위 JSON 요청 로그를 사용한다.

## 시연 순서

1. 로그인 페이지를 몇 차례 열고 요청량·응답 시간 그래프 확인.
2. 없는 URL에 한 번 접근해 404 응답과 `X-Request-ID` 확인.
3. Loki에서 해당 ID 검색 → 동일 요청의 상태 코드·응답 시간 확인.
4. Pod CPU/메모리 그래프와 Argo CD의 ServiceMonitor/PrometheusRule 리소스 확인.

운영 DB 장애나 SMTP 실패를 일부러 만들 필요는 없다. 실제 장애가 있으면 관련 이벤트로 원인을 추적한다.
Grafana 별도 설치 여부보다 수집된 지표·실제 로그·문제 확인 과정을 증빙으로 남긴다.

## 실제 검증 기록 (2026-12-05)

- [Actions 47498017697](https://github.com/oxomi/IoT-Termproject/actions/runs/47498017697):
  전체 앱 테스트 **56개**, CI 스크립트 테스트 **9개** 통과 후 자동 배포 완료.
- 소스 커밋 `b48ffcc`, GitOps 이미지 갱신 커밋 `336353c`, Build `labgpu-app-ci-5`.
- 배포 digest: `sha256:a28fdd99edbd4d564a4b4baa318f92f66f08ff7350973d7f66ce9627cf033675`.
- 실제 `/login` 요청 3건 → HTTP 200 카운터 3, 없는 URL 요청 1건 → HTTP 404 카운터 1 확인.
  `/metrics`에서 응답 시간 histogram도 확인했다.
- 404 응답 request ID `6e943a363832443f864fb065fc571a7b`가 JSON Pod 로그의 request_id와 일치했다.
- 앱/DB Ready 1/1, `/readyz` 정상. 기본 Pod 지표 조회 가능
  (검증 시점 웹앱 CPU 5m / 메모리 74Mi, DB CPU 4m / 메모리 37Mi; 실시간 값은 변동).
- 사용자 콘솔 화면에서 `up = 1` 확인: namespace `team2`, job `labgpu-app`,
  Pod `labgpu-app-67bc486fd4-j2q9f`의 메트릭 수집 성공.
- `labgpu_http_requests_total{namespace="team2"}` 조회에서 시간에 따라 증가하는 요청 카운터 확인.
- Observe → Logs에서 새 앱 JSON 로그의 중앙 수집 확인 (2026-12-05 21:18:14 KST):
  `event=http_request`, `method=POST`, `route=/api/v1/agent/snapshots`,
  `status_code=200`, `duration_ms=18.761`, `request_id` 필드 확인.
  앱 JSON은 수집기가 붙인 Kubernetes 메타데이터 안의 `message` 문자열에 포함돼 있다.
- 선택 7번의 Prometheus 지표 수집·조회와 8번의 Loki 중앙 로그 수집·조회 검증 완료.
  경보 발생·외부 알림 전송과 위 404 요청 ID의 Loki 검색은 별도로 검증하지 않았다.

참고: [Prometheus Python client](https://prometheus.github.io/client_python/instrumenting/),
[OpenShift ServiceMonitor](https://docs.redhat.com/en/documentation/monitoring_stack_for_red_hat_openshift/4.19/html/configuring_user_workload_monitoring/configuring-metrics-uwm),
[Loki 로그 형식](https://docs.redhat.com/en/documentation/red_hat_openshift_logging/6.6/html/reference/lokistack-data-model-and-log-format).
