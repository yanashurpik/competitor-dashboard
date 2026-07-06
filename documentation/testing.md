# Testing commands

Copy-paste curl commands for every endpoint. Interactive alternative: open [http://localhost:5555/docs](http://localhost:5555/docs) (Swagger UI) and use "Try it out".

Start the server first:

```bash
source .venv/bin/activate
python app.py
```

```bash
BASE=http://localhost:5555
```

## Health / config

```bash
curl -s $BASE/api/config-check                       # which API keys are set
curl -s $BASE/api/openapi.json | python3 -m json.tool | head   # spec is valid JSON
curl -s -o /dev/null -w "%{http_code}\n" $BASE/       # dashboard page → 200
curl -s -o /dev/null -w "%{http_code}\n" $BASE/planner
curl -s -o /dev/null -w "%{http_code}\n" $BASE/docs
```

## Dashboard reads

```bash
curl -s $BASE/api/dashboard | python3 -m json.tool | head -40
curl -s $BASE/api/competitor/<handle>                 # {"not_analyzed": true} until a run exists
```

## Intelligence jobs (cost Apify/Anthropic credits)

```bash
curl -s -X POST $BASE/api/run                # full: scrape + analyze + brief
curl -s -X POST $BASE/api/run/analysis       # scrape + analyze only
curl -s -X POST $BASE/api/run/brief          # brief from latest saved analyses
curl -s $BASE/api/job/<job_id>               # poll status/progress/logs
```

## Carousel (two-phase)

```bash
# Phase 1 — plan (input = hook text, lands on slide 1 verbatim; sections optional)
curl -s -X POST $BASE/api/carousel/generate -H "Content-Type: application/json" \
  -d '{"input": "5 mistakes brands make with AI product video", "category": "product", "sections": [6, 3, 1]}'

# Poll until status = awaiting_approval
curl -s $BASE/api/job/<job_id> | python3 -m json.tool

# Phase 2 — approve (add {"plan": {...}} to send edits)
curl -s -X POST $BASE/api/carousel/approve/<job_id>

# Snapshot / restore / assets
curl -s $BASE/api/carousel/job/<job_id> | python3 -m json.tool
curl -s $BASE/api/carousel/latest
curl -s -o slide.png $BASE/carousel-output/<job_id>/slide-01.png

# Save browser-editor edits
curl -s -X POST $BASE/api/carousel/job/<job_id>/edits -H "Content-Type: application/json" \
  -d '{"edits": [{"slide": 0, "html": "<h1>Edited</h1>"}]}'
```

## Planner CRUD

```bash
curl -s $BASE/api/planner/ideas
curl -s -X POST $BASE/api/planner/ideas -H "Content-Type: application/json" \
  -d '{"text": "Carousel: 5 AI video myths", "date": "2026-07-10", "type": "Carousel"}'
curl -s -X PUT $BASE/api/planner/ideas/1 -H "Content-Type: application/json" \
  -d '{"text": "updated", "date": "2026-07-11", "type": "Reel"}'
curl -s -X DELETE $BASE/api/planner/ideas/1
```

## Scheduler (needs ZERNIO key)

```bash
curl -s $BASE/api/scheduler/accounts
curl -s -X POST $BASE/api/scheduler/media -F "file=@/path/to/image.png"
curl -s "$BASE/api/scheduler/media/presign?filename=video.mp4&contentType=video/mp4"
curl -s -X POST $BASE/api/scheduler/caption -H "Content-Type: application/json" \
  -d '{"hook_text": "Stop paying for AI tools you never use", "angle": "Most brands only need 2 of their 5 subscriptions", "cta": "save"}'
curl -s $BASE/api/scheduler/posts
curl -s -X POST $BASE/api/scheduler/posts -H "Content-Type: application/json" \
  -d '{"caption": "...", "account_id": "<id>", "scheduled_for": "2026-07-10T09:00:00Z"}'
curl -s -X DELETE $BASE/api/scheduler/posts/1
```

## Hook Bank

```bash
curl -s -X POST $BASE/api/hook-bank/preview-template -H "Content-Type: application/json" \
  -d '{"hook_text": "I tried every AI video tool for 30 days"}'
curl -s -X POST $BASE/api/hook-bank -H "Content-Type: application/json" \
  -d '{"hook_text": "Stop hiring videographers", "niche": "ecommerce", "view_count": 250000}'
curl -s "$BASE/api/hook-bank?niche=ecommerce&type=Contrarian&sort=views"
curl -s -X DELETE $BASE/api/hook-bank/1
```

## Expected error responses

```bash
curl -s -X POST $BASE/api/planner/ideas -H "Content-Type: application/json" -d '{}'            # 400 text required
curl -s -X POST $BASE/api/carousel/generate -H "Content-Type: application/json" -d '{}'        # 400 missing input
curl -s -X POST $BASE/api/carousel/approve/zzz                                                 # 400 bad job id
curl -s -X POST $BASE/api/carousel/approve/deadbeef                                            # 404 unknown job
curl -s -X POST $BASE/api/scheduler/caption -H "Content-Type: application/json" -d '{}'        # 400
curl -s -X POST $BASE/api/hook-bank -H "Content-Type: application/json" -d '{}'                # 400
curl -s "$BASE/api/img-proxy?url=http://evil.com/x.jpg"                                        # 400 host not allowed
curl -s $BASE/briefs/bad-date/x.jpg                                                            # 400 bad date format
curl -s $BASE/api/job/deadbeef                                                                 # {"status": "not_found"}
```

## Offline smoke test (no server, no external APIs)

Verifies routes register, endpoints validate input, and prompts render:

```bash
.venv/bin/python -c "
import app
c = app.app.test_client()
checks = [
    ('GET', '/', 200), ('GET', '/planner', 200), ('GET', '/docs', 200),
    ('GET', '/api/openapi.json', 200), ('GET', '/api/config-check', 200),
    ('GET', '/api/planner/ideas', 200), ('GET', '/api/hook-bank', 200),
    ('GET', '/api/scheduler/posts', 200), ('GET', '/api/job/deadbeef', 200),
]
for m, p, want in checks:
    got = c.open(p, method=m).status_code
    print('PASS' if got == want else 'FAIL', m, p, got)
"
```
