"""PostgreSQL persistence layer, split by domain.

  connection.py      — get_conn + the db_call decorator (error handling, safe defaults)
  schema.py          — table definitions, migrations, init_db
  runs.py            — scrape/analysis run bookkeeping
  competitors.py     — competitor rows, posts, analyses, hooks, tools
  briefs.py          — weekly briefs + anti-repetition context for Claude
  dashboard.py       — read helpers for the dashboard frontend
  planner.py         — Content Planner ideas CRUD
  scheduled_posts.py — Zernio publishing queue CRUD
  hook_bank.py       — saved viral hooks with facets

Callers keep using `import db` — everything public is re-exported here.
"""

from .briefs import get_previous_briefs_context, get_recent_briefs, save_weekly_brief
from .competitors import (
    save_competitor_analysis,
    save_hooks,
    save_posts,
    save_tools,
    upsert_competitor,
)
from .connection import get_conn
from .dashboard import (
    get_competitor_report,
    get_dashboard_data,
    get_hooks_history,
    get_latest_run_analyses,
)
from .hook_bank import (
    delete_hook_bank_entry,
    get_hook_bank_facets,
    list_hook_bank,
    save_hook_bank_entry,
)
from .planner import (
    ALLOWED_PLANNER_TYPES,
    create_planner_idea,
    delete_planner_idea,
    list_planner_ideas,
    update_planner_idea,
)
from .runs import create_run, update_run
from .schema import MIGRATIONS, SCHEMA, init_db
from .scheduled_posts import (
    delete_scheduled_post,
    list_scheduled_posts,
    save_scheduled_post,
    update_scheduled_post_status,
)

__all__ = [
    "get_conn", "SCHEMA", "MIGRATIONS", "init_db",
    "create_run", "update_run",
    "upsert_competitor", "save_posts", "save_competitor_analysis", "save_hooks", "save_tools",
    "save_weekly_brief", "get_recent_briefs", "get_previous_briefs_context",
    "get_dashboard_data", "get_competitor_report", "get_hooks_history", "get_latest_run_analyses",
    "ALLOWED_PLANNER_TYPES", "list_planner_ideas", "create_planner_idea",
    "update_planner_idea", "delete_planner_idea",
    "save_scheduled_post", "list_scheduled_posts", "delete_scheduled_post",
    "update_scheduled_post_status",
    "save_hook_bank_entry", "list_hook_bank", "delete_hook_bank_entry", "get_hook_bank_facets",
]
