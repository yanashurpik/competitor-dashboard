# Documentation

Developer docs for the FrameGen Studio competitor dashboard. Each pipeline has its own page describing the flow, the modules involved, the Claude prompts it uses, the env vars that configure it, and curl commands to test it.

| Doc | What it covers |
|---|---|
| [intelligence-pipeline.md](intelligence-pipeline.md) | Scrape competitors → Claude analysis → weekly brief |
| [carousel-pipeline.md](carousel-pipeline.md) | Two-phase carousel generation: plan → approve → images |
| [scheduler.md](scheduler.md) | Post scheduling via Zernio: media, accounts, captions, posts |
| [hook-bank.md](hook-bank.md) | Hook library with Claude template extraction |
| [planner.md](planner.md) | Content planner idea CRUD |
| [prompts.md](prompts.md) | Catalog of every Claude prompt in `prompts/` |
| [testing.md](testing.md) | Copy-paste curl commands for every endpoint |

## Quick orientation

- **App entry**: `app.py` — Flask app factory, `.env` loading, request logging.
- **Endpoints**: `routes/` — one blueprint per domain. Interactive Swagger UI at [`/docs`](http://localhost:5555/docs), OpenAPI spec at `/api/openapi.json`.
- **Pipelines**: `intelligence/` and `carousel_generation/` — background jobs started by the API, reporting progress into a shared `jobs` dict (`routes/jobs_store.py`).
- **Database**: `db/` — PostgreSQL, one module per table group, schema auto-created on boot.
- **Prompts**: `prompts/` — one `.md` file per Claude prompt, `__KEY__` placeholders.

## The job model

Long-running work is asynchronous. Job-starting endpoints return `{"job_id": "<8-char hex>"}` immediately and run the pipeline in a daemon thread. Poll:

```bash
curl -s http://localhost:5555/api/job/<job_id>
```

Response shape:

```json
{"status": "running|awaiting_approval|completed|error", "progress": 0-100, "message": "...", "logs": ["[HH:MM:SS] [stage] ..."]}
```

Jobs live in memory only — restarting the server forgets running jobs (carousel output on disk survives and can be restored via `GET /api/carousel/latest`).
