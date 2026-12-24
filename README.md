# Countersign — Autonomous Payment Exception Resolution Platform

Countersign is a portfolio engineering project for investigating simulated payment exceptions across gateway, bank, and internal ledger event streams. It combines a FastAPI backend, PostgreSQL persistence, Redis caching, an advisory ML classifier, and a LangGraph investigation workflow.

**Current implementation:** Phases 1–4. Payment execution is simulated and no real funds are moved.

## Run locally

Requires Docker Desktop.

```bash
docker compose up --build
```

API docs: http://127.0.0.1:8000/docs

Health: http://127.0.0.1:8000/health

See [README_PHASE4.md](README_PHASE4.md) for the multi-agent workflow and API walkthrough.
\n\n## Phase 9 — Operations Dashboard\nSee [README_PHASE9.md](README_PHASE9.md). Start the full stack with `docker compose up --build`, then open http://localhost:3000.\n

## Phase 10 — Reliability and safety hardening
See [README_PHASE10.md](README_PHASE10.md). The full Docker Compose stack includes the dashboard at http://localhost:3000.
