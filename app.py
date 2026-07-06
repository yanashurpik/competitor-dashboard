"""FrameGen Studio dashboard — Flask app factory.

Endpoints live in routes/ (one blueprint per domain).
Interactive API docs: http://localhost:<PORT>/docs
"""

import logging
import os
import time

from dotenv import load_dotenv

# Load .env before anything reads keys — absolute path and override=True so
# Flask's reloader can't strip it.
_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_ENV_PATH, override=True)

# Fallback: parse .env manually if dotenv silently failed
if not os.getenv("ANTHROPIC_API_KEY") and os.path.exists(_ENV_PATH):
    with open(_ENV_PATH) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _, _v = _line.partition("=")
                os.environ.setdefault(_k.strip(), _v.strip())

from flask import Flask, request

import db
from routes import register_routes
from routes.logging_utils import get_logger

log = get_logger("http")

# High-frequency noise: static assets and the 1s job-status polling loop.
_QUIET_PREFIXES = ("/static/", "/api/job/")


def create_app() -> Flask:
    app = Flask(__name__)
    db.init_db()
    register_routes(app)

    # The access log below replaces werkzeug's per-request line (and adds duration).
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    @app.before_request
    def _start_timer():
        request._t0 = time.perf_counter()

    @app.after_request
    def _log_request(response):
        if not request.path.startswith(_QUIET_PREFIXES):
            ms = (time.perf_counter() - getattr(request, "_t0", time.perf_counter())) * 1000
            log.info(f"{request.method} {request.path} → {response.status_code} ({ms:.0f}ms)")
        return response

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5555))
    print("\n  FrameGen Studio — Intelligence Dashboard")
    print(f"  Dashboard: http://localhost:{port}")
    print(f"  API docs:  http://localhost:{port}/docs\n")
    app.run(debug=True, port=port, host="0.0.0.0")
