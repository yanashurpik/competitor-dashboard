"""Content Planner ideas CRUD."""

from datetime import date as date_type

from .connection import db_call

ALLOWED_PLANNER_TYPES = {"Reel", "Carousel", "Story", "Static"}

_IDEA_COLUMNS = "id, idea_date, idea_text, idea_type, notes"


def _row_to_idea(row) -> dict:
    """Map an (id, idea_date, idea_text, idea_type, notes) row to the JSON shape the frontend expects."""
    return {
        "id": row[0],
        "date": row[1].isoformat() if isinstance(row[1], date_type) else str(row[1]),
        "text": row[2],
        "type": row[3],
        "notes": row[4] or "",
    }


@db_call(default=list)
def list_planner_ideas(conn) -> list:
    """Return all planner ideas, ordered by date asc then created_at asc."""
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_IDEA_COLUMNS} FROM planner_ideas ORDER BY idea_date ASC, created_at ASC"
        )
        return [_row_to_idea(r) for r in cur.fetchall()]


@db_call(default=None)
def create_planner_idea(conn, idea_date: str, idea_text: str, idea_type: str, notes: str = "") -> dict | None:
    """Insert a new planner idea. Returns the saved row, or None on failure."""
    if idea_type not in ALLOWED_PLANNER_TYPES:
        idea_type = "Reel"
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO planner_ideas (idea_date, idea_text, idea_type, notes) "
                "VALUES (%s, %s, %s, %s) "
                f"RETURNING {_IDEA_COLUMNS}",
                (idea_date, idea_text, idea_type, notes or ""),
            )
            return _row_to_idea(cur.fetchone())


@db_call(default=None)
def update_planner_idea(conn, idea_id: int, idea_date: str, idea_text: str, idea_type: str, notes: str = "") -> dict | None:
    """Update an existing planner idea. Returns the new row, or None if not found / on failure."""
    if idea_type not in ALLOWED_PLANNER_TYPES:
        idea_type = "Reel"
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE planner_ideas "
                "SET idea_date = %s, idea_text = %s, idea_type = %s, notes = %s, updated_at = NOW() "
                "WHERE id = %s "
                f"RETURNING {_IDEA_COLUMNS}",
                (idea_date, idea_text, idea_type, notes or "", idea_id),
            )
            row = cur.fetchone()
            return _row_to_idea(row) if row else None


@db_call(default=False)
def delete_planner_idea(conn, idea_id: int) -> bool:
    """Delete a planner idea by id. Returns True if a row was deleted."""
    with conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM planner_ideas WHERE id = %s", (idea_id,))
            return cur.rowcount > 0
