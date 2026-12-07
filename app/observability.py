"""Low-cardinality local metrics and structured request logging."""

import json
import logging
import time
from contextlib import contextmanager
from functools import wraps

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest
from starlette.requests import Request
from langgraph.errors import GraphInterrupt

registry = CollectorRegistry()
requests_total = Counter("enterprise_http_requests_total", "HTTP requests", ("method", "route", "status"), registry=registry)
request_duration = Histogram("enterprise_http_request_duration_seconds", "HTTP request duration until response headers", ("method", "route"), registry=registry)
operations_total = Counter('enterprise_operation_total', 'Completed operations', ('operation', 'outcome'), registry=registry)
operation_duration = Histogram('enterprise_operation_duration_seconds', 'Operation duration including model generation', ('operation',), buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300), registry=registry)
logger = logging.getLogger("enterprise.http")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False


async def observe_request(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = getattr(request.scope.get("route"), "path", "unmatched")
        method = request.method if request.method in {"GET", "POST", "PUT", "DELETE", "PATCH"} else "OTHER"
        elapsed = time.perf_counter() - start
        requests_total.labels(method, route, str(status)).inc()
        request_duration.labels(method, route).observe(elapsed)
        logger.info(json.dumps({"event": "http_request", "method": method, "route": route, "status": status, "duration_ms": round(elapsed * 1000, 2)}))


def metrics_bytes() -> bytes:
    return generate_latest(registry)


@contextmanager
def measure_operation(operation: str):
    start = time.perf_counter()
    outcome = 'success'
    try:
        yield
    except GraphInterrupt:
        outcome = 'interrupted'
        raise
    except BaseException:
        outcome = 'error'
        raise
    finally:
        operation_duration.labels(operation).observe(time.perf_counter() - start)
        operations_total.labels(operation, outcome).inc()


def instrument_operation(operation: str):
    def decorate(function):
        @wraps(function)
        async def wrapped(*args, **kwargs):
            with measure_operation(operation):
                return await function(*args, **kwargs)
        return wrapped
    return decorate
