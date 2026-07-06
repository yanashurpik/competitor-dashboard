"""Weekly briefs: saving, history, and anti-repetition context for Claude."""

import json
from datetime import date as date_type

from psycopg2.extras import execute_values

from .connection import db_call


@db_call(default=None)
def save_weekly_brief(conn, run_id: int, brief: dict) -> int | None:
    """Save brief and its carousel ideas as a NEW row each call. The dashboard reads
    the latest brief by created_at, so each Generate Brief click produces a fresh,
    independently-saved brief instead of overwriting."""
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


@db_call(default=list)
def get_recent_briefs(conn, limit: int = 10) -> list:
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


@db_call(default="")
def get_previous_briefs_context(conn, exclude_run_id=None, limit: int = 4) -> str:
    """Return a plain-text summary of the last N briefs — TLDR, opportunity gaps,
    trending hooks, and every carousel idea that was already proposed. Claude uses
    this to avoid repeating prior weeks' angles."""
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
