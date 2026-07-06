---
name: framegen-setup
description: Full technical setup of the dashboard — API keys (Anthropic, Apify, Zernio, optionally Notion), Postgres database (Supabase free tier preferred, local Homebrew fallback), Python dependencies, schema init, the buyer's carousel template description (CAROUSEL_TEMPLATE.md + the four synced template files), first competitor scrape, dashboard server running. Trigger when the user needs to install the dashboard, rotate keys, set up the database, change their carousel slide templates, or get the app running for the first time. Owns the .env file, the Postgres connection, the carousel template catalog, and the first end-to-end run.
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
| `ANTHROPIC_API_KEY` | https://console.anthropic.com/settings/keys | Claude writes the briefs, carousels, and captions |
| `APIFY_TOKEN` | https://console.apify.com/account/integrations | Scrapes Instagram posts from competitors |
| `ZERNIO` | https://zernio.com — create account → API Keys | Posts and schedules content to their connected Instagram account via the Scheduler tab |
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
ZERNIO=<from step 2>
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

### Step 5 — Connect Instagram account in Zernio

The Scheduler tab posts directly to the user's Instagram account via Zernio. They need to connect their account in the Zernio dashboard before the Scheduler will work.

1. Open https://zernio.com in their browser
2. Tell them: "Go to Accounts → Connect Account → select Instagram. You'll log in with your Instagram credentials. Zernio connects as a publishing tool — it doesn't read your DMs or followers."
3. Once connected, the account name will appear in the Scheduler tab's account dropdown automatically.

If the user doesn't want to set up posting right now, they can skip this step and come back later — the other four tabs (Intelligence, Carousel Generator, Planner, Hook Bank) work without Zernio.

### Step 6 — Seed competitor list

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

### Step 7 — Carousel template description

The Carousel Generator renders finished slides from a section-template catalog. It ships with FrameGen's 9-section product template (Cover, Refine, Full Image, Store Images, Turn Any Image, Consistent Shoots, Ad Campaigns, Scale, CTA). That catalog is FrameGen's story — the buyer needs their own, or their carousels will pitch someone else's product.

**Ask the user to provide a template description for carousel creation.** Collect it with AskUserQuestion / conversation, one part at a time:

1. **Overall**: aspect stays 4:5 (1080×1350) unless they insist otherwise. Their CTA line for the last slide (e.g. `Comment PRICING`) and their Instagram handle for the corner mark.
2. **Body sections** (3–7 of them). For each section:
   - a short name (this appears in the Templates dropdown)
   - how many image slots (1–5) and the layout (full-bleed / side-by-side / 1 large + N small / 2×2 grid)
   - what the section is FOR — the one point it makes in their sales story (e.g. "before/after proof", "product range", "how it's made")
   - text placement (caption bar below / overlay on lower third)
3. **Cover and CTA** are always locked in as first and last — describe their look only (full-bleed image + headline is the default).

If the user has no strong opinion, offer the default: keep FrameGen's section layouts but rename the sections to fit their business and re-skin with their BRAND_STYLE.md colors, fonts, and CTA. That is a fine day-one answer — layouts are proven, the story becomes theirs.

**Write the description to `CAROUSEL_TEMPLATE.md`** at the project root (sections in order, with name / slots / layout / purpose / text placement per section). This file is the source of truth for later edits.

**Then adapt the code — these four places must stay in sync** (same section names, same order, same image-slot counts):

| Place | What to change |
|-------|----------------|
| `static/framegen_template.json` | the `sections` array (one escaped-HTML `<section>` per template section, `data-label` = "NN Name") and `styles` (their fonts/colors). Single-line minified JSON — edit via Python string ops, then `json.load` to validate. |
| `carousel_generation/planning.py` | the `BODY_SECTION_NAMES` dict (index → "Name (N images)") |
| `prompts/carousel_plan_system.md` | the `SECTION N` catalog block — name, slot count, layout, and what the section communicates |
| `templates/index.html` | the Templates dropdown `.sec-dd-item` rows (name + "N img") and the locked Cover/CTA rows |

Also check `static/app.js` around the "Template section slot counts — must match" comment and update the slot-count map there.

Verify: `python3 -c "import json; json.load(open('static/framegen_template.json'))"`, `node --check static/app.js`, then generate one test carousel in Step 8 and confirm the plan uses their section names.

### Step 8 — Start the dev server and run first analysis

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

### Step 9 — Confirm and hand off

When the first run completes, verify:
- `/api/dashboard` returns a `weekly_brief` with their brand's voice in the TLDR (not FrameGen's voice — if it's still FrameGen-flavored, the BRAND.md was not updated and you should go back to framegen-brand).
- The **Planner** tab loads and shows an empty calendar.
- The **Carousel Generator** tab opens, the input field is visible, and the Templates dropdown lists THEIR section names from Step 7 (not Refine/Store Images/Scale — if those still show, the four template places were not kept in sync).
- The **Hook Bank** tab loads (it will be empty until they save their first hook).
- The **Scheduler** tab loads. If Zernio was connected in step 5, their Instagram account name appears in the account dropdown.

End the session by listing the buyer's next steps:
- **Each week**: click Generate Brief on Friday for the weekly competitive read
- **When you find a viral hook**: save it to Hook Bank from the hook list, or use the /hooks skill to save hooks from reels
- **When you want a carousel**: paste any Instagram link or idea into Carousel Generator
- **To plan your week**: add post ideas in the Planner by date
- **To publish**: write or generate a caption in the Scheduler tab, pick your account, and schedule or post now
- **To change voice or style**: re-run the `framegen-brand` skill

## Failure modes you must handle gracefully

- **DB connection refused** → check DATABASE_URL formatting, check Supabase project status, check pooler vs direct connection. Try direct (port 5432 host) before falling back to pooler.
- **Anthropic 401** → key was copied with a trailing space; strip and rewrite .env
- **Apify timeout / quota** → free tier has limits. Surface the actual Apify error and link to their dashboard.
- **`pip install psycopg2-binary` fails on Apple Silicon** → switch to `psycopg2` (source build) and ensure `brew install libpq` was done.
- **Port 5555 in use** → set `PORT=5556` in .env and re-launch.
- **Scheduler shows no accounts** → Zernio account not connected yet, or ZERNIO key is wrong. Check the key in .env first, then re-verify the Zernio account connection.
- **Zernio upload error "4 MB limit"** → video is too large. Tell the user to compress with HandBrake or iMovie → Share → File at lower quality before uploading.

## Tone

Same as framegen-onboard: direct, no hype, run commands for them, surface real errors.
