"""Per-competitor writes: profile row, scraped posts, Claude analysis, hooks, tools."""

import json

from psycopg2.extras import execute_values

from .connection import db_call


@db_call(default=None)
def upsert_competitor(conn, handle: str, name: str = "", instagram_url: str = "") -> int | None:
    """Insert or return existing competitor id."""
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


@db_call()
def save_posts(conn, run_id: int, competitor_id: int, posts: list):
    if not posts:
        return
    rows = [
        (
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
            p.get("timestamp") or None,
        )
        for p in posts
    ]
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


@db_call()
def save_competitor_analysis(conn, run_id: int, competitor_id: int, analysis: dict):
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


@db_call()
def save_hooks(conn, run_id: int, competitor_id: int, hooks: list):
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
        for h in hooks or []
        if h.get("text")
    ]
    if not rows:
        return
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


@db_call()
def save_tools(conn, run_id: int, competitor_id: int, tools: list):
    rows = [
        (
            run_id,
            competitor_id,
            (t.get("name") or "")[:200],
            (t.get("use_case") or "")[:500],
            (t.get("context") or "")[:500],
        )
        for t in tools or []
        if t.get("name")
    ]
    if not rows:
        return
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
