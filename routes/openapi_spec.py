"""Hand-written OpenAPI 3.1 spec for every endpoint, served at /api/openapi.json.

Kept as a plain dict (no swagger library) so there is nothing extra to install
and the spec can't drift silently behind a decorator DSL. When you add or change
a route, update the matching path entry here.
"""


def _param(name, where="path", desc="", required=None, schema=None):
    return {
        "name": name,
        "in": where,
        "required": required if required is not None else (where == "path"),
        "description": desc,
        "schema": schema or {"type": "string"},
    }


def _body(properties, required=None, desc=""):
    return {
        "required": True,
        "description": desc,
        "content": {"application/json": {"schema": {
            "type": "object",
            "properties": properties,
            **({"required": required} if required else {}),
        }}},
    }


def _json_resp(desc, properties=None):
    resp = {"description": desc}
    if properties is not None:
        resp["content"] = {"application/json": {"schema": {"type": "object", "properties": properties}}}
    return resp


_OK = {"ok": {"type": "boolean"}}
_OK_ERR = {"ok": {"type": "boolean"}, "error": {"type": "string"}}
_JOB_ID = {"job_id": {"type": "string", "description": "8-char hex job id — poll GET /api/job/{job_id}"}}

_JOB_STATUS = {
    "status": {"type": "string", "enum": ["running", "awaiting_approval", "completed", "error", "not_found"]},
    "progress": {"type": "integer", "minimum": 0, "maximum": 100},
    "message": {"type": "string"},
    "logs": {"type": "array", "items": {"type": "string"}},
}

_IDEA = {
    "id": {"type": "integer"},
    "date": {"type": "string", "format": "date"},
    "text": {"type": "string"},
    "type": {"type": "string", "enum": ["Reel", "Carousel", "Story", "Static"]},
    "notes": {"type": "string"},
}

_IDEA_BODY = _body(
    {
        "text": {"type": "string", "description": "Idea text (required)"},
        "date": {"type": "string", "format": "date", "description": "YYYY-MM-DD (required)"},
        "type": {"type": "string", "enum": ["Reel", "Carousel", "Story", "Static"], "default": "Reel"},
        "notes": {"type": "string"},
    },
    required=["text", "date"],
)


