"""Container healthcheck: exit 0 only if this worker's heartbeat key is present in Redis."""

import os
import sys

from redis import Redis

from worker.main import HEARTBEAT_KEY


def main() -> int:
    try:
        client = Redis.from_url(
            os.environ.get("REDIS_URL", "redis://redis:6379/0"), socket_timeout=2
        )
        return 0 if client.exists(HEARTBEAT_KEY) else 1
    except Exception:
        return 1


if __name__ == "__main__":
    sys.exit(main())
