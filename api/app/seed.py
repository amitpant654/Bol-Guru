"""Idempotent seed entry point, run by the one-shot `migrate` service after migrations.

Phase 0 defines no seed data (demo accounts and content arrive in Phase 1), so this only
logs that fact. It exits 0, and running it repeatedly changes nothing.
"""

import logging

from app.config import settings
from app.logs import configure_logging


def main() -> None:
    configure_logging(settings.log_level)
    logging.getLogger("app.seed").info("no seed data defined in Phase 0; nothing to do")


if __name__ == "__main__":
    main()
