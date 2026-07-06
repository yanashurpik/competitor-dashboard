# Competitor Intelligence Dashboard

Your own weekly competitive brief — scrapes the Instagram accounts you care about, sends posts to Claude for visual analysis, writes a brief in your brand voice, and turns any link or idea into finished content. Ships with five tabs: Intelligence, Carousel Generator, Content Planner, Hook Bank, and Scheduler.

This dashboard ships with **FrameGen Studio** as the default brand so the demo works out of the box. Run the onboarding skill once and every output — voice, palette, fonts, handle, captions — becomes yours.

---

## Table of contents

- [Install in 5 minutes](#install-in-5-minutes-no-terminal-needed)
- [Tabs](#tabs)
  - [Intelligence](#1-intelligence)
  - [Carousel Generator](#2-carousel-generator)
  - [Content Planner](#3-content-planner)
  - [Hook Bank](#4-hook-bank)
  - [Scheduler](#5-scheduler)
- [Re-running pieces later](#re-running-pieces-later)
- [What's under the hood](#whats-under-the-hood)
- [Environment variables](#environment-variables)
- [Manual setup (for developers)](#manual-setup-for-developers)
- [Database](#database)
- [Documentation](#documentation)

---

## Install in 5 minutes (no terminal needed)

You need three things on your computer:

1. **Claude Code** — free, from https://claude.ai/code
2. **Git** — comes pre-installed on macOS; on Windows install from https://git-scm.com
3. **A Claude.ai account** — same one you log into Claude Code with

Then, in Claude Code, paste this one line and hit enter:

```
Clone https://github.com/yanashurpik/competitor-dashboard, cd into it, then run the framegen-onboard skill to set up the dashboard for my brand.
```

Claude will:

- Clone the project to your computer
- Ask you about your brand — name, voice, colors, fonts, what you sell, who you're talking to
- Walk you through getting free API keys (Anthropic + Apify)
- Set up a free PostgreSQL database (Supabase, 500 MB free tier)
- Install the Python dependencies
- Pull your first batch of competitors' posts
- Open the dashboard at http://localhost:5555

Total time: about 15 minutes of conversation. You don't run any commands. You just answer questions.

---

## Tabs

### 1. Intelligence

**What it does:** Scrapes your competitor Instagram accounts with Apify, sends every post to Claude Sonnet for visual analysis, and assembles a weekly brief in your brand voice. Also surfaces a competitor-by-competitor breakdown — post frequency, hook patterns, content mix, trending tools.

**How to use it:**

| Button | What happens |
|---|---|
| **Analyze Competitors** | Scrapes posts + runs Claude vision analysis on each one. Takes 2–5 min depending on how many accounts you track. |
| **Generate Brief** | Writes the weekly brief from the already-analyzed posts. Fast (30 sec). Run after Analyze Competitors. |

A progress bar tracks both jobs in real time. The brief appears below the topbar and includes:
- **TL;DR** — one paragraph summary of the week
- **Competitor breakdown** — click any handle in the left sidebar to drill into that account's post table, hook analysis, and content mix
- **Carousel ideas** — 4 ready-to-execute ideas generated in your brand voice, each with a hook, angle, and format

**What gets saved:** Every run saves to PostgreSQL — competitor posts, hook extractions, visual analyses, and the brief itself. The dashboard always loads the latest run on open.

**API used:** `POST /api/run` (full: scrape + analyze + brief) · `POST /api/run/analysis` (analyze only) · `POST /api/run/brief` (brief only)

---

### 2. Carousel Generator

**What it does:** Takes any Instagram post URL or a plain-text idea and turns it into a finished, on-brand carousel — Claude writes the slide copy in your voice, Higgsfield generates matching AI images, and the app renders complete slide PNGs you can download.

**Two category modes:**

| Mode | Image folder used | Style guide injected |
|---|---|---|
| **Product** | `/product/` | Gen Z Beauty Campaign Guide |
| **Fashion** | `/clothes/` | Gen Z Streetwear Campaign Guide |

**How to use it:**

1. Choose **Product** or **Fashion** with the pill toggle at the top of the view.
2. Optionally pick the body slide layouts (template sections) — hook and CTA slides are always included, so 5 picked sections = a 7-slide carousel. Leave empty and Claude decides.
3. Write your hook in the text box — it appears on slide 1 word for word. Click **Generate plan** — Claude builds the slide-by-slide copy around it. Takes ~20 sec.
4. Review the plan. Each slide shows the copy Claude will use. Edit inline if needed.
5. Click **Approve & generate images** — Higgsfield renders one image per slide against your reference photos. Takes 1–3 min.
6. Download finished slides as PNGs.

**What the plan step does:** Claude reads your `BRAND.md`, `BRAND_STYLE.md`, and the relevant campaign guide, then writes structured JSON describing each slide (headline, body copy, CTA, image prompt). This is the step where you catch anything off before committing image generation credits.

**Image references:** Drop your own product or clothing photos into `/product/` and `/clothes/`. The generator picks them as style anchors for Higgsfield. More photos = more consistent results.

**API used:** `POST /api/carousel/generate` (plan) · `POST /api/carousel/approve/<job_id>` (images)

---

### 3. Content Planner

**What it does:** A monthly calendar for scheduling post ideas. Color-coded by format so you can see your content mix at a glance.

**Format colors:**

| Color | Format |
|---|---|
| Orange | Reel |
| Green | Carousel |
| Pink | Story |
| Blue | Static post |

**How to use it:**

- **Click any date cell** to add a new idea for that day.
- **Click an existing chip** on the calendar to edit or delete that idea.
- **New idea button** (top right) opens a blank modal.

**Each idea has:**
- **Idea** — the post concept (e.g. "3 budget lenses that punch above their price")
- **Date** — which day to post
- **Format** — Reel, Carousel, Story, or Static post
- **Notes** — optional: hook draft, reference links, slide breakdown

Ideas are saved to PostgreSQL. If you had ideas saved in `localStorage` from an earlier version of the app, they migrate automatically on first load.

**Navigation:** Use the `‹` / `›` arrows to move between months. **Today** snaps back to the current month.

**API used:** `GET /api/planner/ideas` · `POST /api/planner/ideas` · `PUT /api/planner/ideas/<id>` · `DELETE /api/planner/ideas/<id>`

---

### 4. Hook Bank

**What it does:** A searchable library of viral hooks you've collected. Every hook you save gets automatically templatized by Claude into a fill-in-the-blank pattern so you can filter by formula and steal the structure, not the words.

**How to save a hook:**

1. Click **Save a hook** header to expand the form (click again to collapse).
2. Fill in any combination of:
   - **Instagram URL** — source reel link (optional but useful for attribution)
   - **Creator** — @handle of who made it
   - **View count** — so you can sort by what actually performed
   - **Niche** — e.g. "AI video", "beauty", "fitness"
3. Paste the **Hook text** — the exact opening lines as spoken (not paraphrased).
4. Click **Generate template** to preview the pattern Claude identifies before saving. You'll see something like `Stop doing X` · `Contrarian` appear below.
5. Click **Save to bank** to commit. Claude re-templatizes on save as well — no need to preview first if you don't care about checking it.

**Template patterns Claude identifies:**

| Pattern | Type |
|---|---|
| Stop doing X | Contrarian |
| NUMBER things I wish I knew about X | List |
| They are lying about X | Conspiracy |
| Nobody talks about X | Revelation |
| Why X is ruining your Y | Revelation |
| I made X with just Y | Proof |
| POV: you finally discovered X | Identity |
| If you're doing X, stop | Callout |
| What if X was actually Y | Curiosity Gap |
| The X nobody tells you about | Curiosity Gap |
| Are you doing X wrong? | Question |
| I made NUMBER from X | Stat |
| The truth about X | Revelation |
| I tried X for NUMBER days and... | Proof |

If Claude is unavailable or times out, a rule-based fallback runs automatically — you always get a template.

**Filtering and sorting:** Use the dropdowns above the grid to filter by niche, hook type, or sort by most views / most recent.

**Use this button:** Copies the hook text to your clipboard instantly. Intended for dropping into the Scheduler or your script doc.

**API used:** `GET /api/hook-bank` · `POST /api/hook-bank` · `POST /api/hook-bank/preview-template` · `DELETE /api/hook-bank/<id>`

---

### 5. Scheduler

**What it does:** Composes Instagram posts with a Claude-generated caption, attaches a creative (image or video), and sends them to Zernio to schedule or publish immediately. A queue below the compose form shows all upcoming and posted content.

**Setup required:** Add your Zernio API key to `.env`:

```
ZERNIO=sk_your_key_here
```

Get your key at zernio.com/dashboard/api-keys. Rotate it there if it ever leaks.

**How to compose a post:**

1. **Hook** — paste the hook text or click **Pick from Hook Bank** to pull one you've already saved.
2. **Angle** — what specific insight or story this post will deliver (1–2 sentences).
3. **CTA** — choose from: Follow for more · Save this · Comment below · Link in bio · Share this · Tag someone.
4. Click **Generate caption** — Claude writes the full caption using your hook exactly as written, expands the angle with 3–5 sentences of real insight, adds the CTA, and appends 4–5 hashtags.
5. **Creative (optional)** — drag and drop an image or video onto the dropzone, or click to browse. The file uploads to Zernio immediately while you finish editing the caption. Supported: JPG, PNG, GIF, MP4, MOV, WebM.
6. **Instagram account** — select which connected account to post from. All accounts linked to your Zernio workspace appear here.
7. **Schedule for** — pick a date and time, then click **Schedule post**. Or click **Post now** to publish immediately.

**Caption structure Claude follows:**
1. Hook — copied exactly, no changes
2. 3–5 short insight sentences expanding the angle
3. Blank line
4. CTA sentence
5. Blank line
6. 4–5 hashtags (only at the very end, never in the body)

**Queue:** All scheduled and published posts appear below the compose form with status badges. Click the trash icon to remove a post from the queue (this deletes the local record; cancel the Zernio post separately if needed).

**API used:** `GET /api/scheduler/accounts` · `POST /api/scheduler/caption` · `POST /api/scheduler/media` · `POST /api/scheduler/posts` · `GET /api/scheduler/posts` · `DELETE /api/scheduler/posts/<id>`

---

## Re-running pieces later

In Claude Code, anytime:

| You want to… | Say this |
|---|---|
| Change your brand voice or palette | `Run the framegen-brand skill` |
| Rotate an API key, move to a new computer | `Run the framegen-setup skill` |
| Start over from scratch | `Run the framegen-onboard skill` |

---

## What's under the hood

| Layer | Tech |
|---|---|
| Backend | Python 3.13 · Flask |
| AI — analysis & briefs | Claude Sonnet 4.6 |
| AI — captions & templatization | Claude Haiku 4.5 |
| AI — carousel images | Higgsfield |
| Scraping | Apify `apify~instagram-scraper` |
| Posting | Zernio API (`POST /posts`, `POST /media/upload`) |
| Database | PostgreSQL (Supabase or local) |
| Frontend | Vanilla JS · Chart.js |

**Project layout:**

| Package | What lives there |
|---|---|
| `app.py` | Flask app factory, `.env` loading, request logging |
| `routes/` | One blueprint per domain: pages, planner, dashboard, analysis jobs, carousel, scheduler, hook bank, docs |
| `intelligence/` | Scrape → analyze → weekly-brief pipelines |
| `carousel_generation/` | Two-phase carousel pipeline (plan → images) |
| `db/` | PostgreSQL access, one module per table group |
| `prompts/` | Every Claude prompt, one `.md` file each (`__KEY__` placeholders) |
| `documentation/` | Per-pipeline developer docs, prompt catalog, testing commands |

Interactive API documentation (Swagger UI) is served at **`/docs`**, with the OpenAPI spec at `/api/openapi.json`.

**Files that define your brand:**

| File | What it controls |
|---|---|
| `brand_config.json` | Dashboard name, handle, topbar taglines |
| `BRAND.md` | Voice, positioning, content pillars, what to never say |
| `BRAND_STYLE.md` | Colors, fonts, photography rules, palette discipline |
| `IMAGE_STYLE.md` | Product carousel image prompting rules (Higgsfield style notes) |
| `GenZ_Streetwear_Campaign_Guide.md` | Fashion carousel image prompting rules |

`BRAND.md` and `BRAND_STYLE.md` are reloaded on every request (no restart needed). `brand_config.json` requires an app restart.

---

## Environment variables

| Variable | Required | What it's for |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | All Claude calls (analysis, briefs, captions, templatization) |
| `APIFY_TOKEN` | Yes | Scraping competitor Instagram posts |
| `DATABASE_URL` | Yes | PostgreSQL connection string |
| `ZERNIO` | For Scheduler | API key for posting to Instagram via Zernio |
| `ANALYSIS_MODEL` | No | Claude model for competitor analysis (default: `claude-sonnet-4-6`) |
| `BRIEF_MODEL` | No | Claude model for writing briefs (default: `claude-sonnet-4-6`) |
| `CAPTION_MODEL` | No | Claude model for captions (default: `claude-haiku-4-5-20251001`) |
| `HOOK_TEMPLATIZE_MODEL` | No | Claude model for Hook Bank template extraction (default: `claude-haiku-4-5-20251001`) |
| `NOTION_TOKEN` | No | Sync competitors list from a Notion database |
| `NOTION_COMPETITORS_DB_ID` | No | Notion DB ID containing your competitor handles |

---

## Manual setup (for developers)

### 1. Clone and install

```bash
git clone https://github.com/yanashurpik/competitor-dashboard
cd competitor-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in the variables above.

### 3. Run

```bash
source .venv/bin/activate
python app.py
```

Open `http://localhost:5555` (API docs at `http://localhost:5555/docs`). All database tables are created automatically on first boot — no migration commands needed.

---

## Database

Tables are created automatically on every start via `db.init_db()`. Adding new columns is handled through the `MIGRATIONS` list in `db/schema.py` — each migration runs once and is idempotent.

**Tables:**

| Table | What's in it |
|---|---|
| `runs` | Each intelligence scrape run |
| `competitors` | Handles you track |
| `posts` | Scraped Instagram posts |
| `competitor_analyses` | Claude's per-post visual analysis |
| `hooks` | Hook extractions from analyzed posts |
| `weekly_briefs` | Generated briefs |
| `carousel_ideas` | Carousel ideas from each brief |
| `tools` | Trending tools mentioned in posts |
| `planner_ideas` | Content calendar entries |
| `hook_bank` | Manually saved hooks with templates |
| `scheduled_posts` | Posts sent to Zernio (queue) |

**Useful queries:**

```sql
-- Latest brief
SELECT brief_date, tldr, competitors_count
FROM weekly_briefs
ORDER BY created_at DESC LIMIT 1;

-- Top hooks from latest run
SELECT h.text, h.hook_type, h.plays, c.handle
FROM hooks h JOIN competitors c ON c.id = h.competitor_id
WHERE h.run_id = (SELECT id FROM runs ORDER BY run_at DESC LIMIT 1)
ORDER BY h.plays DESC NULLS LAST LIMIT 20;

-- All hooks in your hook bank
SELECT hook_text, template, hook_type, niche, view_count, creator_handle
FROM hook_bank
ORDER BY view_count DESC NULLS LAST;

-- Upcoming scheduled posts
SELECT caption, account_label, scheduled_for, status
FROM scheduled_posts
WHERE status = 'scheduled'
ORDER BY scheduled_for ASC;
```

---

## Documentation

Developer docs live in [`documentation/`](documentation/README.md) — one page per pipeline with flow diagrams, the prompts and env vars each uses, and copy-paste curl commands:

- [Intelligence pipeline](documentation/intelligence-pipeline.md) — scrape → analyze → weekly brief
- [Carousel pipeline](documentation/carousel-pipeline.md) — plan → approve → images
- [Scheduler](documentation/scheduler.md) — Zernio media/captions/posts
- [Hook Bank](documentation/hook-bank.md) — template extraction
- [Content Planner](documentation/planner.md) — idea CRUD
- [Prompt catalog](documentation/prompts.md) — every Claude prompt, its placeholders, and its model env var
- [Testing commands](documentation/testing.md) — curl commands for every endpoint

Interactive API docs (Swagger UI) are served by the running app at [`/docs`](http://localhost:5555/docs).

---

## License

Private. Contact for commercial licensing.
