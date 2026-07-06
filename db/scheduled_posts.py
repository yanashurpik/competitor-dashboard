"""Scheduled posts (Zernio publishing queue) CRUD."""

from .connection import db_call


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


@db_call(default=None)
def save_scheduled_post(conn, data: dict) -> dict | None:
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


@db_call(default=list)
def list_scheduled_posts(conn) -> list:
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


@db_call(default=False)
def delete_scheduled_post(conn, post_id: int) -> bool:
    with conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM scheduled_posts WHERE id = %s", (post_id,))
            return cur.rowcount > 0


@db_call()
def update_scheduled_post_status(conn, post_id: int, status: str, zernio_post_id: str = None):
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
