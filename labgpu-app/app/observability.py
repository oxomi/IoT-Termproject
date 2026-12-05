"""Bounded HTTP metrics and structured application logs (one worker per Pod)."""
import json
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI
from prometheus_client import CollectorRegistry, Counter, Histogram, ProcessCollector, generate_latest
from prometheus_client.exposition import CONTENT_TYPE_LATEST
from starlette.responses import Response

QUIET_PATHS = {'/healthz', '/readyz', '/metrics', '/metrics/'}
HTTP_METHODS = {'GET', 'HEAD', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS', 'CONNECT', 'TRACE'}
LOG_FIELDS = ('request_id', 'method', 'route', 'status_code', 'duration_ms',
              'error_type', 'attempt', 'max_attempts', 'server_id', 'snapshot_status', 'reason')


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            'timestamp': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname, 'logger': record.name,
            'event': getattr(record, 'event', 'application'),
            'message': record.getMessage(),
        }
        for key in LOG_FIELDS:
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging():
    logger = logging.getLogger('labgpu')
    if not any(getattr(h, '_labgpu_json', False) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        handler._labgpu_json = True
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class HttpTelemetry:
    def __init__(self):
        self.registry = CollectorRegistry()
        ProcessCollector(registry=self.registry)
        self.requests = Counter('labgpu_http_requests_total', 'Completed HTTP requests.',
                                ('method', 'route', 'status_code'), registry=self.registry)
        self.duration = Histogram('labgpu_http_request_duration_seconds', 'HTTP response duration.',
                                  ('method', 'route'), registry=self.registry,
                                  buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10))


class RequestTelemetryMiddleware:
    def __init__(self, app, telemetry):
        self.app = app
        self.telemetry = telemetry
        self.log = logging.getLogger('labgpu.http')

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        scope.setdefault('state', {})['request_id'] = request_id
        status = 500
        error_type = None

        async def send_response(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
                message = dict(message)
                message['headers'] = list(message.get('headers', [])) + [(b'x-request-id', request_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_response)
        except Exception as error:
            error_type = type(error).__name__
            raise
        finally:
            elapsed = time.perf_counter() - started
            # Route templates avoid UUID/user input labels and unbounded 404 cardinality.
            route = getattr(scope.get('route'), 'path', '__unmatched__')
            method = scope['method'] if scope['method'] in HTTP_METHODS else 'OTHER'
            quiet = scope['path'] in QUIET_PATHS
            if not quiet:
                self.telemetry.requests.labels(method, route, str(status)).inc()
                self.telemetry.duration.labels(method, route).observe(elapsed)
            if not quiet or status >= 400 or error_type:
                extra = {'event': 'http_request', 'request_id': request_id, 'method': method,
                         'route': route, 'status_code': status, 'duration_ms': round(elapsed * 1000, 3)}
                if error_type:
                    extra['error_type'] = error_type
                level = logging.ERROR if status >= 500 or error_type else logging.WARNING if status >= 400 else logging.INFO
                self.log.log(level, 'HTTP request completed', extra=extra)


def install_observability(app: FastAPI):
    configure_logging()
    telemetry = HttpTelemetry()
    app.state.telemetry = telemetry
    app.add_middleware(RequestTelemetryMiddleware, telemetry=telemetry)

    @app.get('/metrics', include_in_schema=False)
    def metrics():
        return Response(generate_latest(telemetry.registry), headers={
            'Content-Type': CONTENT_TYPE_LATEST, 'Cache-Control': 'no-store',
        })
