"""Console loggers for the web layer — one per route domain, named app.<domain>."""

import logging

_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"


def get_logger(domain: str) -> logging.Logger:
    logger = logging.getLogger(f"app.{domain}")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT, "%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger
