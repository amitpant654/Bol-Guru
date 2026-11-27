# Phase 0 metrics

Measured 2026-11-27 on the development host: macOS (Darwin 25.5.0) on arm64, Docker Engine 29.5.2, Compose v5.1.3, a VM with 8 CPUs and about 4 GB RAM.

| Metric | Value | How |
|---|---|---|
| `docker compose down -v && up --build --wait`, all services healthy | **23 s** | Wall clock, with images already in the local build cache. |
| Clean-tree cold build: `build --no-cache` then `up --wait` | **43 s** build + **20 s** up = **63 s** | Exactly the staged file set exported with `git checkout-index` to an empty dir, with no `.env`. Base images were already pulled; first-time image pulls add network-dependent time. |
| `GET :8000/api/health` latency | p50 **3.5 ms**, p95 **5.5 ms** (n=30) | `curl` `time_total`. Runs real `SELECT 1`, Redis `PING` and a heartbeat read. |
| `GET :3000/api/health` through the Next.js rewrite | p50 **4.4 ms**, p95 **7.4 ms** (n=30) | as above |
| `GET :3000/`, the server-rendered status page | p50 **11.7 ms**, p95 **23.0 ms** (n=30) | as above |
| Test durations | API pytest 0.5 s (8 tests), worker 0.1 s (1), Vitest 1.2 s (3), Playwright 1.8 s (4) | Tool output from `make check` and `make test-e2e` |

## Not measured
- **Voice latency (time to first audio, turn latency, tool round-trip):** not measured, because voice isn't built until Phase 2 and no key is configured.
- **Cost:** not measured, because no provider calls are made in Phase 0. Prices are recorded in `config/pricing.yaml` for later phases.
- **Quality (OBS-03 eval sets):** not measured, because the eval sets arrive with the features they measure. `evals/` is empty.
