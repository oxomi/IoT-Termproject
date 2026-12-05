import json
import logging

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.observability import JsonFormatter, install_observability


@pytest.fixture
def observed_app(caplog):
    app = FastAPI()
    install_observability(app)
    logger = logging.getLogger('labgpu')
    logger.addHandler(caplog.handler)

    @app.get('/items/{item_id}')
    def item(item_id: str):
        return {'ok': True}

    @app.post('/reject')
    def reject():
        raise HTTPException(403, 'denied')

    @app.get('/crash')
    def crash():
        raise RuntimeError('sensitive exception detail')

    @app.get('/healthz')
    def health():
        return {'status': 'ok'}

    @app.get('/readyz')
    def not_ready():
        raise HTTPException(503, 'database not ready')

    yield app
    logger.removeHandler(caplog.handler)


def test_metrics_count_routes_not_ids_and_scrapes_do_not_count(observed_app):
    with TestClient(observed_app) as client:
        client.get('/items/private-user-a')
        client.get('/items/private-user-b')
        client.get('/healthz')
        metrics = client.get('/metrics')
        repeated = client.get('/metrics')
    assert metrics.status_code == 200
    assert 'text/plain' in metrics.headers['content-type']
    assert 'labgpu_http_requests_total{method="GET",route="/items/{item_id}",status_code="200"} 2.0' in metrics.text
    assert 'private-user-' not in metrics.text
    assert 'route="/healthz"' not in metrics.text
    assert 'route="/metrics"' not in repeated.text
    assert 'labgpu_http_request_duration_seconds_bucket' in metrics.text


def test_request_log_omits_credentials_body_and_query(observed_app, caplog):
    with TestClient(observed_app) as client:
        response = client.post('/reject?token=query-secret', json={'password': 'body-secret'},
                               headers={'Authorization': 'Bearer auth-secret', 'Cookie': 'private=cookie-secret'})
    record = next(r for r in caplog.records if getattr(r, 'event', '') == 'http_request')
    payload = json.loads(JsonFormatter().format(record))
    assert payload['request_id'] == response.headers['x-request-id']
    assert payload['status_code'] == 403
    assert payload['level'] == 'WARNING'
    assert payload['route'] == '/reject'
    assert payload['duration_ms'] >= 0
    assert 'secret' not in json.dumps(payload)


def test_unhandled_exception_is_counted_and_logged_without_message(observed_app, caplog):
    with TestClient(observed_app, raise_server_exceptions=False) as client:
        assert client.get('/crash').status_code == 500
        metrics = client.get('/metrics').text
    assert 'route="/crash",status_code="500"} 1.0' in metrics
    record = next(r for r in caplog.records if getattr(r, 'error_type', '') == 'RuntimeError')
    assert 'sensitive exception detail' not in JsonFormatter().format(record)


def test_unknown_urls_share_one_label_and_do_not_leak_paths(observed_app, caplog):
    with TestClient(observed_app) as client:
        client.get('/unknown-private-a')
        client.get('/unknown-private-b')
        metrics = client.get('/metrics').text
    assert 'route="__unmatched__",status_code="404"} 2.0' in metrics
    assert 'unknown-private' not in metrics
    assert all('unknown-private' not in JsonFormatter().format(r) for r in caplog.records)


def test_failed_probe_is_logged_but_not_in_business_request_metrics(observed_app, caplog):
    with TestClient(observed_app) as client:
        assert client.get('/readyz').status_code == 503
        metrics = client.get('/metrics').text
    assert 'route="/readyz"' not in metrics
    assert any(getattr(r, 'status_code', None) == 503 for r in caplog.records)


def test_multiple_apps_have_independent_metric_registries():
    apps = [FastAPI(), FastAPI()]
    for app in apps:
        install_observability(app)
    with TestClient(apps[0]) as first, TestClient(apps[1]) as second:
        first.get('/missing')
        assert 'status_code="404"' in first.get('/metrics').text
        assert 'status_code="404"' not in second.get('/metrics').text
