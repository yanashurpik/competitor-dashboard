"""Connection handling + the shared error-handling wrapper every query uses."""

import functools
import logging
import os

import psycopg2

log = logging.getLogger("db")
if not log.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s [%(name)s] %(message)s", "%H:%M:%S")
    )
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def get_conn():
    """Open a new connection from DATABASE_URL, or None when unset/unreachable."""
    url = os.getenv("DATABASE_URL", "")
    if not url:
        return None
    try:
        return psycopg2.connect(url)
    except Exception as e:
        log.error(f"Connection failed: {e}")
        return None


def db_call(default=None):
    """Decorator for DB helpers. The wrapped function receives an open connection
    as its first argument; the public signature stays connection-free.

    Handles the boilerplate every helper repeated: open the connection, log any
    exception under the function's name, always close, and return `default`
    (called if callable, e.g. list/dict) when the DB is unreachable or errors.
    """
    def resolve():
        return default() if callable(default) else default

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            conn = get_conn()
            if conn is None:
                return resolve()
            try:
                return fn(conn, *args, **kwargs)
            except Exception as e:
                log.error(f"{fn.__name__} error: {e}")
                return resolve()
            finally:
                conn.close()
        return wrapper
    return decorator
