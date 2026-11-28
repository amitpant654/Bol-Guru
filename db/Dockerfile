# Postgres + pgvector (DEP-01), pinned by digest (docs/research/security.md §F), with the Debian
# security fixes Trivy reported for the upstream build (`make audit`, ADR-0011). It runs as the
# `postgres` user from the start, so the entrypoint never needs gosu (whose Go runtime carried
# the remaining findings) and gosu is removed.
FROM pgvector/pgvector:0.8.7-pg18-trixie@sha256:ab49524d18df7200b74ac9a475e1db6297fc1eb57da4c214c63d10ecc4b754fa
RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade \
       libgssapi-krb5-2 libk5crypto3 libkrb5-3 libkrb5support0 libzstd1 zstd zlib1g \
    && apt-get clean && find /var/lib/apt/lists -mindepth 1 -delete \
    && rm /usr/local/bin/gosu
USER postgres