def build_spec() -> dict:
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "FrameGen Studio — Competitor Intelligence API",
            "version": "1.0.0",
            "description": (
                "Backend for the competitor-intelligence dashboard: Instagram scraping + "
                "Claude analysis pipelines, weekly briefs, carousel generation, a content "
                "planner, a Zernio-backed post scheduler, and a hook bank.\n\n"
                "Long-running work is asynchronous: job-starting endpoints return a `job_id` "
                "immediately and the pipeline runs in a background thread. Poll "
                "`GET /api/job/{job_id}` for status/progress/logs."
            ),
        },
        "tags": [
            {"name": "Pages", "description": "HTML pages and image serving"},
            {"name": "Dashboard", "description": "Dashboard reads and config checks"},
            {"name": "Intelligence Jobs", "description": "Scrape/analyze/brief pipeline starters + job polling"},
            {"name": "Carousel", "description": "Two-phase carousel generation (plan → approve → images)"},
            {"name": "Planner", "description": "Content planner idea CRUD"},
            {"name": "Scheduler", "description": "Post scheduling via Zernio (media, accounts, captions, posts)"},
            {"name": "Hook Bank", "description": "Viral hook library with Claude-extracted templates"},
        ],
        "paths": {
            # ── Pages ─────────────────────────────────────────────────────
            "/": {"get": {
                "tags": ["Pages"], "summary": "Dashboard page",
                "responses": {"200": {"description": "index.html"}},
            }},
            "/planner": {"get": {
                "tags": ["Pages"], "summary": "Content planner page",
                "responses": {"200": {"description": "planner.html"}},
            }},
            "/briefs/{date}/{filename}": {"get": {
                "tags": ["Pages"], "summary": "Serve a locally saved brief thumbnail",
                "parameters": [
                    _param("date", desc="YYYY-MM-DD"),
                    _param("filename", desc="Image filename (jpg/jpeg/png/webp)"),
                ],
                "responses": {"200": {"description": "Image bytes"},
                              "400": {"description": "Bad date or filename format"},
                              "404": {"description": "File not found"}},
            }},
            "/api/img-proxy": {"get": {
                "tags": ["Pages"], "summary": "Proxy an Instagram CDN image",
                "description": "Instagram CDN blocks hotlinking; the dashboard loads thumbnails through this proxy. Only Instagram/Facebook CDN hosts are allowed.",
                "parameters": [_param("url", "query", "URL-encoded Instagram CDN image URL", required=True)],
                "responses": {"200": {"description": "Image bytes"},
                              "400": {"description": "Missing URL or host not allowed"},
                              "502": {"description": "Upstream fetch failed"}},
            }},
            "/carousel-output/{job_id}/{filename}": {"get": {
                "tags": ["Carousel"], "summary": "Serve a generated carousel slide PNG",
                "parameters": [
                    _param("job_id", desc="8-char hex job id"),
                    _param("filename", desc="slide-NN.png (composited) or slide-NN-KK.png (raw variant)"),
                ],
                "responses": {"200": {"description": "PNG bytes"},
                              "400": {"description": "Bad job id or filename"},
                              "404": {"description": "File not found"}},
            }},

            # ── Dashboard ────────────────────────────────────────────────
            "/api/config-check": {"get": {
                "tags": ["Dashboard"], "summary": "Which API keys are configured",
                "responses": {"200": _json_resp("Presence flags for each required key", {
                    "notion_token": {"type": "boolean"},
                    "anthropic_key": {"type": "boolean"},
                    "apify_token": {"type": "boolean"},
                    "competitors_db": {"type": "boolean"},
                })},
            }},
            "/api/dashboard": {"get": {
                "tags": ["Dashboard"], "summary": "All dashboard data in one call",
                "description": "Competitors from Notion + latest weekly brief, carousel ideas, trending tools, recent hooks, and chart data from Postgres.",
                "responses": {"200": _json_resp("Dashboard payload", {**_OK, "data": {"type": "object"}}),
                              "500": _json_resp("Load failed", _OK_ERR)},
            }},
            "/api/competitor/{handle}": {"get": {
                "tags": ["Dashboard"], "summary": "Per-competitor analysis report",
                "parameters": [_param("handle", desc="Instagram handle without @")],
                "responses": {"200": _json_resp(
                    "Report, or {handle, not_analyzed: true} when no analysis exists yet",
                    {**_OK, "data": {"type": "object"}})},
            }},

            # ── Intelligence jobs ────────────────────────────────────────
            "/api/run": {"post": {
                "tags": ["Intelligence Jobs"], "summary": "Full pipeline: scrape + analyze + weekly brief",
                "responses": {"200": _json_resp("Job started", _JOB_ID)},
            }},
            "/api/run/analysis": {"post": {
                "tags": ["Intelligence Jobs"], "summary": "Scrape + analyze only (no brief)",
                "responses": {"200": _json_resp("Job started", _JOB_ID)},
            }},
            "/api/run/brief": {"post": {
                "tags": ["Intelligence Jobs"], "summary": "Generate the weekly brief from the latest saved analyses",
                "responses": {"200": _json_resp("Job started", _JOB_ID)},
            }},
            "/api/job/{job_id}": {"get": {
                "tags": ["Intelligence Jobs"], "summary": "Poll any background job (intelligence or carousel)",
                "parameters": [_param("job_id", desc="8-char hex job id")],
                "responses": {"200": _json_resp(
                    "Job state — {status: not_found} for unknown ids", _JOB_STATUS)},
            }},

            # ── Carousel ─────────────────────────────────────────────────
            "/api/carousel/generate": {"post": {
                "tags": ["Carousel"], "summary": "Phase 1 — plan a carousel from a hook",
                "description": "Asks Claude for a slide plan built around the hook text; the hook appears verbatim on slide 1. The job stops at status=awaiting_approval; the plan is in the job payload.",
                "requestBody": _body({
                    "input": {"type": "string", "description": "Hook text — placed on slide 1 word for word (required)"},
                    "category": {"type": "string", "enum": ["product", "fashion"], "default": "product",
                                 "description": "Chooses reference-photo folder and style guide"},
                    "sections": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 7},
                                 "description": "Optional body template sections (1-7) in order; hook (0) and "
                                                "CTA (8) are always added. Product category only."},
                }, required=["input"]),
                "responses": {"200": _json_resp("Job started", _JOB_ID),
                              "400": _json_resp("Missing input", {"error": {"type": "string"}})},
            }},
            "/api/carousel/approve/{job_id}": {"post": {
                "tags": ["Carousel"], "summary": "Phase 2 — approve the plan and generate images",
                "parameters": [_param("job_id", desc="8-char hex job id")],
                "requestBody": {
                    "required": False,
                    "description": "Optional edited plan; when provided, its slides replace the planned ones before image generation.",
                    "content": {"application/json": {"schema": {"type": "object", "properties": {
                        "plan": {"type": "object", "properties": {"slides": {"type": "array", "items": {"type": "object"}}}},
                    }}}},
                },
                "responses": {"200": _json_resp("Image generation started", {**_OK, **_JOB_ID}),
                              "400": {"description": "Bad job id"},
                              "404": {"description": "Unknown job id"},
                              "409": {"description": "Job not in awaiting_approval state"}},
            }},
            "/api/carousel/latest": {"get": {
                "tags": ["Carousel"], "summary": "Most recently completed carousel job id",
                "responses": {"200": _json_resp("Latest completed job", {**_OK, **_JOB_ID}),
                              "404": _json_resp("No completed jobs", _OK_ERR)},
            }},
            "/api/carousel/job/{job_id}": {"get": {
                "tags": ["Carousel"], "summary": "Saved carousel snapshot (plan + slide files + edits)",
                "parameters": [_param("job_id", desc="8-char hex job id")],
                "responses": {"200": _json_resp("Snapshot", {
                    **_OK, **_JOB_ID,
                    "plan": {"type": "object"},
                    "slides": {"type": "array", "items": {"type": "string"}},
                    "slide_images": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                    "edits": {"type": "array", "items": {"type": "object"}},
                }),
                    "400": {"description": "Bad job id"},
                    "404": {"description": "Job output not found"}},
            }},
            "/api/carousel/job/{job_id}/edits": {"post": {
                "tags": ["Carousel"], "summary": "Persist per-slide text edits from the browser editor",
                "parameters": [_param("job_id", desc="8-char hex job id")],
                "requestBody": _body({"edits": {"type": "array", "items": {"type": "object"}}}, required=["edits"]),
                "responses": {"200": _json_resp("Saved", _OK),
                              "400": {"description": "Bad job id or edits not an array"},
                              "404": {"description": "Job output not found"},
                              "500": {"description": "Write failed"}},
            }},

            # ── Planner ──────────────────────────────────────────────────
            "/api/planner/ideas": {
                "get": {
                    "tags": ["Planner"], "summary": "List all planner ideas",
                    "responses": {"200": _json_resp("Ideas", {
                        **_OK, "ideas": {"type": "array", "items": {"type": "object", "properties": _IDEA}}})},
                },
                "post": {
                    "tags": ["Planner"], "summary": "Create a planner idea",
                    "requestBody": _IDEA_BODY,
                    "responses": {"201": _json_resp("Created", {**_OK, "idea": {"type": "object", "properties": _IDEA}}),
                                  "400": _json_resp("Validation error", _OK_ERR),
                                  "503": _json_resp("Database unavailable", _OK_ERR)},
                },
            },
            "/api/planner/ideas/{idea_id}": {
                "put": {
                    "tags": ["Planner"], "summary": "Update a planner idea",
                    "parameters": [_param("idea_id", schema={"type": "integer"})],
                    "requestBody": _IDEA_BODY,
                    "responses": {"200": _json_resp("Updated", {**_OK, "idea": {"type": "object", "properties": _IDEA}}),
                                  "400": _json_resp("Validation error", _OK_ERR),
                                  "404": _json_resp("Not found", _OK_ERR)},
                },
                "delete": {
                    "tags": ["Planner"], "summary": "Delete a planner idea",
                    "parameters": [_param("idea_id", schema={"type": "integer"})],
                    "responses": {"200": _json_resp("Deleted", _OK),
                                  "404": _json_resp("Not found", _OK_ERR)},
                },
            },

            # ── Scheduler ────────────────────────────────────────────────
            "/api/scheduler/media": {"post": {
                "tags": ["Scheduler"], "summary": "Upload media to Zernio (images auto-compressed to ≤4 MB)",
                "requestBody": {
                    "required": True,
                    "content": {"multipart/form-data": {"schema": {"type": "object", "properties": {
                        "file": {"type": "string", "format": "binary",
                                 "description": "jpeg/png/webp/gif image or mp4/mov/webm video"},
                    }, "required": ["file"]}}},
                },
                "responses": {"200": _json_resp("Uploaded", {**_OK, "url": {"type": "string"}, "filename": {"type": "string"}}),
                              "400": _json_resp("No file / unsupported type", _OK_ERR),
                              "413": _json_resp("Video over the 4 MB Zernio limit", _OK_ERR),
                              "500": _json_resp("Image compression failed", _OK_ERR),
                              "502": _json_resp("Zernio upload failed", _OK_ERR),
                              "503": _json_resp("ZERNIO key not configured", _OK_ERR)},
            }},
            "/api/scheduler/media/presign": {"get": {
                "tags": ["Scheduler"], "summary": "Get a Cloudflare R2 presigned PUT URL for direct browser upload",
                "parameters": [
                    _param("filename", "query", "Filename for the upload", required=True),
                    _param("contentType", "query", "MIME type (default application/octet-stream)"),
                ],
                "responses": {"200": _json_resp("Presigned URLs", {
                    **_OK, "uploadUrl": {"type": "string"}, "publicUrl": {"type": "string"}}),
                    "400": _json_resp("filename is required", _OK_ERR),
                    "502": _json_resp("Zernio error", _OK_ERR)},
            }},
            "/api/scheduler/accounts": {"get": {
                "tags": ["Scheduler"], "summary": "List connected Instagram accounts",
                "responses": {"200": _json_resp("Accounts", {
                    **_OK, "accounts": {"type": "array", "items": {"type": "object", "properties": {
                        "id": {"type": "string"}, "label": {"type": "string"}, "platform": {"type": "string"},
                    }}}}),
                    "502": _json_resp("Zernio error", _OK_ERR),
                    "503": _json_resp("ZERNIO key not configured", _OK_ERR)},
            }},
            "/api/scheduler/caption": {"post": {
                "tags": ["Scheduler"], "summary": "Write an on-brand Instagram caption with Claude",
                "requestBody": _body({
                    "hook_text": {"type": "string", "description": "Opening hook — used verbatim (required)"},
                    "angle": {"type": "string", "description": "What the caption should expand on (required)"},
                    "cta": {"type": "string", "enum": ["follow", "link", "save", "comment", "dm", "tag", "share"],
                            "default": "follow"},
                }, required=["hook_text", "angle"]),
                "responses": {"200": _json_resp("Caption", {**_OK, "caption": {"type": "string"}}),
                              "400": _json_resp("Missing hook_text or angle", _OK_ERR),
                              "500": _json_resp("Claude call failed", _OK_ERR)},
            }},
            "/api/scheduler/posts": {
                "get": {
                    "tags": ["Scheduler"], "summary": "List locally saved scheduled posts",
                    "responses": {"200": _json_resp("Posts", {
                        **_OK, "posts": {"type": "array", "items": {"type": "object"}}})},
                },
                "post": {
                    "tags": ["Scheduler"], "summary": "Schedule (or publish now) a post via Zernio",
                    "requestBody": _body({
                        "caption": {"type": "string", "description": "required"},
                        "account_id": {"type": "string", "description": "Zernio account id (required)"},
                        "account_label": {"type": "string"},
                        "scheduled_for": {"type": "string", "format": "date-time",
                                          "description": "Required unless publish_now is true"},
                        "publish_now": {"type": "boolean", "default": False},
                        "media_url": {"type": "string"},
                        "media_filename": {"type": "string"},
                        "hook_text": {"type": "string"},
                        "angle": {"type": "string"},
                        "cta": {"type": "string"},
                    }, required=["caption", "account_id"]),
                    "responses": {"201": _json_resp("Scheduled and saved", {**_OK, "post": {"type": "object"}}),
                                  "207": _json_resp("Sent to Zernio but local save failed", _OK_ERR),
                                  "400": _json_resp("Validation error", _OK_ERR),
                                  "502": _json_resp("Zernio error", _OK_ERR)},
                },
            },
            "/api/scheduler/posts/{post_id}": {"delete": {
                "tags": ["Scheduler"], "summary": "Delete a locally saved scheduled post",
                "parameters": [_param("post_id", schema={"type": "integer"})],
                "responses": {"200": _json_resp("Deleted", _OK),
                              "404": _json_resp("Not found", _OK_ERR)},
            }},

            # ── Hook Bank ────────────────────────────────────────────────
            "/api/hook-bank": {
                "get": {
                    "tags": ["Hook Bank"], "summary": "List hook bank entries with filters + facets",
                    "parameters": [
                        _param("niche", "query", "Filter by niche"),
                        _param("type", "query", "Filter by hook type"),
                        _param("sort", "query", "Sort key (default: views)"),
                    ],
                    "responses": {"200": _json_resp("Entries + facets", {
                        **_OK,
                        "entries": {"type": "array", "items": {"type": "object"}},
                        "facets": {"type": "object", "properties": {
                            "niches": {"type": "array", "items": {"type": "string"}},
                            "hook_types": {"type": "array", "items": {"type": "string"}},
                        }},
                    })},
                },
                "post": {
                    "tags": ["Hook Bank"], "summary": "Save a hook (template auto-extracted by Claude)",
                    "requestBody": _body({
                        "hook_text": {"type": "string", "description": "required"},
                        "url": {"type": "string"},
                        "creator_handle": {"type": "string"},
                        "view_count": {"type": "integer"},
                        "niche": {"type": "string"},
                    }, required=["hook_text"]),
                    "responses": {"201": _json_resp("Saved", {**_OK, "entry": {"type": "object"}}),
                                  "400": _json_resp("hook_text is required", _OK_ERR),
                                  "503": _json_resp("Database unavailable", _OK_ERR)},
                },
            },
            "/api/hook-bank/preview-template": {"post": {
                "tags": ["Hook Bank"], "summary": "Extract template + hook type without saving",
                "requestBody": _body({"hook_text": {"type": "string"}}, required=["hook_text"]),
                "responses": {"200": _json_resp("Template", {
                    **_OK, "template": {"type": "string"}, "hook_type": {"type": "string"}}),
                    "400": _json_resp("hook_text is required", _OK_ERR)},
            }},
            "/api/hook-bank/{entry_id}": {"delete": {
                "tags": ["Hook Bank"], "summary": "Delete a hook bank entry",
                "parameters": [_param("entry_id", schema={"type": "integer"})],
                "responses": {"200": _json_resp("Deleted", _OK),
                              "404": _json_resp("Not found", _OK_ERR)},
            }},
        },
    }
