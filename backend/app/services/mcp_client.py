"""
MCP client — collega l'agent CRM al MCP server (index.js).

Il server MCP è la single source of truth per le operazioni CRUD su leads,
deals, task, attività, utenti. L'agent invia tool call via JSON-RPC su stdio.
"""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from typing import Any

_MCP_CMD = ["node", os.path.join(os.path.dirname(__file__), "..", "..", "mcp-server", "index.js")]
_MCP_ENV = {
    "MONGODB_URI": os.environ.get("MONGODB_URI", "mongodb://localhost:27017"),
    "MONGODB_DB_NAME": os.environ.get("MONGODB_DB_NAME", "crm-aichain-db"),
}

# In Docker il backend usa MONGODB_URI=mongodb://mongodb:27017

_proc: asyncio.subprocess.Process | None = None
_pending: dict[int, asyncio.Future] = {}
_reader_task: asyncio.Task | None = None


async def _ensure_process() -> asyncio.subprocess.Process:
    global _proc, _reader_task
    if _proc and _proc.returncode is None:
        return _proc
    _proc = await asyncio.create_subprocess_exec(
        *_MCP_CMD,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={**os.environ, **_MCP_ENV},
    )
    _reader_task = asyncio.create_task(_read_loop(_proc))
    # Handshake
    await _rpc("initialize", {
        "protocolVersion": "2024-11-05",
        "capabilities": {},
        "clientInfo": {"name": "crm-agent", "version": "1.0"},
    })
    _notify("notifications/initialized")
    return _proc


async def _read_loop(proc: asyncio.subprocess.Process) -> None:
    while True:
        line = await proc.stdout.readline()
        if not line:
            break
        try:
            msg = json.loads(line.decode())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        msg_id = msg.get("id")
        if msg_id and msg_id in _pending:
            fut = _pending.pop(msg_id)
            if not fut.done():
                fut.set_result(msg)


async def _rpc(method: str, params: dict | None = None) -> dict:
    proc = await _ensure_process()
    req_id = int(uuid.uuid4().int % (2**31))
    req = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
    fut: asyncio.Future = asyncio.get_event_loop().create_future()
    _pending[req_id] = fut
    proc.stdin.write((json.dumps(req) + "\n").encode())
    await proc.stdin.drain()
    return await asyncio.wait_for(fut, timeout=30)


def _notify(method: str, params: dict | None = None) -> None:
    if _proc and _proc.returncode is None:
        note = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        _proc.stdin.write((json.dumps(note) + "\n").encode())


async def call_tool(name: str, arguments: dict[str, Any]) -> dict:
    """Chiama un tool del MCP server e restituisce il risultato parsato."""
    resp = await _rpc("tools/call", {"name": name, "arguments": arguments})
    if "error" in resp:
        return {"ok": False, "error": resp["error"].get("message", "MCP error")}
    content = (resp.get("result") or {}).get("content") or []
    is_error = (resp.get("result") or {}).get("isError", False)
    text = content[0].get("text", "") if content else ""
    try:
        data = json.loads(text)
        if is_error:
            data.setdefault("ok", False)
            data.setdefault("error", text)
        else:
            data.setdefault("ok", True)
        return data
    except (json.JSONDecodeError, TypeError):
        return {"ok": not is_error, "message": text, "error": text if is_error else None}


async def list_tools() -> list[dict]:
    """Elenca i tool disponibili sul MCP server."""
    resp = await _rpc("tools/list")
    return (resp.get("result") or {}).get("tools", [])


async def close() -> None:
    global _proc, _reader_task
    if _proc and _proc.returncode is None:
        _proc.stdin.close()
        try:
            await asyncio.wait_for(_proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            _proc.kill()
    if _reader_task:
        _reader_task.cancel()
    _proc = None
    _reader_task = None
