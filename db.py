import os
import json
import psycopg2
from psycopg2.extras import execute_values
from datetime import date as date_type


# ── Connection ────────────────────────────────────────────────────────────────

def _conn():
    url = os.getenv("DATABASE_URL", "")
    if not url:
        return None
    try:
        return psycopg2.connect(url)
    except Exception as e:
        print(f"[DB] Connection failed: {e}")
        return None


# ── Schema ────────────────────────────────────────────────────────────────────

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          SERIAL PRIMARY KEY,
    run_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    brief_date  DATE,
    competitors_analyzed INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS competitors (
    id             SERIAL PRIMARY KEY,
    handle         TEXT UNIQUE NOT NULL,
    name           TEXT,
    instagram_url  TEXT,
    first_seen_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS posts (
    id             SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    competitor_id  INTEGER REFERENCES competitors(id) ON DELETE CASCADE,
    post_url       TEXT,
    short_code     TEXT,
    caption        TEXT,
    likes          INTEGER DEFAULT 0,
    comments       INTEGER DEFAULT 0,
    plays          INTEGER DEFAULT 0,
    post_type      TEXT,
    thumbnail_url  TEXT,
    posted_at      TIMESTAMPTZ,
    scraped_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (run_id, short_code)
);

CREATE TABLE IF NOT EXISTS competitor_analyses (
    id                 SERIAL PRIMARY KEY,
    run_id             INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    competitor_id      INTEGER REFERENCES competitors(id) ON DELETE CASCADE,
    summary            TEXT,
    content_type       TEXT,
    posting_frequency  TEXT,
    top_format         TEXT,
    top_hooks          JSONB DEFAULT '[]',
    content_patterns   JSONB DEFAULT '[]',
    analysed_at        TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (run_id, competitor_id)
);

CREATE TABLE IF NOT EXISTS hooks (
    id             SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    competitor_id  INTEGER REFERENCES competitors(id) ON DELETE CASCADE,
    post_url       TEXT,
    text           TEXT NOT NULL,
    cta            TEXT,
    hook_type      TEXT,
    plays          INTEGER DEFAULT 0,
    collected_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS weekly_briefs (
    id                  SERIAL PRIMARY KEY,
    run_id              INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    brief_date          DATE NOT NULL,
    tldr                TEXT,
    key_findings        JSONB DEFAULT '[]',
    trending_hooks      JSONB DEFAULT '[]',
    opportunity_gaps    JSONB DEFAULT '[]',
    trending_tools      JSONB DEFAULT '[]',
    competitors_count   INTEGER DEFAULT 0,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (run_id)
);

CREATE TABLE IF NOT EXISTS carousel_ideas (
    id            SERIAL PRIMARY KEY,
    brief_id      INTEGER REFERENCES weekly_briefs(id) ON DELETE CASCADE,
    title         TEXT,
    hook          TEXT,
    content_type  TEXT,
    description   TEXT,
    slides        JSONB DEFAULT '[]',
    inspired_by   TEXT,
    created_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tools (
    id             SERIAL PRIMARY KEY,
    run_id         INTEGER REFERENCES runs(id) ON DELETE CASCADE,
    competitor_id  INTEGER REFERENCES competitors(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    use_case       TEXT,
    context        TEXT,
    collected_at   TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS planner_ideas (
    id          SERIAL PRIMARY KEY,
    idea_date   DATE NOT NULL,
    idea_text   TEXT NOT NULL,
    idea_type   TEXT NOT NULL DEFAULT 'Reel',
    notes       TEXT DEFAULT '',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS planner_ideas_by_date ON planner_ideas(idea_date);

CREATE TABLE IF NOT EXISTS hook_bank (
    id             SERIAL PRIMARY KEY,
    url            TEXT,
    creator_handle TEXT,
    view_count     BIGINT DEFAULT 0,
    hook_text      TEXT NOT NULL,
    template       TEXT,
    hook_type      TEXT,
    niche          TEXT,
    saved_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS hook_bank_by_views ON hook_bank(view_count DESC);
CREATE INDEX IF NOT EXISTS hook_bank_by_niche  ON hook_bank(niche);
CREATE INDEX IF NOT EXISTS hook_bank_by_type   ON hook_bank(hook_type);

CREATE TABLE IF NOT EXISTS scheduled_posts (
    id              SERIAL PRIMARY KEY,
    hook_text       TEXT,
    angle           TEXT,
    cta             TEXT,
    caption         TEXT NOT NULL,
    platform        TEXT DEFAULT 'instagram',
    account_id      TEXT,
    account_label   TEXT,
    scheduled_for   TIMESTAMPTZ,
    publish_now     BOOLEAN DEFAULT FALSE,
    zernio_post_id  TEXT,
    status          TEXT DEFAULT 'scheduled',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS scheduled_posts_by_time ON scheduled_posts(scheduled_for DESC NULLS LAST);
"""

MIGRATIONS = [
    "ALTER TABLE weekly_briefs ADD COLUMN IF NOT EXISTS trending_tools JSONB DEFAULT '[]'",
    # Allow multiple briefs per run. Previously UNIQUE(run_id) meant Generate Brief just
    # UPSERTed the same row — stack briefs instead and let the dashboard show the latest.
    "ALTER TABLE weekly_briefs DROP CONSTRAINT IF EXISTS weekly_briefs_run_id_key",
    "ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS media_url TEXT",
    "ALTER TABLE scheduled_posts ADD COLUMN IF NOT EXISTS media_filename TEXT",
]


def init_db():
    """Create all tables and run column migrations. Safe to call on every startup."""
    conn = _conn()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA)
        for migration in MIGRATIONS:
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(migration)
            except Exception:
                pass
        print("[DB] Schema ready.")
    except Exception as e:
        print(f"[DB] init_db error: {e}")
    finally:
        conn.close()


# ── Write helpers ─────────────────────────────────────────────────────────────

def create_run(brief_date: str, competitors_analyzed: int = 0) -> int | None:
    """Insert a run row and return its id."""
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO runs (brief_date, competitors_analyzed) VALUES (%s, %s) RETURNING id",
                    (brief_date, competitors_analyzed),
                )
                return cur.fetchone()[0]
    except Exception as e:
        print(f"[DB] create_run error: {e}")
        return None
    finally:
        conn.close()


def update_run(run_id: int, competitors_analyzed: int):
    conn = _conn()
    if not conn or not run_id:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE runs SET competitors_analyzed = %s WHERE id = %s",
                    (competitors_analyzed, run_id),
                )
    except Exception as e:
        print(f"[DB] update_run error: {e}")
    finally:
        conn.close()


def upsert_competitor(handle: str, name: str = "", instagram_url: str = "") -> int | None:
    """Insert or return existing competitor id."""
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO competitors (handle, name, instagram_url)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (handle) DO UPDATE
                      SET name = EXCLUDED.name,
                          instagram_url = EXCLUDED.instagram_url
                    RETURNING id
                    """,
                    (handle, name or handle, instagram_url),
                )
                return cur.fetchone()[0]
    except Exception as e:
        print(f"[DB] upsert_competitor error: {e}")
        return None
    finally:
        conn.close()


def save_posts(run_id: int, competitor_id: int, posts: list):
    conn = _conn()
    if not conn or not posts:
        return
    rows = []
    for p in posts:
        posted_at = p.get("timestamp") or None
        rows.append((
            run_id,
            competitor_id,
            p.get("url", ""),
            p.get("short_code", "") or None,
            p.get("caption", ""),
            p.get("likes", 0),
            p.get("comments", 0),
            p.get("plays", 0),
            p.get("type", ""),
            p.get("thumbnail", ""),
            posted_at,
        ))
    try:
        with conn:
            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO posts
                      (run_id, competitor_id, post_url, short_code, caption,
                       likes, comments, plays, post_type, thumbnail_url, posted_at)
                    VALUES %s
                    ON CONFLICT (run_id, short_code) DO NOTHING
                    """,
                    rows,
                )
    except Exception as e:
        print(f"[DB] save_posts error: {e}")
    finally:
        conn.close()


def save_competitor_analysis(run_id: int, competitor_id: int, analysis: dict):
    conn = _conn()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO competitor_analyses
                      (run_id, competitor_id, summary, content_type,
                       posting_frequency, top_format, top_hooks, content_patterns)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (run_id, competitor_id) DO UPDATE SET
                      summary           = EXCLUDED.summary,
                      content_type      = EXCLUDED.content_type,
                      posting_frequency = EXCLUDED.posting_frequency,
                      top_format        = EXCLUDED.top_format,
                      top_hooks         = EXCLUDED.top_hooks,
                      content_patterns  = EXCLUDED.content_patterns
                    """,
                    (
                        run_id,
                        competitor_id,
                        analysis.get("summary", ""),
                        analysis.get("content_type", ""),
                        analysis.get("posting_frequency", ""),
                        analysis.get("top_format", ""),
                        json.dumps(analysis.get("top_hooks", [])),
                        json.dumps(analysis.get("content_patterns", [])),
                    ),
                )
    except Exception as e:
        print(f"[DB] save_competitor_analysis error: {e}")
    finally:
        conn.close()


def save_hooks(run_id: int, competitor_id: int, hooks: list):
    conn = _conn()
    if not conn or not hooks:
        return
    rows = [
        (
            run_id,
            competitor_id,
            h.get("url", "") or None,
            (h.get("text") or "")[:1000],
            h.get("cta", "") or None,
            h.get("type", "") or None,
            h.get("plays", 0),
        )
        for h in hooks
        if h.get("text")
    ]
    if not rows:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO hooks
                      (run_id, competitor_id, post_url, text, cta, hook_type, plays)
                    VALUES %s
                    """,
                    rows,
                )
    except Exception as e:
        print(f"[DB] save_hooks error: {e}")
    finally:
        conn.close()


def save_tools(run_id: int, competitor_id: int, tools: list):
    conn = _conn()
    if not conn or not tools:
        return
    rows = [
        (
            run_id,
            competitor_id,
            (t.get("name") or "")[:200],
            (t.get("use_case") or "")[:500],
            (t.get("context") or "")[:500],
        )
        for t in tools
        if t.get("name")
    ]
    if not rows:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    INSERT INTO tools (run_id, competitor_id, name, use_case, context)
                    VALUES %s
                    """,
                    rows,
                )
    except Exception as e:
        print(f"[DB] save_tools error: {e}")
    finally:
        conn.close()


def save_weekly_brief(run_id: int, brief: dict) -> int | None:
    """Save brief and its carousel ideas as a NEW row each call. The dashboard reads the latest brief by created_at, so each Generate Brief click produces a fresh, independently-saved brief instead of overwriting."""
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO weekly_briefs
                      (run_id, brief_date, tldr, key_findings,
                       trending_hooks, opportunity_gaps, trending_tools, competitors_count)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        run_id,
                        brief.get("date") or str(date_type.today()),
                        brief.get("tldr", ""),
                        json.dumps(brief.get("key_findings", [])),
                        json.dumps(brief.get("trending_hooks", [])),
                        json.dumps(brief.get("opportunity_gaps", [])),
                        json.dumps(brief.get("trending_tools", [])),
                        brief.get("competitors_count", 0),
                    ),
                )
                brief_id = cur.fetchone()[0]

                ideas = brief.get("carousel_ideas", [])
                if ideas:
                    execute_values(
                        cur,
                        """
                        INSERT INTO carousel_ideas
                          (brief_id, title, hook, content_type, description, slides, inspired_by)
                        VALUES %s
                        """,
                        [
                            (
                                brief_id,
                                idea.get("title", ""),
                                idea.get("hook", ""),
                                idea.get("content_type", ""),
                                idea.get("description", ""),
                                json.dumps(idea.get("slides", [])),
                                idea.get("inspired_by", ""),
                            )
                            for idea in ideas
                        ],
                    )
                return brief_id
    except Exception as e:
        print(f"[DB] save_weekly_brief error: {e}")
        return None
    finally:
        conn.close()


# ── Read helpers ──────────────────────────────────────────────────────────────

def get_dashboard_data() -> dict:
    """Return everything the dashboard frontend needs, from the latest run."""
    conn = _conn()
    if not conn:
        return {}
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, run_at, brief_date, competitors_analyzed FROM runs ORDER BY run_at DESC LIMIT 1")
            run_row = cur.fetchone()
            if not run_row:
                return {}
            run_id, run_at, brief_date, competitors_analyzed = run_row

            # Weekly brief: read the LATEST brief by created_at. Briefs are no longer 1:1 with
            # runs — each Generate Brief click stacks a new row, and we always show the newest.
            cur.execute(
                "SELECT id, tldr, key_findings, trending_hooks, opportunity_gaps, trending_tools, brief_date "
                "FROM weekly_briefs ORDER BY created_at DESC LIMIT 1"
            )
            brief_row = cur.fetchone()
            brief = None
            carousel_ideas = []
            trending_tools = []
            if brief_row:
                brief_id, tldr, key_findings, trending_hooks, opportunity_gaps, t_tools, b_date = brief_row
                brief = {
                    "tldr": tldr,
                    "key_findings": key_findings or [],
                    "trending_hooks": trending_hooks or [],
                    "opportunity_gaps": opportunity_gaps or [],
                    "date": str(b_date) if b_date else "",
                }
                trending_tools = t_tools or []
                cur.execute(
                    "SELECT title, hook, content_type, description, slides, inspired_by "
                    "FROM carousel_ideas WHERE brief_id = %s ORDER BY id",
                    (brief_id,),
                )
                for row in cur.fetchall():
                    carousel_ideas.append({
                        "title": row[0], "hook": row[1], "content_type": row[2],
                        "description": row[3], "slides": row[4] or [], "inspired_by": row[5],
                    })

            # Recent hooks (deduplicated, with thumbnail from matching post)
            cur.execute(
                """
                SELECT h.text, h.hook_type, h.post_url, h.plays, c.handle,
                       COALESCE(p.thumbnail_url, '') AS thumb
                FROM hooks h
                JOIN competitors c ON c.id = h.competitor_id
                LEFT JOIN posts p ON p.run_id = h.run_id AND p.post_url = h.post_url
                WHERE h.run_id = %s
                ORDER BY COALESCE(h.plays, 0) DESC
                LIMIT 60
                """,
                (run_id,),
            )
            hooks = []
            seen: set = set()
            for row in cur.fetchall():
                text = (row[0] or "")[:120]
                key = text.lower().strip()
                if not key or key in seen:
                    continue
                seen.add(key)
                hooks.append({
                    "hook": text, "type": row[1] or "",
                    "url": row[2] or "", "competitor": row[4] or "",
                    "thumbnail": row[5] or "",
                })

            # Post counts per competitor
            cur.execute(
                """
                SELECT c.handle, COUNT(p.id)
                FROM posts p JOIN competitors c ON c.id = p.competitor_id
                WHERE p.run_id = %s GROUP BY c.handle ORDER BY c.handle
                """,
                (run_id,),
            )
            count_rows = cur.fetchall()
            competitor_labels = [f"@{r[0]}" for r in count_rows]
            post_counts = [r[1] for r in count_rows]

            # Hook type distribution
            cur.execute(
                "SELECT hook_type, COUNT(*) FROM hooks "
                "WHERE run_id = %s AND hook_type IS NOT NULL AND hook_type != '' "
                "GROUP BY hook_type",
                (run_id,),
            )
            hook_type_counts = {r[0]: r[1] for r in cur.fetchall()}

            return {
                "weekly_brief": brief,
                "carousel_ideas": carousel_ideas,
                "trending_tools": trending_tools,
                "recent_hooks": hooks[:30],
                "last_run": run_at.isoformat() if run_at else None,
                "competitors_analyzed": competitors_analyzed or 0,
                "chart_data": {
                    "competitor_labels": competitor_labels,
                    "post_counts": post_counts,
                    "hook_type_counts": hook_type_counts,
                },
            }
    except Exception as e:
        print(f"[DB] get_dashboard_data error: {e}")
        return {}
    finally:
        conn.close()


def get_competitor_report(handle: str) -> dict | None:
    """Return full competitor analysis for a handle, from the latest run."""
    conn = _conn()
    if not conn:
        return None
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM runs ORDER BY run_at DESC LIMIT 1")
            run_row = cur.fetchone()
            if not run_row:
                return None
            run_id = run_row[0]

            cur.execute("SELECT id FROM competitors WHERE handle = %s", (handle,))
            comp_row = cur.fetchone()
            if not comp_row:
                return None
            comp_id = comp_row[0]

            cur.execute(
                "SELECT summary, content_type, posting_frequency, top_format, top_hooks, content_patterns "
                "FROM competitor_analyses WHERE run_id = %s AND competitor_id = %s",
                (run_id, comp_id),
            )
            analysis_row = cur.fetchone()
            if not analysis_row:
                return None
            summary, content_type, posting_frequency, top_format, top_hooks, content_patterns = analysis_row

            cur.execute(
                "SELECT COUNT(*) FROM posts WHERE run_id = %s AND competitor_id = %s",
                (run_id, comp_id),
            )
            posts_count = cur.fetchone()[0]

            cur.execute(
                """
                SELECT sub.post_url, sub.thumbnail_url, sub.likes, sub.plays,
                       sub.caption, sub.hook_text, sub.cta, sub.hook_type
                FROM (
                    SELECT DISTINCT ON (p.id)
                           p.post_url, p.thumbnail_url, p.likes, p.plays, p.caption,
                           h.text  AS hook_text, h.cta, h.hook_type,
                           (COALESCE(p.plays,0) + COALESCE(p.likes,0)*10) AS eng_score
                    FROM posts p
                    LEFT JOIN hooks h
                           ON h.run_id = p.run_id AND h.post_url = p.post_url
                    WHERE p.run_id = %s AND p.competitor_id = %s
                    ORDER BY p.id, COALESCE(h.plays, 0) DESC NULLS LAST
                ) sub
                ORDER BY sub.eng_score DESC
                LIMIT 8
                """,
                (run_id, comp_id),
            )
            top_posts = [
                {
                    "url": r[0], "thumbnail": r[1] or "",
                    "likes": r[2] or 0, "plays": r[3] or 0,
                    "caption": (r[4] or "")[:400],
                    "hook_text": r[5] or "", "cta": r[6] or "", "hook_type": r[7] or "",
                }
                for r in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT h.text, h.hook_type, h.cta, h.post_url, h.plays,
                       COALESCE(p.thumbnail_url, '') AS thumb
                FROM hooks h
                LEFT JOIN posts p ON p.run_id = h.run_id AND p.post_url = h.post_url
                WHERE h.run_id = %s AND h.competitor_id = %s
                ORDER BY COALESCE(h.plays, 0) DESC
                """,
                (run_id, comp_id),
            )
            hooks = []
            seen: set = set()
            for row in cur.fetchall():
                text = (row[0] or "")[:120]
                key = text.lower().strip()
                if not key or key in seen:
                    continue
                seen.add(key)
                hooks.append({
                    "hook": text, "type": row[1] or "", "cta": row[2] or "",
                    "url": row[3] or "", "thumbnail": row[5] or "", "competitor": handle,
                })

            return {
                "handle": handle,
                "posts_count": posts_count,
                "summary": summary or "",
                "top_hooks": top_hooks or [],
                "content_patterns": content_patterns or [],
                "posting_frequency": posting_frequency or "",
                "top_format": top_format or "",
                "hooks": hooks,
                "top_posts": top_posts,
            }
    except Exception as e:
        print(f"[DB] get_competitor_report error: {e}")
        return None
    finally:
        conn.close()


def get_recent_briefs(limit: int = 10) -> list:
    conn = _conn()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT wb.id, wb.brief_date, wb.tldr, wb.competitors_count, r.run_at
                FROM weekly_briefs wb
                JOIN runs r ON r.id = wb.run_id
                ORDER BY wb.brief_date DESC
                LIMIT %s
                """,
                (limit,),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception as e:
        print(f"[DB] get_recent_briefs error: {e}")
        return []
    finally:
        conn.close()


def get_hooks_history(limit: int = 100) -> list:
    conn = _conn()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT h.text, h.hook_type, h.cta, h.plays, h.post_url, h.collected_at,
                       c.handle
                FROM hooks h
                JOIN competitors c ON c.id = h.competitor_id
                ORDER BY h.collected_at DESC
                LIMIT %s
                """,
                (limit,),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    except Exception as e:
        print(f"[DB] get_hooks_history error: {e}")
        return []
    finally:
        conn.close()


def get_latest_run_analyses() -> tuple:
    """Return (all_data dict, run_id) from the latest run, for brief-only generation."""
    conn = _conn()
    if not conn:
        return {}, None
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM runs ORDER BY run_at DESC LIMIT 1")
            row = cur.fetchone()
            if not row:
                return {}, None
            run_id = row[0]

            cur.execute(
                """
                SELECT c.handle, ca.summary, ca.content_type, ca.posting_frequency,
                       ca.top_format, ca.top_hooks, ca.content_patterns
                FROM competitor_analyses ca
                JOIN competitors c ON c.id = ca.competitor_id
                WHERE ca.run_id = %s
                """,
                (run_id,),
            )
            all_data: dict = {}
            for row in cur.fetchall():
                handle, summary, ct, freq, fmt, top_hooks, patterns = row
                all_data[handle] = {
                    "posts": [],
                    "analysis": {
                        "summary": summary or "",
                        "content_type": ct or "mixed",
                        "posting_frequency": freq or "",
                        "top_format": fmt or "",
                        "top_hooks": top_hooks or [],
                        "content_patterns": patterns or [],
                        "mentioned_tools": [],
                    },
                }

            # Attach tools extracted during competitor analysis
            if all_data:
                cur.execute(
                    """
                    SELECT c.handle, t.name, t.use_case, t.context
                    FROM tools t
                    JOIN competitors c ON c.id = t.competitor_id
                    WHERE t.run_id = %s
                    """,
                    (run_id,),
                )
                for handle, name, use_case, context in cur.fetchall():
                    if handle in all_data:
                        all_data[handle]["analysis"]["mentioned_tools"].append(
                            {"name": name, "use_case": use_case or "", "context": context or ""}
                        )

            return all_data, run_id
    except Exception as e:
        print(f"[DB] get_latest_run_analyses error: {e}")
        return {}, None
    finally:
        conn.close()


def get_previous_briefs_context(exclude_run_id=None, limit: int = 4) -> str:
    """Return a plain-text summary of the last N briefs — TLDR, opportunity gaps, trending hooks, and every carousel idea that was already proposed. Claude uses this to avoid repeating prior weeks' angles."""
    conn = _conn()
    if not conn:
        return ""
    try:
        with conn.cursor() as cur:
            if exclude_run_id:
                cur.execute(
                    """
                    SELECT wb.id, wb.tldr, wb.opportunity_gaps, wb.trending_hooks, wb.brief_date
                    FROM weekly_briefs wb
                    WHERE wb.run_id != %s
                    ORDER BY wb.created_at DESC LIMIT %s
                    """,
                    (exclude_run_id, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT wb.id, wb.tldr, wb.opportunity_gaps, wb.trending_hooks, wb.brief_date
                    FROM weekly_briefs wb
                    ORDER BY wb.created_at DESC LIMIT %s
                    """,
                    (limit,),
                )
            briefs = cur.fetchall()
            if not briefs:
                return ""

            brief_ids = [row[0] for row in briefs]
            cur.execute(
                """
                SELECT brief_id, title, hook, content_type
                FROM carousel_ideas
                WHERE brief_id = ANY(%s)
                ORDER BY brief_id DESC, id ASC
                """,
                (brief_ids,),
            )
            ideas_by_brief: dict[int, list] = {}
            for brief_id, title, hook, content_type in cur.fetchall():
                ideas_by_brief.setdefault(brief_id, []).append(
                    {"title": title or "", "hook": hook or "", "content_type": content_type or ""}
                )

            parts = []
            for brief_id, tldr, opp_gaps, trending_hooks, brief_date in briefs:
                date_str = str(brief_date) if brief_date else "unknown date"
                gaps = opp_gaps or []
                t_hooks = trending_hooks or []
                ideas = ideas_by_brief.get(brief_id, [])
                ideas_block = ""
                if ideas:
                    lines = []
                    for it in ideas:
                        ct = f" [{it['content_type']}]" if it["content_type"] else ""
                        lines.append(f"    • {it['title']}{ct} — hook: {it['hook']}")
                    ideas_block = "  Carousel ideas already proposed:\n" + "\n".join(lines) + "\n"
                parts.append(
                    f"Brief from {date_str}:\n"
                    f"  TLDR: {tldr or 'N/A'}\n"
                    f"  Opportunity gaps already identified: {'; '.join(str(g) for g in gaps[:5]) if gaps else 'none'}\n"
                    f"  Trending hooks already covered: {'; '.join(str(h) for h in t_hooks[:5]) if t_hooks else 'none'}\n"
                    f"{ideas_block}"
                )
            return "\n".join(parts).rstrip()
    except Exception as e:
        print(f"[DB] get_previous_briefs_context error: {e}")
        return ""
    finally:
        conn.close()


# ── Planner ideas (Content Planner) ───────────────────────────────────────────

ALLOWED_PLANNER_TYPES = {"Reel", "Carousel", "Story", "Static"}


def _row_to_idea(row) -> dict:
    """Map a (id, idea_date, idea_text, idea_type, notes) row to the JSON shape the frontend expects."""
    return {
        "id": row[0],
        "date": row[1].isoformat() if isinstance(row[1], date_type) else str(row[1]),
        "text": row[2],
        "type": row[3],
        "notes": row[4] or "",
    }


def list_planner_ideas() -> list:
    """Return all planner ideas, ordered by date asc then created_at asc."""
    conn = _conn()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, idea_date, idea_text, idea_type, notes "
                "FROM planner_ideas ORDER BY idea_date ASC, created_at ASC"
            )
            return [_row_to_idea(r) for r in cur.fetchall()]
    except Exception as e:
        print(f"[DB] list_planner_ideas error: {e}")
        return []
    finally:
        conn.close()


def create_planner_idea(idea_date: str, idea_text: str, idea_type: str, notes: str = "") -> dict | None:
    """Insert a new planner idea. Returns the saved row, or None on failure."""
    if idea_type not in ALLOWED_PLANNER_TYPES:
        idea_type = "Reel"
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO planner_ideas (idea_date, idea_text, idea_type, notes) "
                    "VALUES (%s, %s, %s, %s) "
                    "RETURNING id, idea_date, idea_text, idea_type, notes",
                    (idea_date, idea_text, idea_type, notes or ""),
                )
                return _row_to_idea(cur.fetchone())
    except Exception as e:
        print(f"[DB] create_planner_idea error: {e}")
        return None
    finally:
        conn.close()


def update_planner_idea(idea_id: int, idea_date: str, idea_text: str, idea_type: str, notes: str = "") -> dict | None:
    """Update an existing planner idea. Returns the new row, or None if not found / on failure."""
    if idea_type not in ALLOWED_PLANNER_TYPES:
        idea_type = "Reel"
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE planner_ideas "
                    "SET idea_date = %s, idea_text = %s, idea_type = %s, notes = %s, updated_at = NOW() "
                    "WHERE id = %s "
                    "RETURNING id, idea_date, idea_text, idea_type, notes",
                    (idea_date, idea_text, idea_type, notes or "", idea_id),
                )
                row = cur.fetchone()
                return _row_to_idea(row) if row else None
    except Exception as e:
        print(f"[DB] update_planner_idea error: {e}")
        return None
    finally:
        conn.close()


def delete_planner_idea(idea_id: int) -> bool:
    """Delete a planner idea by id. Returns True if a row was deleted."""
    conn = _conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM planner_ideas WHERE id = %s", (idea_id,))
                return cur.rowcount > 0
    except Exception as e:
        print(f"[DB] delete_planner_idea error: {e}")
        return False
    finally:
        conn.close()


# ── Scheduled Posts ────────────────────────────────────────────────────────────

def _sched_row(row) -> dict:
    return {
        "id":             row[0],
        "hook_text":      row[1] or "",
        "angle":          row[2] or "",
        "cta":            row[3] or "",
        "caption":        row[4] or "",
        "platform":       row[5] or "instagram",
        "account_id":     row[6] or "",
        "account_label":  row[7] or "",
        "scheduled_for":  row[8].isoformat() if row[8] else None,
        "publish_now":    row[9] or False,
        "zernio_post_id": row[10] or "",
        "status":         row[11] or "scheduled",
        "created_at":     row[12].isoformat() if row[12] else "",
        "media_url":      row[13] or "",
        "media_filename": row[14] or "",
    }


def save_scheduled_post(data: dict) -> dict | None:
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO scheduled_posts
                      (hook_text, angle, cta, caption, platform, account_id, account_label,
                       scheduled_for, publish_now, zernio_post_id, status, media_url, media_filename)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    RETURNING id, hook_text, angle, cta, caption, platform, account_id,
                              account_label, scheduled_for, publish_now, zernio_post_id,
                              status, created_at, media_url, media_filename
                    """,
                    (
                        data.get("hook_text") or None,
                        data.get("angle") or None,
                        data.get("cta") or None,
                        data["caption"],
                        data.get("platform", "instagram"),
                        data.get("account_id") or None,
                        data.get("account_label") or None,
                        data.get("scheduled_for") or None,
                        bool(data.get("publish_now", False)),
                        data.get("zernio_post_id") or None,
                        data.get("status", "scheduled"),
                        data.get("media_url") or None,
                        data.get("media_filename") or None,
                    ),
                )
                return _sched_row(cur.fetchone())
    except Exception as e:
        print(f"[DB] save_scheduled_post error: {e}")
        return None
    finally:
        conn.close()


def list_scheduled_posts() -> list:
    conn = _conn()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, hook_text, angle, cta, caption, platform, account_id,
                       account_label, scheduled_for, publish_now, zernio_post_id,
                       status, created_at,
                       COALESCE(media_url, '') AS media_url,
                       COALESCE(media_filename, '') AS media_filename
                FROM scheduled_posts
                ORDER BY COALESCE(scheduled_for, created_at) ASC
                """
            )
            return [_sched_row(r) for r in cur.fetchall()]
    except Exception as e:
        print(f"[DB] list_scheduled_posts error: {e}")
        return []
    finally:
        conn.close()


def delete_scheduled_post(post_id: int) -> bool:
    conn = _conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM scheduled_posts WHERE id = %s", (post_id,))
                return cur.rowcount > 0
    except Exception as e:
        print(f"[DB] delete_scheduled_post error: {e}")
        return False
    finally:
        conn.close()


def update_scheduled_post_status(post_id: int, status: str, zernio_post_id: str = None):
    conn = _conn()
    if not conn:
        return
    try:
        with conn:
            with conn.cursor() as cur:
                if zernio_post_id:
                    cur.execute(
                        "UPDATE scheduled_posts SET status=%s, zernio_post_id=%s WHERE id=%s",
                        (status, zernio_post_id, post_id),
                    )
                else:
                    cur.execute(
                        "UPDATE scheduled_posts SET status=%s WHERE id=%s",
                        (status, post_id),
                    )
    except Exception as e:
        print(f"[DB] update_scheduled_post_status error: {e}")
    finally:
        conn.close()


# ── Hook Bank ──────────────────────────────────────────────────────────────────

def _hook_bank_row(row) -> dict:
    return {
        "id": row[0],
        "url": row[1] or "",
        "creator_handle": row[2] or "",
        "view_count": row[3] or 0,
        "hook_text": row[4] or "",
        "template": row[5] or "",
        "hook_type": row[6] or "",
        "niche": row[7] or "",
        "saved_at": row[8].isoformat() if row[8] else "",
    }


def save_hook_bank_entry(data: dict) -> dict | None:
    conn = _conn()
    if not conn:
        return None
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO hook_bank
                      (url, creator_handle, view_count, hook_text, template, hook_type, niche)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING id, url, creator_handle, view_count, hook_text, template, hook_type, niche, saved_at
                    """,
                    (
                        data.get("url") or None,
                        data.get("creator_handle") or None,
                        int(data.get("view_count") or 0),
                        data["hook_text"],
                        data.get("template") or None,
                        data.get("hook_type") or None,
                        data.get("niche") or None,
                    ),
                )
                return _hook_bank_row(cur.fetchone())
    except Exception as e:
        print(f"[DB] save_hook_bank_entry error: {e}")
        return None
    finally:
        conn.close()


def list_hook_bank(niche: str = None, hook_type: str = None, sort: str = "views") -> list:
    conn = _conn()
    if not conn:
        return []
    try:
        with conn.cursor() as cur:
            clauses, params = [], []
            if niche:
                clauses.append("niche = %s"); params.append(niche)
            if hook_type:
                clauses.append("hook_type = %s"); params.append(hook_type)
            where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            order = "view_count DESC NULLS LAST" if sort == "views" else "saved_at DESC"
            cur.execute(
                f"""
                SELECT id, url, creator_handle, view_count, hook_text, template, hook_type, niche, saved_at
                FROM hook_bank {where} ORDER BY {order}
                """,
                params,
            )
            return [_hook_bank_row(r) for r in cur.fetchall()]
    except Exception as e:
        print(f"[DB] list_hook_bank error: {e}")
        return []
    finally:
        conn.close()


def delete_hook_bank_entry(entry_id: int) -> bool:
    conn = _conn()
    if not conn:
        return False
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM hook_bank WHERE id = %s", (entry_id,))
                return cur.rowcount > 0
    except Exception as e:
        print(f"[DB] delete_hook_bank_entry error: {e}")
        return False
    finally:
        conn.close()


def get_hook_bank_facets() -> dict:
    """Return distinct niches and hook_types for filter dropdowns."""
    conn = _conn()
    if not conn:
        return {"niches": [], "hook_types": []}
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT niche FROM hook_bank "
                "WHERE niche IS NOT NULL AND niche != '' ORDER BY niche"
            )
            niches = [r[0] for r in cur.fetchall()]
            cur.execute(
                "SELECT DISTINCT hook_type FROM hook_bank "
                "WHERE hook_type IS NOT NULL AND hook_type != '' ORDER BY hook_type"
            )
            hook_types = [r[0] for r in cur.fetchall()]
            return {"niches": niches, "hook_types": hook_types}
    except Exception as e:
        print(f"[DB] get_hook_bank_facets error: {e}")
        return {"niches": [], "hook_types": []}
    finally:
        conn.close()
