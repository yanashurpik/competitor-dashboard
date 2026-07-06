"""Hook Bank — manually saved viral hooks with niche/type facets."""

from .connection import db_call

_HB_COLUMNS = "id, url, creator_handle, view_count, hook_text, template, hook_type, niche, saved_at"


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


@db_call(default=None)
def save_hook_bank_entry(conn, data: dict) -> dict | None:
    with conn:
        with conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO hook_bank
                  (url, creator_handle, view_count, hook_text, template, hook_type, niche)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING {_HB_COLUMNS}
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


@db_call(default=list)
def list_hook_bank(conn, niche: str = None, hook_type: str = None, sort: str = "views") -> list:
    with conn.cursor() as cur:
        clauses, params = [], []
        if niche:
            clauses.append("niche = %s")
            params.append(niche)
        if hook_type:
            clauses.append("hook_type = %s")
            params.append(hook_type)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        order = "view_count DESC NULLS LAST" if sort == "views" else "saved_at DESC"
        cur.execute(
            f"SELECT {_HB_COLUMNS} FROM hook_bank {where} ORDER BY {order}",
            params,
        )
        return [_hook_bank_row(r) for r in cur.fetchall()]


@db_call(default=False)
def delete_hook_bank_entry(conn, entry_id: int) -> bool:
    with conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM hook_bank WHERE id = %s", (entry_id,))
            return cur.rowcount > 0


@db_call(default=lambda: {"niches": [], "hook_types": []})
def get_hook_bank_facets(conn) -> dict:
    """Return distinct niches and hook_types for filter dropdowns."""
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
