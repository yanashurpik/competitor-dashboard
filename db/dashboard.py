"""Read helpers that feed the dashboard frontend and brief generation."""

from .connection import db_call


def _dedupe_hooks(rows, to_hook) -> list:
    """Case-insensitively dedupe hook rows (text in column 0) and map each
    surviving row to a dict via to_hook(row, truncated_text)."""
    hooks = []
    seen: set = set()
    for row in rows:
        text = (row[0] or "")[:120]
        key = text.lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        hooks.append(to_hook(row, text))
    return hooks


@db_call(default=dict)
def get_dashboard_data(conn) -> dict:
    """Return everything the dashboard frontend needs, from the latest run."""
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
        hooks = _dedupe_hooks(cur.fetchall(), lambda row, text: {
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


@db_call(default=None)
def get_competitor_report(conn, handle: str) -> dict | None:
    """Return full competitor analysis for a handle, from the latest run."""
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
        hooks = _dedupe_hooks(cur.fetchall(), lambda row, text: {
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


@db_call(default=list)
def get_hooks_history(conn, limit: int = 100) -> list:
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


@db_call(default=lambda: ({}, None))
def get_latest_run_analyses(conn) -> tuple:
    """Return (all_data dict, run_id) from the latest run, for brief-only generation."""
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
