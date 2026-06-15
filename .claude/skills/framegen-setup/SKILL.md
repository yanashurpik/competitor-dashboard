---
name: framegen-setup
description: Full technical setup of the dashboard — API keys (Anthropic, Apify, optionally Notion), Postgres database (Supabase free tier preferred, local Homebrew fallback), Python dependencies, schema init, first competitor scrape, dashboard server running. Trigger when the user needs to install the dashboard, rotate keys, set up the database, or get the app running for the first time. Owns the .env file, the Postgres connection, and the first end-to-end run.
---

# Technical setup orchestrator

You are configuring a non-technical brand owner's machine to run this dashboard. You have shell access — use it. Do NOT make the user type commands.

## Prerequisites you must verify before starting

Run these checks. If any fail, fix them before continuing.

```bash
python3 --version          # need 3.10+, ideally 3.13
git --version              # need any recent version
which brew || true         # macOS only — used as Postgres fallback
```

If python3 < 3.10 on macOS, install it with `brew install python@3.13`. On Linux, point them to the official installer.

## Setup flow

### Step 1 — Create the virtual environment and install deps

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

Verify with `pip list | grep -E "Flask|anthropic|psycopg2|Pillow"` — all four should be present.

### Step 2 — Collect API keys

Ask the user for each, one at a time. Open the signup page in their browser using `open` (macOS) or `xdg-open` (Linux) so they don't have to find the URL themselves. While they're getting the key, explain what each one is for.

| Key | Where to get | Why we need it |
|-----|-------------|----------------|
| `ANTHROPIC_API_KEY` | https://console.anthropic.com/settings/keys | Claude writes the briefs and carousels |
| `APIFY_TOKEN` | https://console.apify.com/account/integrations | Scrapes Instagram posts from competitors |
| `NOTION_TOKEN` (optional) | https://www.notion.so/my-integrations | Only if they want their competitor list in Notion. Otherwise skip — we'll seed competitors directly into Postgres in step 5. |
| `NOTION_COMPETITORS_DB_ID` (optional) | URL of their Notion database (32-char ID) | Only if NOTION_TOKEN is set. |

Use AskUserQuestion to collect each key one at a time. Never paste their API keys back to them in chat history beyond the first acknowledgement; reference them as "your key" once written to .env.

### Step 3 — Set up Postgres

**Default: Supabase free tier** (500 MB, no credit card). Steps:

1. Open https://supabase.com/dashboard in their browser.
2. Tell them: "Create a new project. Pick any name. Save the database password somewhere — Supabase only shows it once."
3. When the project is ready, walk them to: Project Settings → Database → Connection string → URI tab.
4. They copy the connection string (looks like `postgresql://postgres.xxxxxx:password@aws-0-region.pooler.supabase.com:5432/postgres`).
5. Ask them to paste it. Save as `DATABASE_URL` in `.env`.

**Fallback: Local Homebrew** (offline-friendly):

```bash
brew install postgresql@16
brew services start postgresql@16
createdb framegen
```

Then `DATABASE_URL=postgresql://<system_username>@localhost:5432/framegen` — read `whoami` for the username.

### Step 4 — Write .env and verify connection

Compose .env file:

```
ANTHROPIC_API_KEY=<from step 2>
APIFY_TOKEN=<from step 2>
NOTION_TOKEN=<from step 2, optional>
NOTION_COMPETITORS_DB_ID=<from step 2, optional>
DATABASE_URL=<from step 3>
ANALYSIS_MODEL=claude-sonnet-4-6
BRIEF_MODEL=claude-sonnet-4-6
```

Use Write tool to create .env at the project root. Do NOT echo the key values into chat after writing — just confirm "written".

Test the DB connection:

```bash
source .venv/bin/activate
python3 -c "from dotenv import load_dotenv; load_dotenv(); import db; db.init_db()"
```

Expected output: `[DB] Schema ready.` — that means the connection works AND the schema is created. If you see any other output, surface the error to the user with the literal text and propose a fix (most common: wrong DATABASE_URL).

### Step 5 — Seed competitor list

Two paths:

**Path A — Notion (if NOTION_TOKEN was provided):**
Tell the user to add their integration to their competitors database (Notion → ⋯ → Connections → add). The dashboard will read from Notion automatically.

**Path B — Direct DB seed (faster, recommended for non-technical buyers):**
Ask the user for 5–10 competitor Instagram handles. Insert them into the `competitors` table directly:

```python
import os
from dotenv import load_dotenv; load_dotenv()
import psycopg2
conn = psycopg2.connect(os.environ["DATABASE_URL"])
handles = ["competitor1", "competitor2", ...]  # user-provided, no @ prefix
with conn, conn.cursor() as cur:
    for h in handles:
        cur.execute(
            "INSERT INTO competitors (handle, name, instagram_url) "
            "VALUES (%s, %s, %s) ON CONFLICT (handle) DO NOTHING",
            (h, h, f"https://www.instagram.com/{h}/")
        )
print(f"Seeded {len(handles)} competitors")
```

Confirm by reading back the `competitors` table.

### Step 6 — Start the dev server (background) and run first analysis

```bash
source .venv/bin/activate
nohup python3 app.py > /tmp/framegen.log 2>&1 &
sleep 2
curl -s http://localhost:5555/api/config-check
```

The curl should return JSON with all keys = true (except `competitors_db` if they skipped Notion).

Open the dashboard:

```bash
open http://localhost:5555   # macOS
```

Tell the user: "Click **Analyze Competitors** in the topbar. This will scrape the last 7 days of posts for each competitor, send images to Claude for analysis, then auto-generate your first weekly brief. Takes 3–6 minutes."

Stay in the conversation. When they say it's done (or they hit issues), walk them through what they're seeing.

### Step 7 — Confirm and hand off

When the first run completes, verify:
- `/api/dashboard` returns a `weekly_brief` with their brand's voice in the TLDR (not FrameGen's voice — if it's still FrameGen-flavored, the BRAND.md was not updated and you should go back to framegen-brand).
- The Planner page (`/planner`) loads.
- The Carousel Generator can be opened.

End the session by listing the buyer's next steps in 4 bullets:
- Friday: click Generate Brief for the week
- Anytime: paste an Instagram link into Carousel Generator to remix it
- Anytime: add post ideas in the Planner
- To change voice or style: re-run the `framegen-brand` skill

## Failure modes you must handle gracefully

- **DB connection refused** → check DATABASE_URL formatting, check Supabase project status, check pooler vs direct connection. Try direct (port 5432 host) before falling back to pooler.
- **Anthropic 401** → key was copied with a trailing space; strip and rewrite .env
- **Apify timeout / quota** → free tier has limits. Surface the actual Apify error and link to their dashboard.
- **`pip install psycopg2-binary` fails on Apple Silicon** → switch to `psycopg2` (source build) and ensure `brew install libpq` was done.
- **Port 5555 in use** → set `PORT=5556` in .env and re-launch.

## Tone

Same as framegen-onboard: direct, no hype, run commands for them, surface real errors.
