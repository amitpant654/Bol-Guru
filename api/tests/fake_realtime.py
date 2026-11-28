"""Test-only fake of the Realtime sideband WebSocket (never used by runtime code).

It replays a recorded event sequence (tests/fixtures/realtime/*.jsonl) built from the documented
GA event shapes (docs/research/openai-realtime.md §C, §I), and records what the client sends.
Script steps: {"send": event} | {"expect": type, "count": n} | {"sleep_ms": n} |
{"drop": true} (fault injection: abort the TCP connection with no close frame) |
{"make": fn} (send fn(fake): an event built from what the client sent so far, e.g. an id).
Pass several scripts to accept that many connections (re-attach after a drop); further
connection attempts are refused at the handshake (HTTP 404).
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve

FIXTURES = Path(__file__).parent / "fixtures" / "realtime"
Q = "math.c6.fractions.o3-add-unlike.diag-1"


def load(name: str) -> list[dict[str, Any]]:
    lines = (FIXTURES / f"{name}.jsonl").read_text().splitlines()
    return [json.loads(line.replace("{Q}", Q)) for line in lines if line.strip()]


class FakeRealtime:
    def __init__(self, script: list[dict[str, Any]] | list[list[dict[str, Any]]]) -> None:
        scripts = script if script and isinstance(script[0], list) else [script]
        self.scripts: list[list[dict[str, Any]]] = scripts  # type: ignore[assignment]
        self.connections = 0
        self.received: list[dict[str, Any]] = []
        self.request_path = ""
        self.auth = ""
        self.changed = asyncio.Event()
        self.server: Server | None = None

    @property
    def port(self) -> int:
        assert self.server is not None
        return int(next(iter(self.server.sockets)).getsockname()[1])

    async def __aenter__(self) -> FakeRealtime:
        self.server = await serve(self.handler, "127.0.0.1", 0, process_request=self.gate)
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self.server is not None
        self.server.close()
        await self.server.wait_closed()

    def sent(self, kind: str) -> list[dict[str, Any]]:
        return [m for m in self.received if m.get("type") == kind]

    def outputs(self) -> list[dict[str, Any]]:
        return [
            json.loads(m["item"]["output"])
            for m in self.sent("conversation.item.create")
            if m["item"]["type"] == "function_call_output"
        ]

    def gate(self, connection: ServerConnection, request: Any) -> Any:
        if self.connections >= len(self.scripts):
            return connection.respond(404, "no such call\n")  # re-attach refused
        return None

    async def handler(self, ws: ServerConnection) -> None:
        assert ws.request is not None
        script = self.scripts[self.connections]
        self.connections += 1
        self.request_path = ws.request.path
        self.auth = ws.request.headers.get("Authorization", "")

        async def reader() -> None:
            async for raw in ws:
                self.received.append(json.loads(raw))
                self.changed.set()

        reading = asyncio.create_task(reader())
        try:
            for step in script:
                if step.get("drop"):
                    ws.transport.abort()  # abnormal close (1006) as seen by the client
                    return
                if "send" in step:
                    await ws.send(json.dumps(step["send"]))
                elif "make" in step:
                    await ws.send(json.dumps(step["make"](self)))
                elif "expect" in step:
                    await asyncio.wait_for(self._until(step["expect"], step.get("count", 1)), 10)
                elif "sleep_ms" in step:
                    await asyncio.sleep(step["sleep_ms"] / 1000)
        finally:
            await ws.close()
            reading.cancel()

    async def _until(self, kind: str, count: int) -> None:
        while len(self.sent(kind)) < count:
            self.changed.clear()
            await self.changed.wait()
