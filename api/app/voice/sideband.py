"""The sideband WebSocket for one live call (VOICE-05..08, OBS-01, SAFE-04 session cap).

One worker owns a call at a time (Redis lease). Tool calls run here and only here: arguments are
validated and authorized by app/tutor/tools.py, and the answer graded is the provider's input
transcription captured on this socket (VOICE-08), never the model's paraphrase. Event names and
fields: docs/research/openai-realtime.md §B, §C, §I.
"""

import asyncio
import contextlib
import json
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import websockets
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.grading.numbers import Lexicon, intent, language_request
from app.models import LessonSession
from app.tutor import service, tools
from app.tutor.engine import State
from app.voice import cost, realtime

log = logging.getLogger("app.voice.sideband")
LEASE_MS = 15_000
LEASE_RENEW_S = 5.0
TRANSCRIPT_WAIT_S = 3.0
DEDUP_TTL_S = 3600
OPENING = (
    "Start now: call get_lesson_context, say its text, then call get_next_question with purpose "
    '"diagnostic" and ask what it returns.'
)


class CallRunner:
    def __init__(
        self,
        cfg: Settings,
        redis: Redis,
        sessions: async_sessionmaker[AsyncSession],
        session_id: uuid.UUID,
        call_id: str,
        *,
        http_transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cfg, self.redis, self.sessions = cfg, redis, sessions
        self.session_id, self.call_id = session_id, call_id
        self.http_transport, self.clock = http_transport, clock
        self.lease_key = f"voice:lease:{call_id}"
        self.token = uuid.uuid4().hex
        self.transcripts: dict[str, str | None] = {}  # item_id -> text, None when it failed
        self.arrived: dict[str, asyncio.Event] = {}
        self.user_items: list[str] = []
        self.mode = "TEACHING"
        self.usage: dict[str, Any] = {}
        self.tool_rtt_ms: list[float] = []
        self.ws: Any = None
        self.send_lock = asyncio.Lock()
        self.tool_lock = asyncio.Lock()  # tools for one session run one at a time
        self.tasks: set[asyncio.Task[None]] = set()

    # ---------------------------------------------------------------- lifecycle

    async def run(self, connect: Any = websockets.connect) -> str:
        if not await self.redis.set(self.lease_key, self.token, nx=True, px=LEASE_MS):
            return "lease_held"  # another worker owns this call (VOICE-05)
        outcome = "closed"
        try:
            async with self.sessions() as db:
                sess = await db.get(LessonSession, self.session_id)
                if sess is None or sess.call_id != self.call_id:
                    return "unknown_session"
                self.mode = State.model_validate(sess.state).mode
                started = sess.started_at
            headers = {
                "Authorization": f"Bearer {self.cfg.openai_key}",
                "OpenAI-Safety-Identifier": await self._safety_id(),
            }
            url = realtime.sideband_url(self.cfg, self.call_id)
            async with connect(url, additional_headers=headers, open_timeout=10) as ws:
                self.ws = ws
                jobs = [
                    asyncio.create_task(self._reader()),
                    asyncio.create_task(self._commands()),
                    asyncio.create_task(self._renew_lease()),
                    asyncio.create_task(self._session_cap(started.timestamp())),
                ]
                await self._open()
                done, pending = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                for job in pending:
                    job.cancel()
                for job in done:
                    if (exc := job.exception()) is not None:
                        outcome = f"error:{type(exc).__name__}"
                if self.tasks:
                    await asyncio.wait(self.tasks, timeout=TRANSCRIPT_WAIT_S + 5)
        except (OSError, websockets.WebSocketException) as exc:
            outcome = f"connect_failed:{type(exc).__name__}"
        finally:
            await self._save_metrics()
            if await self.redis.get(self.lease_key) == self.token.encode():
                await self.redis.delete(self.lease_key)
        log.info(
            "sideband finished", extra={"session_id": str(self.session_id), "outcome": outcome}
        )
        return outcome

    async def _safety_id(self) -> str:
        async with self.sessions() as db:
            sess = await db.get(LessonSession, self.session_id)
            return realtime.safety_identifier(self.cfg, str(sess.student_id if sess else ""))

    async def _open(self) -> None:
        """The tutor speaks first: greet with the authored line, then let the engine lead."""
        await self._send(
            {
                "type": "response.create",
                "response": {"instructions": await self._instructions(OPENING)},
            }
        )

    async def _renew_lease(self) -> None:
        while True:
            await asyncio.sleep(LEASE_RENEW_S)
            if await self.redis.get(self.lease_key) != self.token.encode():
                raise RuntimeError("lease lost")
            await self.redis.pexpire(self.lease_key, LEASE_MS)

    async def _session_cap(self, started_epoch: float) -> None:
        """SAFE-04: end the call at VOICE_MAX_SESSION_MINUTES with a checkpoint."""
        remaining = started_epoch + self.cfg.voice_max_session_minutes * 60 - time.time()
        await asyncio.sleep(max(0.0, remaining))
        await self._dispatch("end_lesson", json.dumps({"reason": "timeout"}), None)
        await realtime.hangup(self.cfg, self.call_id, self.http_transport)

    async def _send(self, event: dict[str, Any]) -> None:
        async with self.send_lock:
            await self.ws.send(json.dumps(event, ensure_ascii=False))

    # ---------------------------------------------------------------- provider events

    async def _reader(self) -> None:
        async for raw in self.ws:
            event = json.loads(raw)
            kind = event.get("type")
            if kind == "input_audio_buffer.speech_started":
                item = str(event.get("item_id", ""))
                if item and item not in self.user_items:
                    self.user_items.append(item)
                    self.arrived.setdefault(item, asyncio.Event())
            elif kind == "conversation.item.input_audio_transcription.completed":
                item = str(event.get("item_id", ""))
                self.transcripts[item] = str(event.get("transcript", ""))
                self.arrived.setdefault(item, asyncio.Event()).set()
                cost.add_transcription_usage(self.usage, event.get("usage") or {})
                self._spawn(self._maybe_stop(self.transcripts[item] or ""))
            elif kind == "conversation.item.input_audio_transcription.failed":
                item = str(event.get("item_id", ""))
                self.transcripts[item] = None
                self.arrived.setdefault(item, asyncio.Event()).set()
            elif kind == "response.function_call_arguments.done":
                self._spawn(self._tool_call(event, self.clock()))
            elif kind == "response.done":
                usage = (event.get("response") or {}).get("usage")
                if usage:
                    cost.add_response_usage(self.usage, usage)
            elif kind == "error":
                err = event.get("error") or {}
                log.warning(
                    "provider error",
                    extra={
                        "session_id": str(self.session_id),
                        "type": err.get("type"),
                        "code": err.get("code"),
                    },
                )

    def _spawn(self, coro: Any) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _latest_transcript(self) -> tools.Transcript | None:
        if not self.user_items:
            return None
        item = self.user_items[-1]
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self.arrived[item].wait(), TRANSCRIPT_WAIT_S)
        text_ = self.transcripts.get(item)
        return tools.Transcript(item, text_) if text_ else None

    async def _tool_call(self, event: dict[str, Any], received: float) -> None:
        call_id = str(event.get("call_id", ""))
        # Duplicate delivery of the same provider call: run it once (ADR-0006 §5).
        if not await self.redis.set(
            f"voice:fc:{self.call_id}:{call_id}", "1", nx=True, ex=DEDUP_TTL_S
        ):
            return
        name = str(event.get("name", ""))
        needs_words = name in ("evaluate_answer", "find_reviewed_answer")  # VOICE-08
        transcript = await self._latest_transcript() if needs_words else None
        result = await self._dispatch(name, str(event.get("arguments") or "{}"), transcript)
        await self._send(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": json.dumps(result, ensure_ascii=False),
                },
            }
        )
        await self._sync_mode(result)
        await self._send({"type": "response.create"})
        self.tool_rtt_ms.append(round((self.clock() - received) * 1000, 1))

    async def _dispatch(
        self, name: str, args: str, transcript: tools.Transcript | None
    ) -> dict[str, Any]:
        async with self.tool_lock, self.sessions() as db:
            try:
                return await tools.dispatch(
                    db,
                    self.redis,
                    self.cfg,
                    self.session_id,
                    "student_lesson",
                    name,
                    args,
                    transcript,
                )
            except Exception as exc:  # the model must always get an output, never an invented one
                log.exception(
                    "tool failed",
                    extra={"session_id": str(self.session_id), "error": type(exc).__name__},
                )
                await db.rollback()
                return {"error": "internal_error"}

    async def _sync_mode(self, result: dict[str, Any]) -> None:
        """ENG-02: TEACHING and ASSESSMENT use different instructions (session.update)."""
        mode = result.get("mode")
        if mode not in ("TEACHING", "ASSESSMENT") or mode == self.mode:
            return
        self.mode = mode
        await self._send(
            {
                "type": "session.update",
                "session": {"type": "realtime", "instructions": await self._instructions()},
            }
        )

    async def _sync_language(self) -> None:
        """After a switch, the tutor speaks the new language (voice can't change mid-call)."""
        await self._send(
            {
                "type": "session.update",
                "session": {"type": "realtime", "instructions": await self._instructions()},
            }
        )

    async def _instructions(self, extra: str = "") -> str:
        async with self.sessions() as db:
            sess = await db.get(LessonSession, self.session_id)
            assert sess is not None
            locale = State.model_validate(sess.state).locale
            deflection = service.ui_text(await service.packs(db), locale, "deflection")
        base = realtime.instructions(
            locale, "ASSESSMENT" if self.mode == "ASSESSMENT" else "TEACHING", deflection
        )
        return f"{base}\n\n{extra}" if extra else base

    async def _maybe_stop(self, said: str) -> None:
        """Deterministic checks on the child's own words, even if the model doesn't act:
        "bas karo" checkpoints (ENG-06); "Hindi mein samjhao" switches language (SCN-LANG-01).
        The transcription's detected language is never used (LANG-04)."""
        async with self.sessions() as db:
            lex = Lexicon.from_packs((await service.packs(db)).values())
            target = language_request(said, lex)
            if target is not None:
                sess = await db.get(LessonSession, self.session_id)
                assert sess is not None
                async with self.tool_lock:
                    r = await service.switch_locale(db, self.redis, sess, target)
                lines = " ".join(tools.say_lines(r.view))
                if r.switched:
                    await self._sync_language()
                await self._send(
                    {
                        "type": "response.create",
                        "response": {
                            "instructions": await self._instructions(
                                f"The child asked for another language. Say only: {lines}"
                            )
                        },
                    }
                )
                return
        if intent(said, lex) != "stop":
            return
        result = await self._dispatch("end_lesson", json.dumps({"reason": "child_requested"}), None)
        lines = " ".join(result.get("say", []))
        await self._send(
            {
                "type": "response.create",
                "response": {
                    "instructions": await self._instructions(
                        f"The child asked to stop. Say only: {lines}"
                    )
                },
            }
        )

    # ---------------------------------------------------------------- on-screen controls

    async def _commands(self) -> None:
        """ADR-0006 §3: controls pressed on screen, published by the API after the engine ran."""
        pubsub = self.redis.pubsub()
        await pubsub.subscribe(f"voice:{self.session_id}:cmd")
        try:
            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg is None:
                    continue
                cmd = json.loads(msg["data"])
                action = cmd.get("action")
                if action == "stop":
                    await realtime.hangup(self.cfg, self.call_id, self.http_transport)
                    return
                if action == "pause":
                    continue  # the browser mutes the mic and cancels playback itself
                v = service.View.model_validate(cmd["view"])
                await self._sync_mode({"mode": v.tutor_mode})
                if action == "locale":
                    await self._sync_language()
                lines = " ".join(tools.say_lines(v))
                await self._send(
                    {
                        "type": "response.create",
                        "response": {
                            "instructions": await self._instructions(
                                f"The child pressed '{action}' on screen. "
                                f"Say only this authored text: {lines}"
                            )
                        },
                    }
                )
        finally:
            await pubsub.unsubscribe()
            await pubsub.aclose()  # type: ignore[no-untyped-call]  # redis-py stub gap

    # ---------------------------------------------------------------- metrics

    async def _save_metrics(self) -> None:
        """OBS-01/02: usage, cost and tool round-trips, merged into lesson_sessions.metrics."""
        price: float | None = None
        with contextlib.suppress(OSError):
            price = cost.cost_usd(
                cost.pricing(self.cfg.pricing_file),
                self.cfg.openai_realtime_model,
                self.cfg.openai_transcribe_model,
                self.usage,
            )
        patch = {
            "usage": self.usage,
            "cost_usd": price,
            "tool_rtt_ms": self.tool_rtt_ms,
            "pricing_file": self.cfg.pricing_file,
        }
        async with self.sessions() as db:
            await db.execute(
                text(
                    "UPDATE lesson_sessions SET metrics = metrics || CAST(:p AS jsonb) "
                    "WHERE id = :id"
                ),
                {"p": json.dumps(patch), "id": self.session_id},
            )
            await db.commit()


async def attach_loop(
    cfg: Settings, redis: Redis, sessions: async_sessionmaker[AsyncSession], stop: asyncio.Event
) -> None:
    """Worker loop: take queued calls (app/routers/voice.py) and run one sideband per call."""
    running: set[asyncio.Task[str]] = set()
    while not stop.is_set():
        item = await redis.blpop(["voice:attach"], timeout=2)
        if item is None:
            continue
        job = json.loads(item[1])
        runner = CallRunner(cfg, redis, sessions, uuid.UUID(job["session_id"]), job["call_id"])
        task = asyncio.create_task(runner.run())
        running.add(task)
        task.add_done_callback(running.discard)
    for task in running:
        task.cancel()
