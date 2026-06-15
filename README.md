# Competitor Intelligence Dashboard

Your own weekly competitive brief — scrapes the Instagram accounts you care about, sends the posts to Claude for visual analysis, writes a brief in your brand voice, and turns any post link into a finished carousel in your style.

This dashboard ships with **FrameGen Studio** as the default brand (so the demo works out of the box). Run the onboarding skill once and every output — voice, palette, fonts, handle, captions — becomes yours.

---

## Install in 5 minutes (no terminal needed)

You need three things on your computer:

1. **Claude Code** — free, from https://claude.ai/code
2. **Git** — comes pre-installed on macOS; on Windows install from https://git-scm.com
3. **A Claude.ai account** — same one you log into Claude Code with

Then, in Claude Code, paste this one line and hit enter:

```
Clone https://github.com/yana-shurpik/competitor-dashboard, cd into it, then run the framegen-onboard skill to set up the dashboard for my brand.
```

Claude will:

- Clone the project to your computer
- Ask you about your brand — name, voice, colors, fonts, what you sell, who you're talking to
- Walk you through getting two free API keys (Anthropic + Apify)
- Set up a free database (Supabase, 500 MB free tier)
- Install the Python dependencies
- Pull your first batch of competitors' posts
- Open the dashboard at http://localhost:5555

Total time: about 15 minutes of conversation. You don't run any commands. You just answer questions.

---

## What you get

| Page | What it does |
|---|---|
| **Intelligence** | Weekly brief — what your competitors did this week, where the gaps are, 4 carousel ideas in your voice |
| **Carousel Generator** | Paste any Instagram post link → Claude rewrites it as a carousel in your brand, generates AI images, and renders the finished slides |
| **Content Planner** | Schedule post ideas on a calendar. Color-coded by format (Reel / Carousel / Story / Static) |

Every output reads as **your brand**, not the demo brand, once onboarding finishes.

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
| AI | Claude Sonnet 4.6 (vision + briefs) · Higgsfield (image gen) |
| Scraping | Apify `apify~instagram-scraper` |
| Database | PostgreSQL (Supabase or local) |
| Frontend | Vanilla JS · Chart.js |

Files that define your brand:

- **`brand_config.json`** — name, handle, dashboard taglines
- **`BRAND.md`** — voice, positioning, content pillars
- **`BRAND_STYLE.md`** — colors, fonts, photography rules, palette discipline

All three are rewritten by the `framegen-brand` skill. You can also hand-edit them anytime — Flask reloads BRAND.md and BRAND_STYLE.md on the next request, and brand_config.json on the next app restart.

---

## Manual setup (for developers)

If you want to skip the chat-based onboarding and configure the dashboard by hand:

### 1. Clone and install

```bash
git clone https://github.com/yana-shurpik/competitor-dashboard
cd competitor-dashboard
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in:

| Variable | Where to get it |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `APIFY_TOKEN` | console.apify.com → Account → Integrations |
| `NOTION_TOKEN` *(optional)* | notion.so/my-integrations |
| `NOTION_COMPETITORS_DB_ID` *(optional)* | 32-char ID from your Notion database URL |
| `DATABASE_URL` | Supabase connection string OR `postgresql://<user>@localhost:5432/framegen` |

### 3. Edit brand files

- `brand_config.json` — dashboard title, handle, taglines
- `BRAND.md` — voice and positioning
- `BRAND_STYLE.md` — visual style and palette

### 4. Run

```bash
source .venv/bin/activate
python app.py
```

Open `http://localhost:5555`. Tables are created automatically on first boot.

---

## Database

Tables are created automatically — `runs`, `competitors`, `posts`, `competitor_analyses`, `hooks`, `weekly_briefs`, `carousel_ideas`, `tools`, `planner_ideas`. See `db.py` for the schema.

Browse with pgAdmin or psql:

```sql
-- Latest brief
SELECT brief_date, tldr, competitors_count
FROM weekly_briefs
ORDER BY created_at DESC LIMIT 1;

-- Carousel ideas from latest brief
SELECT title, hook, content_type
FROM carousel_ideas
WHERE brief_id = (SELECT id FROM weekly_briefs ORDER BY created_at DESC LIMIT 1);

-- Top hooks this week
SELECT h.text, h.hook_type, h.plays, c.handle
FROM hooks h JOIN competitors c ON c.id = h.competitor_id
WHERE h.run_id = (SELECT id FROM runs ORDER BY run_at DESC LIMIT 1)
ORDER BY h.plays DESC NULLS LAST LIMIT 20;
```

---

## License

Private. Contact for commercial licensing.
