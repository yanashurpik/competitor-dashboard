# Carousel generation pipeline

Turns a hook line into a finished Instagram carousel. The hook text appears verbatim on slide 1; Claude builds the rest around it. Two phases with a human approval gate in between.

## Flow

```
Phase 1 — POST /api/carousel/generate   {"input": "<hook text>", "sections": [6,3,1]?}
    planning.py      Claude writes the plan: slides, copy, image prompts
         │           (brand guide + style guide + reference photo injected;
         │            optional `sections` locks the body layouts + slide count)
         ▼
    status = awaiting_approval    ← plan attached to the job; UI shows it for editing

Phase 2 — POST /api/carousel/approve/<job_id>   (optionally with an edited plan)
    image_generation.py   Higgsfield generates each slide image
         │
    rendering.py /        Pillow composites text onto the PNGs
    compositing.py        (skipped when CAROUSEL_BARE_IMAGES=1 — browser editor draws text)
         ▼
    carousel_gen/out/<job_id>/slide-NN.png (+ raw variants slide-NN-KK.png)
```

## Categories

`category` in the generate request picks the reference-photo folder and the style guide injected into the planner prompt:

| Category | Reference dir | Style guide |
|---|---|---|
| `product` (default) | `product/` | `IMAGE_STYLE.md` |
| `fashion` | `clothes/` | `GenZ_Streetwear_Campaign_Guide.md` |

## Entrypoints (`carousel_generation/pipelines.py`)

| Function | Endpoint | What it does |
|---|---|---|
| `run_carousel_plan` | `POST /api/carousel/generate` | Hook text → Claude plan → `awaiting_approval` |
| `run_carousel_images` | `POST /api/carousel/approve/<job_id>` | Approved plan → Higgsfield images → composited slides |

## Supporting endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/carousel/job/<job_id>` | Snapshot: plan + slide files + saved edits (restores UI after reload) |
| `POST /api/carousel/job/<job_id>/edits` | Persist per-slide browser-editor edits to `edits.json` |
| `GET /api/carousel/latest` | Most recently completed job id |
| `GET /carousel-output/<job_id>/<filename>` | Serve slide PNGs |

## Prompts used

| Prompt | When |
|---|---|
| `prompts/carousel_plan_system.md` | System prompt: brand guide + brand style + image style injected |
| `prompts/carousel_content_idea.md` | Carries the user's hook text (goes on slide 1 verbatim) |
| `prompts/carousel_reference_photo.md` | Attaches the product/clothing reference photo |

## Env vars

| Var | Default | Purpose |
|---|---|---|
| `CAROUSEL_PLANNER_MODEL` | falls back to `ANALYSIS_MODEL` | Claude model that writes the plan |
| `CAROUSEL_PLANNER_MAX_TOKENS` | `8000` | Plan response cap |
| `HIGGSFIELD_MODEL` | `gpt_image_2` | Text-to-image (no reference photo) |
| `HIGGSFIELD_BODY_MODEL` | `gpt_image_2` | Image-to-image (product reference passed) |
| `HIGGSFIELD_QUALITY` / `HIGGSFIELD_RESOLUTION` | `low` / `1k` | Image quality settings |
| `HIGGSFIELD_TIMEOUT_S` | `300` | Per-image generation timeout |
| `CAROUSEL_BARE_IMAGES` | `1` | `1` = save raw images only (browser draws text); `0` = bake text into PNGs |

## Testing

```bash
# Phase 1 — plan from a hook (the text lands on slide 1 verbatim)
curl -s -X POST http://localhost:5555/api/carousel/generate \
  -H "Content-Type: application/json" \
  -d '{"input": "5 mistakes brands make with AI product video", "category": "product"}'
# → {"job_id": "a1b2c3d4"}

# Phase 1 — lock the body sections (7 slides: hook + 5 body + CTA)
curl -s -X POST http://localhost:5555/api/carousel/generate \
  -H "Content-Type: application/json" \
  -d '{"input": "Nana banana for ecommerce", "category": "product", "sections": [6, 3, 1, 5, 7]}'

# Poll until status = awaiting_approval (plan is in the payload)
curl -s http://localhost:5555/api/job/a1b2c3d4 | python3 -m json.tool

# Phase 2 — approve as-is
curl -s -X POST http://localhost:5555/api/carousel/approve/a1b2c3d4

# Phase 2 — approve with an edited plan
curl -s -X POST http://localhost:5555/api/carousel/approve/a1b2c3d4 \
  -H "Content-Type: application/json" \
  -d '{"plan": {"slides": [{"headline": "Edited slide 1", "image_prompt": "..."}]}}'

# Poll again until completed, then fetch the snapshot
curl -s http://localhost:5555/api/carousel/job/a1b2c3d4 | python3 -m json.tool

# Restore the last finished carousel (e.g. after a restart)
curl -s http://localhost:5555/api/carousel/latest

# Download a slide
curl -s -o slide.png http://localhost:5555/carousel-output/a1b2c3d4/slide-01.png

# Error cases
curl -s -X POST http://localhost:5555/api/carousel/generate -H "Content-Type: application/json" -d '{}'          # 400 missing input
curl -s -X POST http://localhost:5555/api/carousel/approve/zzz                                                    # 400 bad job id
curl -s -X POST http://localhost:5555/api/carousel/approve/deadbeef                                               # 404 unknown job
# approving a job that is not awaiting_approval → 409
```
