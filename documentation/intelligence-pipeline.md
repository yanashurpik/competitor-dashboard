# Intelligence pipeline

Scrapes every competitor's Instagram, has Claude analyze their top posts (vision), and writes a weekly brief with carousel ideas and trending tools.

## Flow

```
Notion competitors list
        │
        ▼
scraping.py    Apify instagram-scraper (last 7 days of posts, 45×2s polling)
        │
        ▼
images.py      download top-post thumbnails to briefs/<date>/ (local paths in DB)
        │
        ▼
analysis.py    Claude vision reads up to 12 images across the top 8 posts
        │      → content patterns, hooks, mentioned tools (JSON)
        ▼
db/            posts, analyses, hooks, tools saved per run
        │
        ▼
brief.py       Claude (streaming) writes the weekly brief + 4 carousel ideas
               + trending-tools recommendations, avoiding repeats of past briefs
```

## Entrypoints (`intelligence/pipelines.py`)

| Function | Endpoint | What it does |
|---|---|---|
| `run_full_analysis` | `POST /api/run` | Scrape + analyze all competitors, then generate the brief |
| `run_competitor_analysis_only` | `POST /api/run/analysis` | Scrape + analyze, stop before the brief |
| `run_brief_only` | `POST /api/run/brief` | Brief from the latest run's saved analyses |

All three write progress into `jobs[job_id]` (poll `GET /api/job/<job_id>`).

## Modules

| Module | Responsibility |
|---|---|
| `scraping.py` | Apify REST calls, post parsing (plays, likes, images, sidecar children) |
| `analysis.py` | Per-competitor Claude vision analysis; falls back to `demo_data.py` when APIs are unavailable |
| `brief.py` | Weekly brief generation (streaming), carousel-idea character limits (`CAROUSEL_LIMITS`) |
| `images.py` | Thumbnail downloads + base64 payloads for vision |
| `config.py` | `.env` loading, model env vars, `load_brand_guide()` (BRAND.md) |
| `logging_utils.py` | `intelligence.<stage>` loggers + `JobLogger` (mirrors into job logs) |

## Prompts used

| Prompt | When |
|---|---|
| `prompts/competitor_analysis.md` | Per competitor, with the post images attached |
| `prompts/weekly_brief.md` | Once per brief |
| `prompts/weekly_brief_novelty.md` | Prepended when previous briefs exist (avoid repeating ideas) |

## Env vars

| Var | Default | Purpose |
|---|---|---|
| `APIFY_TOKEN` | — | Instagram scraping |
| `ANTHROPIC_API_KEY` | — | All Claude calls |
| `NOTION_TOKEN`, `NOTION_COMPETITORS_DB_ID` | — | Competitors list |
| `ANALYSIS_MODEL` | `claude-sonnet-4-6` | Vision analysis model |
| `ANALYSIS_MAX_TOKENS` | `2000` | Analysis response cap |
| `BRIEF_MODEL` | `claude-opus-4-7` | Brief-writing model |
| `BRIEF_MAX_TOKENS` | `15000` | Brief response cap |

## Ranking

Post engagement is scored as `plays + likes × 10`; the top posts by that score get thumbnails localized and drive the hook extraction.

## Testing

```bash
# Full pipeline (scrape + analyze + brief) — costs Apify + Anthropic credits
curl -s -X POST http://localhost:5555/api/run
# → {"job_id": "a1b2c3d4"}

# Scrape + analyze only
curl -s -X POST http://localhost:5555/api/run/analysis

# Brief only, from the latest saved analyses (no scraping)
curl -s -X POST http://localhost:5555/api/run/brief

# Poll progress + logs
curl -s http://localhost:5555/api/job/a1b2c3d4

# Watch until done
watch -n 2 "curl -s http://localhost:5555/api/job/a1b2c3d4 | python3 -m json.tool"

# See the result on the dashboard payload
curl -s http://localhost:5555/api/dashboard | python3 -m json.tool | head -50

# Per-competitor report
curl -s http://localhost:5555/api/competitor/<handle>
```
