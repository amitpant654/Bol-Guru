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
import random
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import websockets
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import parent_tools
from app.audit import audit
from app.config import Settings
from app.grading.numbers import Lexicon, figures, intent, language_request
from app.models import LessonSession, ParentSession
from app.tutor import service, tools
from app.tutor.engine import Pause, State
from app.voice import cost, realtime

log = logging.getLogger("app.voice.sideband")
LEASE_MS = 15_000
LEASE_RENEW_S = 5.0
TRANSCRIPT_WAIT_S = 3.0
DEDUP_TTL_S = 3600
SILENCE_TICK_S = 0.5
OPENING = (
    "Start now: call get_lesson_context. If it supplies a current teaching block, explain its "
    "idea conversationally under the teaching guidance before moving on. If it supplies an "
    "unanswered question, ask that question exactly. Only at the greeting with no current "
    'block or question, call get_next_question with purpose "diagnostic" and ask its question.'
)


class CallRunner:
    """A `student_lesson` call. ParentCallRunner (below) handles `parent_assistant` calls."""

    table = "lesson_sessions"
    events_prefix = "lesson"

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
        self.heard_at: dict[str, datetime] = {}  # item_id -> when the speaker started
        self.mode = "TEACHING"
        self.usage: dict[str, Any] = {}
        self.tool_rtt_ms: list[float] = []
        self.ws: Any = None
        self.opened = False
        self.reconnects = 0
        self.logprob: dict[str, float] = {}  # item_id -> mean token logprob (REL-02)
        self.last_activity = clock()  # REL-03 silence clock
        self.responding = False
        self.prompted = False
        self.question_waiting: str | None = None  # REL-04: question a response should read
        self.reading: dict[str, str] = {}  # response_id -> question_id being read
        self.interrupted: set[str] = set()  # questions whose reading was cut short
        self.send_lock = asyncio.Lock()
        self.tool_lock = asyncio.Lock()  # tools for one session run one at a time
        self.tasks: set[asyncio.Task[None]] = set()

    # ---------------------------------------------------------------- lifecycle

    async def run(self, connect: Any = websockets.connect) -> str:
        if not await self.redis.set(self.lease_key, self.token, nx=True, px=LEASE_MS):
            return "lease_held"  # another worker owns this call (VOICE-05)
        outcome = "closed"
        background: list[asyncio.Task[None]] = []
        try:
            started = await self._load()
            if started is None:
                return "unknown_session"
            headers = {
                "Authorization": f"Bearer {self.cfg.openai_key}",
                "OpenAI-Safety-Identifier": await self._safety_id(),
            }
            url = realtime.sideband_url(self.cfg, self.call_id)
            background = [
                asyncio.create_task(self._silence_watch()),
                asyncio.create_task(self._commands()),
                asyncio.create_task(self._renew_lease()),
                asyncio.create_task(self._session_cap(started.timestamp())),
            ]
            outcome = await self._connect_loop(connect, url, headers, background)
            if self.tasks:
                await asyncio.wait(self.tasks, timeout=TRANSCRIPT_WAIT_S + 5)
        finally:
            for job in background:
                job.cancel()
            await self._save_metrics()
            await self._finish()
            if await self.redis.get(self.lease_key) == self.token.encode():
                await self.redis.delete(self.lease_key)
        log.info(
            "sideband finished", extra={"session_id": str(self.session_id), "outcome": outcome}
        )
        return outcome

    async def _load(self) -> datetime | None:
        """The session row's start time, or None if it isn't this call's session."""
        async with self.sessions() as db:
            sess = await db.get(LessonSession, self.session_id)
            if sess is None or sess.call_id != self.call_id:
                return None
            self.mode = State.model_validate(sess.state).mode
            return sess.started_at

    async def _finish(self) -> None:
        """Lesson sessions are ended by the engine (end_lesson / Stop), not here."""

    async def _connect_loop(
        self, connect: Any, url: str, headers: dict[str, str], background: list[asyncio.Task[None]]
    ) -> str:
        """REL-06: a normal close means the call is over; an abnormal drop is re-attached by
        call_id with backoff for up to VOICE_SIDEBAND_RECOVERY_SECONDS, then ended gracefully
        with a checkpoint (re-attach is undocumented: research H3)."""
        lost_since: float | None = None
        attempt = 0
        while True:
            try:
                async with connect(url, additional_headers=headers, open_timeout=10) as ws:
                    self.ws = ws
                    if lost_since is not None:
                        self.reconnects += 1
                        lost_since, attempt = None, 0
                        await self._status("restored")
                    elif not self.opened:
                        self.opened = True
                        await self._open()
                    reader = asyncio.create_task(self._reader())
                    done, _ = await asyncio.wait(
                        [reader, *background], return_when=asyncio.FIRST_COMPLETED
                    )
                    if reader not in done:  # session cap, stop or lost lease ended the call
                        reader.cancel()
                        job = next(iter(done))
                        exc = job.exception()
                        return f"error:{type(exc).__name__}" if exc else "ended"
                    exc = reader.exception()
                    if exc is None:
                        return "closed"  # the provider closed normally: the call is over
                    if not isinstance(exc, websockets.ConnectionClosedError):
                        return f"error:{type(exc).__name__}"
            except (OSError, websockets.WebSocketException) as exc:
                if not self.opened:
                    return f"connect_failed:{type(exc).__name__}"
            self.ws = None
            now = self.clock()
            if lost_since is None:
                lost_since = now
                await self._status("reconnecting")
            if now - lost_since >= self.cfg.voice_sideband_recovery_seconds:
                await self._give_up()
                return "lost"
            await asyncio.sleep(min(4.0, 0.5 * 2**attempt) + random.uniform(0, 0.25))  # noqa: S311
            attempt += 1

    async def _silence_watch(self) -> None:
        """REL-03: one gentle prompt after N seconds of silence on the child's turn, then an
        auto-pause with a checkpoint after M seconds. Never while the tutor is speaking."""
        while True:
            await asyncio.sleep(SILENCE_TICK_S)
            if self.responding or not self.opened:
                continue
            idle = self.clock() - self.last_activity
            if idle >= self.cfg.voice_silence_pause_seconds:
                async with self.sessions() as db:
                    sess = await db.get(LessonSession, self.session_id)
                    if sess is None or sess.status != "active":
                        return
                    async with self.tool_lock:
                        await service.apply(db, self.redis, sess, Pause())
                await self._status("silence_paused")
                return
            if idle >= self.cfg.voice_silence_prompt_seconds and not self.prompted:
                self.prompted = True
                async with self.sessions() as db:
                    sess = await db.get(LessonSession, self.session_id)
                    locale = State.model_validate(sess.state).locale if sess else "en-IN"
                    line = service.ui_text(await service.packs(db), locale, "silence_prompt")
                await self._send(
                    {
                        "type": "response.create",
                        "response": {
                            "instructions": await self._instructions(
                                f"The child has been quiet. Say only: {line}"
                            )
                        },
                    }
                )

    async def _give_up(self) -> None:
        """REL-06: could not re-attach in time: checkpoint, hang up, and say so honestly."""
        await self._dispatch("end_lesson", json.dumps({"reason": "error"}), None)
        with contextlib.suppress(httpx.HTTPError):
            await realtime.hangup(self.cfg, self.call_id, self.http_transport)
        await self._status("lost")

    async def _status(self, status: str) -> None:
        """Honest voice state for the browser (ADR-0009); never changes the lesson."""
        await self.redis.publish(
            f"{self.events_prefix}:{self.session_id}:events",
            json.dumps(
                {"type": "voice_status", "session_id": str(self.session_id), "status": status}
            ),
        )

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
            if self.ws is None:
                log.warning("send while disconnected", extra={"session_id": str(self.session_id)})
                return
            try:
                await self.ws.send(json.dumps(event, ensure_ascii=False))
            except websockets.ConnectionClosed:
                log.warning("send on a closed sideband", extra={"session_id": str(self.session_id)})

    # ---------------------------------------------------------------- provider events

    async def _reader(self) -> None:
        async for raw in self.ws:
            event = json.loads(raw)
            kind = event.get("type")
            if kind in ("input_audio_buffer.speech_started", "input_audio_buffer.speech_stopped"):
                self.last_activity, self.prompted = self.clock(), False
            if kind == "response.created":
                self.responding = True
                rid = str((event.get("response") or {}).get("id", ""))
                if self.question_waiting and rid:
                    self.reading[rid] = self.question_waiting
            if kind == "input_audio_buffer.speech_started":
                item = str(event.get("item_id", ""))
                if item and item not in self.user_items:
                    self.user_items.append(item)
                    self.heard_at[item] = datetime.now(UTC)
                    self.arrived.setdefault(item, asyncio.Event())
            elif kind == "conversation.item.input_audio_transcription.completed":
                item = str(event.get("item_id", ""))
                self.transcripts[item] = str(event.get("transcript", ""))
                probs = [
                    float(p["logprob"]) for p in (event.get("logprobs") or []) if "logprob" in p
                ]
                if probs:
                    self.logprob[item] = sum(probs) / len(probs)
                self.arrived.setdefault(item, asyncio.Event()).set()
                cost.add_transcription_usage(self.usage, event.get("usage") or {})
                self._spawn(self._maybe_stop(self.transcripts[item] or ""))
            elif kind == "conversation.item.input_audio_transcription.failed":
                item = str(event.get("item_id", ""))
                self.transcripts[item] = None
                self.arrived.setdefault(item, asyncio.Event()).set()
            elif kind == "response.function_call_arguments.done":
                self._spawn(self._tool_call(event, self.clock()))
            elif kind == "response.output_audio_transcript.done":
                self._spawn(self._on_spoken(event))
            elif kind == "response.done":
                response = event.get("response") or {}
                self.responding, self.last_activity = False, self.clock()
                question = self.reading.pop(str(response.get("id", "")), None)
                if question is not None:  # REL-04: was the question heard in full?
                    reason = (response.get("status_details") or {}).get("reason")
                    if (
                        response.get("status") in ("cancelled", "incomplete")
                        and reason == "turn_detected"
                    ):
                        self.interrupted.add(question)
                    else:
                        self.interrupted.discard(question)
                        self.question_waiting = None
                usage = response.get("usage")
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
        if not text_:
            return None
        return tools.Transcript(
            item,
            text_,
            self.logprob.get(item),
            question_interrupted=bool(self.interrupted),
            heard_at=self.heard_at.get(item),
        )

    async def _on_spoken(self, event: dict[str, Any]) -> None:
        """What the assistant said (output transcript); checked only for parent calls (RPT-03)."""

    async def _tool_call(self, event: dict[str, Any], received: float) -> None:
        call_id = str(event.get("call_id", ""))
        # Duplicate delivery of the same provider call: run it once (ADR-0006 §5).
        if not await self.redis.set(
            f"voice:fc:{self.call_id}:{call_id}", "1", nx=True, ex=DEDUP_TTL_S
        ):
            return
        name = str(event.get("name", ""))
        # VOICE-08 / §6.2: tools that act on the speaker's own words get the latest transcript.
        needs_words = name in ("evaluate_answer", "find_reviewed_answer", "confirm_schedule_change")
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
        if result.get("mode") == "ASSESSMENT" and result.get("awaiting") == "answer":
            self.question_waiting = result.get("question_id")  # the next response reads it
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
            state = State.model_validate(sess.state)
            locale = state.locale
            deflection = service.ui_text(await service.packs(db), locale, "deflection")
        base = realtime.instructions(
            locale, "ASSESSMENT" if self.mode == "ASSESSMENT" else "TEACHING", deflection,
            state.explanation_style,
        )
        if state.explanation_only:
            base += "\n\n" + realtime.EXPLANATION_ONLY
            if extra == OPENING:
                extra = (
                    "Start now: call get_lesson_context and explain its current authored block "
                    "and illustration caption. Do not advance until the student asks for next."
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
                if action in ("ptt_on", "ptt_off"):  # UX-03
                    await self._send(
                        {
                            "type": "session.update",
                            "session": {
                                "type": "realtime",
                                "audio": {
                                    "input": {
                                        "turn_detection": realtime.turn_detection(
                                            action == "ptt_on"
                                        )
                                    }
                                },
                            },
                        }
                    )
                    continue
                v = service.View.model_validate(cmd["view"])
                await self._sync_mode({"mode": v.tutor_mode})
                if action in ("locale", "hinglish"):
                    await self._sync_language()
                if action == "hinglish" and self.responding:
                    await self._send({"type": "response.cancel"})
                    await self._send({"type": "output_audio_buffer.clear"})
                lines = " ".join(tools.say_lines(v))
                await self._send(
                    {
                        "type": "response.create",
                        "response": {
                            "instructions": await self._instructions(
                                f"The child pressed '{action}' on screen. "
                                "Use only the authored material in the selected speaking style: "
                                f"{lines}. "
                                "Repeat unanswered questions without giving their answers."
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
            "reconnects": self.reconnects,
            "usage": self.usage,
            "cost_usd": price,
            "tool_rtt_ms": self.tool_rtt_ms,
            "pricing_file": self.cfg.pricing_file,
        }
        async with self.sessions() as db:
            await db.execute(
                text(
                    f"UPDATE {self.table} SET metrics = metrics || CAST(:p AS jsonb) "  # noqa: S608  # class constant, not input
                    "WHERE id = :id"
                ),
                {"p": json.dumps(patch), "id": self.session_id},
            )
            await db.commit()


class ParentCallRunner(CallRunner):
    """A `parent_assistant` call (PARENT-01): parent tools only, no lesson engine. Silence does
    nothing (the guardian may be reading the screen); the session cap and End hang up.
    Every assistant utterance is checked against the figures the tools returned (RPT-03)."""

    table = "parent_sessions"
    events_prefix = "parent"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.outputs: list[dict[str, Any]] = []
        self.lex: Lexicon | None = None
        self.figure_checks = {"checked": 0, "mismatched": 0}

    async def _load(self) -> datetime | None:
        async with self.sessions() as db:
            sess = await db.get(ParentSession, self.session_id)
            if sess is None or sess.call_id != self.call_id or sess.status != "active":
                return None
            self.lex = Lexicon.from_packs((await service.packs(db)).values())
            return sess.started_at

    async def _finish(self) -> None:
        async with self.sessions() as db:
            sess = await db.get(ParentSession, self.session_id)
            if sess is not None and sess.status == "active":
                sess.status, sess.ended_at = "ended", datetime.now(UTC)
                sess.metrics = {**(sess.metrics or {}), "figure_checks": self.figure_checks}
                await db.commit()

    async def _safety_id(self) -> str:
        async with self.sessions() as db:
            sess = await db.get(ParentSession, self.session_id)
            return realtime.safety_identifier(self.cfg, str(sess.guardian_user_id if sess else ""))

    async def _instructions(self, extra: str = "") -> str:
        async with self.sessions() as db:
            sess = await db.get(ParentSession, self.session_id)
            assert sess is not None
            base = await parent_tools.instructions(db, sess)
        return f"{base}\n\n{extra}" if extra else base

    async def _open(self) -> None:
        await self._send(
            {
                "type": "response.create",
                "response": {"instructions": await self._instructions(parent_tools.OPENING)},
            }
        )

    async def _silence_watch(self) -> None:
        await asyncio.Event().wait()

    async def _session_cap(self, started_epoch: float) -> None:
        remaining = started_epoch + self.cfg.voice_max_session_minutes * 60 - time.time()
        await asyncio.sleep(max(0.0, remaining))
        await realtime.hangup(self.cfg, self.call_id, self.http_transport)

    async def _give_up(self) -> None:
        with contextlib.suppress(httpx.HTTPError):
            await realtime.hangup(self.cfg, self.call_id, self.http_transport)
        await self._status("lost")

    async def _maybe_stop(self, said: str) -> None:
        """No lesson to stop or switch: the guardian ends the call with the End button."""

    async def _dispatch(
        self, name: str, args: str, transcript: tools.Transcript | None
    ) -> dict[str, Any]:
        async with self.tool_lock, self.sessions() as db:
            try:
                result = await parent_tools.dispatch(
                    db, self.redis, self.session_id, name, args, transcript
                )
            except Exception as exc:  # the model must always get an output, never an invented one
                log.exception(
                    "tool failed",
                    extra={"session_id": str(self.session_id), "error": type(exc).__name__},
                )
                await db.rollback()
                return {"error": "internal_error"}
        if "error" not in result:
            self.outputs.append(result)
        return result

    async def _on_spoken(self, event: dict[str, Any]) -> None:
        """RPT-03: numbers the assistant spoke must be figures a parent tool returned.
        A mismatch is flagged on the dashboard and audit-logged (numbers and ids only)."""
        assert self.lex is not None
        spoken = figures(str(event.get("transcript") or ""), self.lex)
        if not spoken:
            return
        self.figure_checks["checked"] += 1
        allowed = parent_tools.allowed_figures(self.outputs)
        unmatched = sorted({str(f) for f in spoken if f not in allowed})
        if not unmatched:
            return
        self.figure_checks["mismatched"] += 1
        response_id = str(event.get("response_id", ""))[:64]
        async with self.sessions() as db:
            sess = await db.get(ParentSession, self.session_id)
            assert sess is not None
            audit(
                db,
                parent_tools.principal_of(sess),
                "report.spoken_figure_mismatch",
                "parent_session",
                str(self.session_id),
                {"response_id": response_id, "unmatched": unmatched},
            )
            await db.commit()
        log.warning(
            "spoken figure not in tool output",
            extra={"session_id": str(self.session_id), "unmatched": unmatched},
        )
        await self.redis.publish(
            f"parent:{self.session_id}:events",
            json.dumps({"type": "figure_mismatch", "unmatched": unmatched}),
        )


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
        kind = ParentCallRunner if job.get("purpose") == "parent_assistant" else CallRunner
        runner = kind(cfg, redis, sessions, uuid.UUID(job["session_id"]), job["call_id"])
        task = asyncio.create_task(runner.run())
        running.add(task)
        task.add_done_callback(running.discard)
    for task in running:
        task.cancel()
