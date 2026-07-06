# Hook Bank

A library of viral hooks. When a hook is saved, Claude extracts its reusable fill-in-the-blank **template** (e.g. "NUMBER things I wish I knew about X") and its **hook type** (Contrarian, List, Proof, …). Routes live in `routes/hook_bank.py`, storage in `db/hook_bank.py`.

## Templatization

1. `prompts/hook_templatize.md` is sent to Claude (12s timeout, `HOOK_TEMPLATIZE_MODEL`).
2. The JSON reply is validated (`template` + `hook_type` required; code fences stripped).
3. If Claude fails, times out, or returns garbage → a 14-rule regex fallback (`_HOOK_RULES`) picks the closest template; final fallback is "X changed when I stopped doing Y" / Contrarian.

Hook types: Contrarian, List, Conspiracy, Revelation, Proof, Callout, Curiosity Gap, FOMO, Identity, Story, Question, Stat.

## Endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/hook-bank/preview-template` | Extract template + type without saving |
| `POST /api/hook-bank` | Templatize and save an entry |
| `GET /api/hook-bank` | List entries (`?niche=`, `?type=`, `?sort=views`) + facets |
| `DELETE /api/hook-bank/<id>` | Delete an entry |

## Env vars

| Var | Default | Purpose |
|---|---|---|
| `HOOK_TEMPLATIZE_MODEL` | `claude-haiku-4-5-20251001` | Template extraction model |

## Testing

```bash
# Preview the template without saving
curl -s -X POST http://localhost:5555/api/hook-bank/preview-template \
  -H "Content-Type: application/json" \
  -d '{"hook_text": "I tried every AI video tool for 30 days"}'
# → {"ok": true, "template": "I tried X for NUMBER days", "hook_type": "Proof"}

# Save a hook
curl -s -X POST http://localhost:5555/api/hook-bank \
  -H "Content-Type: application/json" \
  -d '{
    "hook_text": "Stop hiring videographers for product content",
    "url": "https://www.instagram.com/reel/SHORTCODE/",
    "creator_handle": "somecreator",
    "view_count": 250000,
    "niche": "ecommerce"
  }'

# List with filters
curl -s "http://localhost:5555/api/hook-bank"
curl -s "http://localhost:5555/api/hook-bank?niche=ecommerce&type=Contrarian&sort=views"

# Delete
curl -s -X DELETE http://localhost:5555/api/hook-bank/1

# Error cases
curl -s -X POST http://localhost:5555/api/hook-bank -H "Content-Type: application/json" -d '{}'   # 400 hook_text required
```
