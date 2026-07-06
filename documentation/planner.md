# Content Planner

A calendar of post ideas backing the `/planner` page. Plain CRUD — no Claude involved. Routes in `routes/planner.py`, storage in `db/planner.py`.

## Validation

- `text` — required
- `date` — required, `YYYY-MM-DD`
- `type` — one of `Reel`, `Carousel`, `Story`, `Static` (anything else silently becomes `Reel`)
- `notes` — optional

## Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /api/planner/ideas` | List all ideas |
| `POST /api/planner/ideas` | Create (201) |
| `PUT /api/planner/ideas/<id>` | Update |
| `DELETE /api/planner/ideas/<id>` | Delete |

## Testing

```bash
# List
curl -s http://localhost:5555/api/planner/ideas | python3 -m json.tool

# Create
curl -s -X POST http://localhost:5555/api/planner/ideas \
  -H "Content-Type: application/json" \
  -d '{"text": "Carousel: 5 AI video myths", "date": "2026-07-10", "type": "Carousel", "notes": "pair with weekly brief idea #2"}'
# → 201 {"ok": true, "idea": {...}}

# Update
curl -s -X PUT http://localhost:5555/api/planner/ideas/1 \
  -H "Content-Type: application/json" \
  -d '{"text": "Reel: behind the scenes", "date": "2026-07-11", "type": "Reel", "notes": ""}'

# Delete
curl -s -X DELETE http://localhost:5555/api/planner/ideas/1

# Error cases
curl -s -X POST http://localhost:5555/api/planner/ideas -H "Content-Type: application/json" -d '{}'                              # 400 text required
curl -s -X POST http://localhost:5555/api/planner/ideas -H "Content-Type: application/json" -d '{"text": "x", "date": "bad"}'    # 400 bad date
curl -s -X PUT http://localhost:5555/api/planner/ideas/99999 -H "Content-Type: application/json" \
  -d '{"text": "x", "date": "2026-07-10"}'                                                                                        # 404
```
