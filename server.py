#!/usr/bin/env python3
"""
Multi-Agent Dashboard Server
FastAPI backend wrapping CCB (Claude Code Bridge) for agent orchestration.
"""

import asyncio
import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

# ── Project root ─────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent
CCB_CONFIG = PROJECT_ROOT / ".ccb" / "ccb.config"
LOG_DIR = PROJECT_ROOT / "logs"
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
MESSAGES_FILE = DATA_DIR / "messages.json"

# ── Agent definitions ────────────────────────────────────────
AGENTS = {
    "claude":   {"provider": "claude",  "label": "Claude Code", "model": "glm-5.1"},
    "codex":    {"provider": "codex",   "label": "Codex CLI",   "model": "gpt-5.4"},
    "opencode": {"provider": "opencode","label": "OpenCode",     "model": "glm-5.1"},
    "gemini":   {"provider": "gemini",  "label": "Gemini CLI",   "model": "gemini-3f"},
}

app = FastAPI(title="Multi-Agent Dashboard")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ── Message store with persistence ───────────────────────────
class MessageStore:
    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.messages: list[dict] = []
        self._load()

    def _load(self):
        if self.filepath.exists():
            try:
                data = json.loads(self.filepath.read_text())
                self.messages = data if isinstance(data, list) else []
            except (json.JSONDecodeError, OSError):
                self.messages = []

    def _save(self):
        try:
            self.filepath.write_text(json.dumps(self.messages, ensure_ascii=False, indent=2))
        except OSError:
            pass

    def add(self, msg: dict) -> dict:
        msg.setdefault("id", str(uuid.uuid4())[:8])
        msg.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
        msg.setdefault("parent_id", None)
        self.messages.append(msg)
        self._save()
        return msg

    def get_threads(self, limit: int = 50) -> list[dict]:
        """Return messages grouped into conversation threads."""
        asks = [m for m in self.messages if m.get("type") == "ask"]
        asks = asks[-limit:]
        result = []
        for ask in reversed(asks):
            thread = {"ask": ask, "replies": []}
            for m in self.messages:
                if m.get("parent_id") == ask["id"]:
                    thread["replies"].append(m)
            result.append(thread)
        return result

    def get_recent(self, limit: int = 100) -> list[dict]:
        return self.messages[-limit:]

    def get_agent_interactions(self) -> dict:
        """Compute interaction stats between agents."""
        interactions = {}
        for m in self.messages:
            if m.get("type") == "ask":
                src = m.get("from", "user")
                dst = m.get("to", "")
                key = f"{src}->{dst}"
                if key not in interactions:
                    interactions[key] = {"from": src, "to": dst, "count": 0, "last": None}
                interactions[key]["count"] += 1
                interactions[key]["last"] = m.get("timestamp")
        return interactions


store = MessageStore(MESSAGES_FILE)

# ── In-memory token history ──────────────────────────────────
import random

