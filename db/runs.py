"""Scrape/analysis run bookkeeping."""

from .connection import db_call


@db_call(default=None)
def create_run(conn, brief_date: str, competitors_analyzed: int = 0) -> int | None:
    """Insert a run row and return its id."""
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO runs (brief_date, competitors_analyzed) VALUES (%s, %s) RETURNING id",
                (brief_date, competitors_analyzed),
            )
            return cur.fetchone()[0]


@db_call()
def update_run(conn, run_id: int, competitors_analyzed: int):
    if not run_id:
        return
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE runs SET competitors_analyzed = %s WHERE id = %s",
                (competitors_analyzed, run_id),
            )
