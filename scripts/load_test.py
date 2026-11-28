"""Small load test (Phase 7): 50 synthetic families against the running stack, through the web
proxy exactly as a browser reaches the API. Run: `make load-test` (inside the api-test image).

Setup: 50 guardians sign up, consent and add a synthetic child; each guardian also opens kid
mode in a second client and starts a text lesson. Then for DURATION seconds 50 concurrent
virtual users run: 25 guardians (report + child list + health) and 25 children (lesson state,
answer turns, continue), each with a short think time. Prints a Markdown table of RPS and
p50/p95/p99 per endpoint, the error count (5xx and transport errors) and the 429 count.
"""

import asyncio
import os
import random
import statistics
import time
import uuid
from collections import defaultdict

import httpx

BASE = os.environ.get("LOAD_BASE_URL", "http://web:3000")
FAMILIES = int(os.environ.get("LOAD_FAMILIES", "50"))
DURATION = float(os.environ.get("LOAD_SECONDS", "60"))
THINK = (0.2, 0.6)
LESSON = "math.c6.fractions.o3-add-unlike.lesson"
PASSWORD = "load-test-password-123"

latency: dict[str, list[float]] = defaultdict(list)
status: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
errors: dict[str, int] = defaultdict(int)


def csrf(c: httpx.AsyncClient) -> dict[str, str]:
    return {"X-CSRF-Token": c.cookies.get("bg_csrf") or ""}


async def call(c: httpx.AsyncClient, name: str, method: str, url: str, **kw: object) -> httpx.Response | None:
    start = time.perf_counter()
    try:
        r = await c.request(method, url, **kw)  # type: ignore[arg-type]
    except httpx.HTTPError:
        errors[name] += 1
        return None
    latency[name].append((time.perf_counter() - start) * 1000)
    status[name][r.status_code] += 1
    if r.status_code >= 500:
        errors[name] += 1
    return r


async def family() -> tuple[httpx.AsyncClient, httpx.AsyncClient, str, str]:
    g = httpx.AsyncClient(base_url=BASE, timeout=30)
    email = f"load-{uuid.uuid4().hex[:10]}@example.test"
    for _ in range(30):  # the service-wide signup cap may make us wait (SAFE-04)
        r = await g.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
        if r.status_code != 429:
            break
        await asyncio.sleep(2)
    r.raise_for_status()
    version = (await g.get("/api/consent/current")).json()["version"]
    (await g.post("/api/consent", json={"version": version}, headers=csrf(g))).raise_for_status()
    child = (
        await g.post(
            "/api/students",
            json={"display_name": "Load Child (synthetic)", "grade": 6, "subjects": ["mathematics"],
                  "preferred_locale": "en-IN", "goals": []},
            headers=csrf(g),
        )
    ).json()["id"]
    kid = httpx.AsyncClient(base_url=BASE, timeout=30)
    (await kid.post("/api/auth/login", json={"email": email, "password": PASSWORD})).raise_for_status()
    (await kid.post(f"/api/students/{child}/session", headers=csrf(kid))).raise_for_status()
    sid = (await kid.post("/api/lessons", json={"lesson_id": LESSON, "locale": "en-IN"}, headers=csrf(kid))).json()["session_id"]
    return g, kid, child, sid


async def guardian_user(g: httpx.AsyncClient, child: str, until: float) -> None:
    while time.monotonic() < until:
        await call(g, "GET /api/students/{id}/report", "GET", f"/api/students/{child}/report")
        await call(g, "GET /api/students", "GET", "/api/students")
        await call(g, "GET /api/health", "GET", "/api/health")
        await asyncio.sleep(random.uniform(*THINK))  # noqa: S311


async def child_user(kid: httpx.AsyncClient, sid: str, until: float) -> None:
    while time.monotonic() < until:
        await call(kid, "GET /api/lessons/{id}", "GET", f"/api/lessons/{sid}")
        await call(kid, "POST /api/lessons/{id}/control", "POST", f"/api/lessons/{sid}/control",
                   json={"action": "next"}, headers=csrf(kid))
        await call(kid, "POST /api/lessons/{id}/turn", "POST", f"/api/lessons/{sid}/turn",
                   json={"text": random.choice(["3/4", "two sixths", "5/6"]),  # noqa: S311
                         "attempt_key": uuid.uuid4().hex[:16]}, headers=csrf(kid))
        await asyncio.sleep(random.uniform(*THINK))  # noqa: S311


def pct(values: list[float], p: float) -> float:
    return statistics.quantiles(values, n=100)[p - 1] if len(values) > 1 else (values or [0])[0]


async def main() -> None:
    t0 = time.monotonic()
    fams = []
    for i in range(0, FAMILIES, 10):  # setup in small batches
        fams += await asyncio.gather(*(family() for _ in range(min(10, FAMILIES - i))))
    setup = time.monotonic() - t0
    until = time.monotonic() + DURATION
    half = len(fams) // 2
    await asyncio.gather(
        *(guardian_user(g, child, until) for g, _, child, _ in fams[:half]),
        *(child_user(kid, sid, until) for _, kid, _, sid in fams[half:]),
    )
    print(f"setup: {FAMILIES} families in {setup:.1f} s; run: {len(fams)} concurrent users for {DURATION:.0f} s via {BASE}\n")
    print("| Endpoint | Requests | RPS | p50 ms | p95 ms | p99 ms | 5xx/transport errors | 429 | Other statuses |")
    print("|---|---|---|---|---|---|---|---|---|")
    total = 0
    for name in sorted(latency):
        v = latency[name]
        total += len(v)
        codes = status[name]
        other = ", ".join(f"{k}×{n}" for k, n in sorted(codes.items()) if k not in (200, 201, 204, 429))
        print(f"| `{name}` | {len(v)} | {len(v) / DURATION:.1f} | {pct(v, 50):.0f} | {pct(v, 95):.0f} | "
              f"{pct(v, 99):.0f} | {errors[name]} | {codes.get(429, 0)} | {other or '-'} |")
    print(f"\ntotal: {total} requests, {total / DURATION:.1f} RPS, errors {sum(errors.values())}, "
          f"429s {sum(c.get(429, 0) for c in status.values())}")
    for g, kid, _, _ in fams:
        await g.aclose()
        await kid.aclose()


if __name__ == "__main__":
    asyncio.run(main())
