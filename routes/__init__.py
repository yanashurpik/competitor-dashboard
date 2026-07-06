"""Web layer — one blueprint per route domain.

  pages.py        — HTML pages, brief images, Instagram image proxy
  planner.py      — content planner idea CRUD
  dashboard.py    — config check, dashboard data, competitor reports
  analysis.py     — intelligence pipeline job starters + job polling
  carousel.py     — carousel plan/approve/snapshot + slide serving
  scheduler.py    — Zernio media/accounts/captions/posts
  hook_bank.py    — hook library with Claude template extraction
  docs.py         — Swagger UI (/docs) + OpenAPI spec (/api/openapi.json)

Support:
  jobs_store.py   — shared jobs dict + background-thread job starter
  logging_utils.py — per-domain console loggers (app.<domain>)
"""

from . import analysis, carousel, dashboard, docs, hook_bank, pages, planner, scheduler


def register_routes(app) -> None:
    for module in (pages, planner, dashboard, analysis, carousel, scheduler, hook_bank, docs):
        app.register_blueprint(module.bp)
