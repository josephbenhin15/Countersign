# Countersign — Phase 8: Observability & Reliability

Phase 8 adds operational visibility to the existing Countersign API.

## New capabilities
- Prometheus metrics at `/metrics` (hidden from Swagger schema).
- Request count, response status, request duration, and in-progress request metrics.
- `X-Request-ID` correlation header; callers may supply their own ID.
- JSON structured request logs without logging request bodies.
- `/health/live` for process liveness.
- `/health/ready` for PostgreSQL and Redis readiness.
- Prometheus service scraping the API every 15 seconds.

## Run
```bash
docker compose up --build
```

## Verify
- Swagger: http://127.0.0.1:8000/docs
- Liveness: http://127.0.0.1:8000/health/live
- Readiness: http://127.0.0.1:8000/health/ready
- Existing combined health: http://127.0.0.1:8000/health
- Metrics: http://127.0.0.1:8000/metrics
- Prometheus UI: http://127.0.0.1:9090

In Prometheus, try:
- `countersign_http_requests_total`
- `countersign_http_request_duration_seconds_bucket`
- `countersign_http_requests_in_progress`

## Request correlation
Send an `X-Request-ID` header with an API request. The same value is returned in the response and included in the structured request log. If omitted, the API generates a UUID.

## Reliability notes
- Liveness checks only whether the API process responds.
- Readiness checks the database and Redis dependencies.
- Metrics use route templates where available to limit transaction-ID label cardinality.
- Do not expose Prometheus publicly without network restrictions and authentication at the infrastructure layer.

This remains a development/portfolio deployment, not a production banking service. Secrets, authentication, TLS, deployment hardening, and real provider integrations require separate work.
