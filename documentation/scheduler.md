# Scheduler (Zernio)

Schedules or immediately publishes Instagram posts through the [Zernio](https://zernio.com) publishing API, with Claude-written captions and automatic image compression. Routes live in `routes/scheduler.py`.

## Flow

```
1. GET  /api/scheduler/accounts        pick a connected Instagram account
2. POST /api/scheduler/media           upload image/video (≤4 MB after compression)
   or GET /api/scheduler/media/presign R2 presigned PUT for big files (browser uploads directly)
3. POST /api/scheduler/caption         Claude writes an on-brand caption from hook + angle + CTA
4. POST /api/scheduler/posts           send to Zernio (scheduled or publishNow) + save locally
```

## Zernio integration

- Base URL `https://zernio.com/api/v1`, Bearer token from the `ZERNIO` env var.
- Zernio's serverless payload limit is **4 MB**: oversized images are recompressed (downscale to 1920px, JPEG quality 85 → 60 → 50% shrink); oversized videos are rejected with `413` (no server-side video compression).
- Every post is also saved to the local `scheduled_posts` table so the queue survives independently of Zernio.

## Caption generation

`POST /api/scheduler/caption` renders `prompts/scheduler_caption.md` with the brand voice snippet, the chosen CTA sentence, the hook, and the angle. CTA keys: `follow`, `link`, `save`, `comment`, `dm`, `tag`, `share`.

## Env vars

| Var | Default | Purpose |
|---|---|---|
| `ZERNIO` | — | Zernio API key (endpoints return 503 without it) |
| `CAPTION_MODEL` | `claude-haiku-4-5-20251001` | Caption-writing model |
| `CAPTION_MAX_TOKENS` | `600` | Caption response cap |

## Testing

```bash
# List connected Instagram accounts
curl -s http://localhost:5555/api/scheduler/accounts | python3 -m json.tool

# Upload media (image is auto-compressed if over 4 MB)
curl -s -X POST http://localhost:5555/api/scheduler/media \
  -F "file=@/path/to/image.png"
# → {"ok": true, "url": "https://...", "filename": "image.jpg"}

# Presigned R2 upload for large files
curl -s "http://localhost:5555/api/scheduler/media/presign?filename=video.mp4&contentType=video/mp4"
# then: curl -X PUT --upload-file video.mp4 "<uploadUrl>"

# Generate a caption
curl -s -X POST http://localhost:5555/api/scheduler/caption \
  -H "Content-Type: application/json" \
  -d '{"hook_text": "Stop paying for AI video tools you never use", "angle": "Most brands stack 5 subscriptions but only need 2", "cta": "save"}'

# Schedule a post
curl -s -X POST http://localhost:5555/api/scheduler/posts \
  -H "Content-Type: application/json" \
  -d '{
    "caption": "Stop paying for AI video tools you never use...",
    "account_id": "<id from /accounts>",
    "account_label": "@framegen.studio",
    "scheduled_for": "2026-07-10T09:00:00Z",
    "media_url": "https://...",
    "media_filename": "image.jpg"
  }'

# Publish immediately
curl -s -X POST http://localhost:5555/api/scheduler/posts \
  -H "Content-Type: application/json" \
  -d '{"caption": "...", "account_id": "<id>", "publish_now": true}'

# List / delete local queue entries
curl -s http://localhost:5555/api/scheduler/posts
curl -s -X DELETE http://localhost:5555/api/scheduler/posts/1

# Error cases
curl -s -X POST http://localhost:5555/api/scheduler/caption -H "Content-Type: application/json" -d '{}'   # 400
curl -s -X POST http://localhost:5555/api/scheduler/posts -H "Content-Type: application/json" -d '{}'     # 400
# without ZERNIO in .env: /accounts and /media → 503
```