TOKEN_HISTORY: list[dict] = []
_base_ts = datetime.now(timezone.utc)
for _i in range(20):
    for _a in ["claude", "codex", "opencode", "gemini"]:
        _base_ts = _base_ts + timedelta(minutes=random.randint(1, 8))
        TOKEN_HISTORY.append({
            "agent": _a,
            "input": random.randint(200, 6000),
            "output": random.randint(100, 4000),
            "timestamp": _base_ts.isoformat(),
        })


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ccb(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PATH"] = f"{Path.home()}/.local/bin:{env.get('PATH', '')}"
    return subprocess.run(
        ["ccb", *args],
        capture_output=True, text=True, timeout=timeout,
        cwd=PROJECT_ROOT, env=env,
    )


# ── Helper: determine agent status ───────────────────────────
def _get_agent_status(name: str) -> dict:
    try:
        result = _ccb("ping", name, timeout=10)
        online = result.returncode == 0
    except Exception:
        online = False

    latest_reply = None
    latest_tool_calls: list[str] = []
    if online:
        try:
            reply = _ccb("pend", name, "1", timeout=10)
            if reply.stdout.strip():
                latest_reply = reply.stdout.strip()[:500]
                for line in reply.stdout.splitlines():
                    if "tool_use" in line.lower() or "Running" in line:
                        latest_tool_calls.append(line.strip()[:120])
        except Exception:
            pass

    return {
        "name": name,
        "label": AGENTS[name]["label"],
        "provider": AGENTS[name]["provider"],
        "model": AGENTS[name]["model"],
        "online": online,
        "latest_reply": latest_reply,
        "latest_tool_calls": latest_tool_calls[-5:],
    }


# ── Models ───────────────────────────────────────────────────
class AskRequest(BaseModel):
    message: str
    from_agent: Optional[str] = "claude"


# ── API: Agent status ────────────────────────────────────────
@app.get("/api/agents")
async def get_agents():
    results = {}
    for name in AGENTS:
        results[name] = _get_agent_status(name)
    return {"agents": results, "timestamp": _now_iso()}


@app.get("/api/agents/{name}")
async def get_agent(name: str):
    if name not in AGENTS:
        raise HTTPException(404, f"Unknown agent: {name}")
    return _get_agent_status(name)


# ── API: Send message to agent ───────────────────────────────
@app.post("/api/agents/{name}/ask")
async def ask_agent(name: str, body: AskRequest):
    if name not in AGENTS:
        raise HTTPException(404, f"Unknown agent: {name}")

    ask_msg = store.add({
        "type": "ask",
        "from": body.from_agent or "claude",
        "to": name,
        "message": body.message,
        "status": "sent",
    })

    async def _do_ask():
        try:
            proc = await asyncio.create_subprocess_exec(
                "ccb", "ask", name, body.message,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=PROJECT_ROOT,
                env={**os.environ, "PATH": f"{Path.home()}/.local/bin:{os.environ.get('PATH', '')}"},
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            ask_output = stdout.decode() if stdout else stderr.decode()

            # Update ask status to processing
            ask_msg["status"] = "processing"
            store._save()

            job_id = None
            for line in ask_output.splitlines():
                if "accepted job=" in line or "job=" in line:
                    job_id = line.split("job=")[-1].strip().split()[0]
                    break

            store.add({
                "type": "status",
                "from": name,
                "to": body.from_agent or "claude",
                "parent_id": ask_msg["id"],
                "message": f"Job accepted: {job_id}" if job_id else ask_output[:500],
            })

            if job_id:
                status_line = ""
                for attempt in range(30):
                    await asyncio.sleep(3)
                    try:
                        pend_proc = await asyncio.create_subprocess_exec(
                            "ccb", "pend", job_id,
                            stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.PIPE,
                            cwd=PROJECT_ROOT,
                            env={**os.environ, "PATH": f"{Path.home()}/.local/bin:{os.environ.get('PATH', '')}"},
                        )
                        pend_out, _ = await asyncio.wait_for(pend_proc.communicate(), timeout=10)
                        pend_text = pend_out.decode().strip()

                        reply_content = ""
                        for line in pend_text.splitlines():
                            if line.startswith("status:"):
                                status_line = line.split(":", 1)[-1].strip()
                            elif line.startswith("reply:") and len(line) > 7:
                                reply_content = line.split(":", 1)[-1].strip()

                        if reply_content:
                            ask_msg["status"] = "replied"
                            store._save()
                            store.add({
                                "type": "reply",
                                "from": name,
                                "to": body.from_agent or "claude",
                                "parent_id": ask_msg["id"],
                                "message": reply_content[:2000],
                            })
                            _simulate_token_update(name)
                            return

                        if status_line in ("completed", "done"):
                            ask_msg["status"] = "replied"
                            store._save()
                            store.add({
                                "type": "reply",
                                "from": name,
                                "to": body.from_agent or "claude",
                                "parent_id": ask_msg["id"],
                                "message": pend_text[:1000],
                            })
                            _simulate_token_update(name)
                            return

                    except Exception:
                        continue

                ask_msg["status"] = "timeout"
                store._save()
                store.add({
                    "type": "status",
                    "from": name,
                    "to": body.from_agent or "claude",
                    "parent_id": ask_msg["id"],
                    "message": f"Still processing (status: {status_line or 'running'})",
                })
            else:
                ask_msg["status"] = "replied"
                store._save()
                store.add({
                    "type": "reply",
                    "from": name,
                    "to": body.from_agent or "claude",
                    "parent_id": ask_msg["id"],
                    "message": ask_output[:1000],
                })
            _simulate_token_update(name)
        except Exception as e:
            ask_msg["status"] = "error"
            store._save()
            store.add({
                "type": "error",
                "from": name,
                "to": body.from_agent or "claude",
                "parent_id": ask_msg["id"],
                "message": str(e),
            })

    asyncio.create_task(_do_ask())
    return {"status": "submitted", "message": ask_msg}


def _simulate_token_update(agent_name: str):
    TOKEN_HISTORY.append({
        "agent": agent_name,
        "input": random.randint(200, 5000),
        "output": random.randint(100, 3000),
        "timestamp": _now_iso(),
    })
    if len(TOKEN_HISTORY) > 200:
        TOKEN_HISTORY.pop(0)


# ── API: CCB project status ──────────────────────────────────
@app.get("/api/ccb/status")
async def ccb_status():
    try:
        result = _ccb("ping", "all", timeout=10)
        active = result.returncode == 0
    except Exception:
        active = False
    return {"active": active, "config": str(CCB_CONFIG), "agents": list(AGENTS.keys())}


@app.post("/api/ccb/start")
async def ccb_start():
    if (await ccb_status())["active"]:
        return {"status": "already_active"}
    try:
        subprocess.run(
            ["ccb"],
            cwd=PROJECT_ROOT,
            env={**os.environ, "PATH": f"{Path.home()}/.local/bin:{os.environ.get('PATH', '')}"},
            timeout=15,
            capture_output=True,
        )
    except subprocess.TimeoutExpired:
        pass
    await asyncio.sleep(2)
    active = (await ccb_status())["active"]
    return {"status": "started" if active else "failed", "active": active}


# ── API: Events (compat) ─────────────────────────────────────
@app.get("/api/events")
async def get_events(limit: int = Query(50, ge=1, le=200)):
    return {"events": store.get_recent(limit), "timestamp": _now_iso()}


# ── API: Messages ────────────────────────────────────────────
@app.get("/api/messages")
async def get_messages(limit: int = Query(100, ge=1, le=500)):
    return {"messages": store.get_recent(limit), "timestamp": _now_iso()}


@app.get("/api/messages/threads")
async def get_threads(limit: int = Query(50, ge=1, le=200)):
    return {"threads": store.get_threads(limit), "timestamp": _now_iso()}


@app.get("/api/messages/interactions")
async def get_interactions():
    return {"interactions": store.get_agent_interactions(), "timestamp": _now_iso()}


# ── API: Event stream (SSE) ──────────────────────────────────
@app.get("/api/events/stream")
async def event_stream():
    async def generator():
        last_count = len(store.messages)
        while True:
            await asyncio.sleep(2)
            current_count = len(store.messages)
            if current_count > last_count:
                for i in range(last_count, current_count):
                    yield f"data: {json.dumps(store.messages[i], ensure_ascii=False)}\n\n"
                last_count = current_count
            else:
                yield f"data: {json.dumps({'type': 'heartbeat', 'timestamp': _now_iso()})}\n\n"
    return StreamingResponse(generator(), media_type="text/event-stream")


# ── API: Token stats ─────────────────────────────────────────
@app.get("/api/tokens")
async def token_stats():
    totals = {}
    for entry in TOKEN_HISTORY:
        a = entry["agent"]
        if a not in totals:
            totals[a] = {"input": 0, "output": 0}
        totals[a]["input"] += entry["input"]
        totals[a]["output"] += entry["output"]
    return {
        "history": TOKEN_HISTORY[-50:],
        "totals": totals,
        "timestamp": _now_iso(),
    }


@app.get("/")
async def serve_frontend():
    return FileResponse(PROJECT_ROOT / "static" / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=18787, log_level="info")
