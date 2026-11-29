"""Logging setup (Phase 6 D6).

One shared setup so every module logs the same way. Uvicorn keeps
its own access logs; this configures the application's logger.
"""

import logging


def setup_logging() -> logging.Logger:
    """Configure the root logger and return the app logger."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    return logging.getLogger("sda")
