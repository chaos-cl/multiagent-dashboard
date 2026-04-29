# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Multi-agent orchestration dashboard — a FastAPI backend wrapping CCB (Claude Code Bridge) CLI to manage 4 AI agents (claude, codex, gemini, opencode), with a single-page React frontend.

## Commands

```bash
# Start dashboard (launches CCB in tmux + uvicorn)
./run.sh

# Start server only (CCB must already be running)
uvicorn server:app --host 0.0.0.0 --port 18787 --reload

# Run E2E tests (requires server running on :18787)
python tests/e2e_test.py

# Health monitor (continuous, probes every 15s)
python monitor.py

# Install dependencies
pip install -r requirements.txt
```

## Architecture

**Backend** (`server.py`): FastAPI app on port 18787. All state is in-memory (`events` list + `TOKEN_HISTORY`). Agent communication goes through `ccb` CLI subprocess calls (`ccb ping`, `ccb ask`, `ccb pend`). Ask requests are fire-and-forget with background polling for replies.

**Frontend** (`static/index.html`): Single HTML file with React 18 + Babel standalone + Chart.js loaded from CDN. No build step. React components: `AgentCard`, `ActivityFeed`, `TokenPanel`, `TokenChart`. Polls `/api/*` endpoints every few seconds; also connects to SSE stream at `/api/events/stream`.

**CCB integration** (`.ccb/`): Agent config in `.ccb/ccb.config` (format: `name:provider; ...`). Each agent has a session file in `.ccb/agents/`. The `_ccb()` helper wraps all CLI calls with correct PATH and working directory.

**Monitor** (`monitor.py`): Standalone health checker that probes 4 API endpoints every 15s, logs to `logs/monitor_YYYYMMDD.log`, and alerts after 3 consecutive failures.

## API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/agents` | GET | Status of all agents (online, latest tool calls) |
| `/api/agents/{name}` | GET | Single agent status |
| `/api/agents/{name}/ask` | POST | Send message to agent (body: `{message, from_agent?}`) |
| `/api/ccb/status` | GET | CCB runtime health |
| `/api/ccb/start` | POST | Start CCB runtime |
| `/api/events` | GET | Event log (query: `?limit=N`) |
| `/api/events/stream` | GET | SSE stream of new events |
| `/api/tokens` | GET | Token usage history + totals per agent |
| `/` | GET | Serves `static/index.html` |

## Key Conventions

- All agent-to-agent messaging goes through CCB CLI, not direct API calls
- Token history is seeded with random data on startup for demo purposes
- SSE heartbeat sent every 2 seconds when no events
- E2E tests use Playwright (sync API) and expect exactly 4 agents configured
- Logs go to `logs/` directory with date-stamped filenames
