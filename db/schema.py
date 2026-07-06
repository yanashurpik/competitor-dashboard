"""Table definitions and startup migrations."""

from .connection import get_conn, log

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
    conn = get_conn()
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
        log.info("Schema ready.")
    except Exception as e:
        log.error(f"init_db error: {e}")
    finally:
        conn.close()
