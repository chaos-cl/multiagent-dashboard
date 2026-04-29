# Multi-Agent Dashboard

A real-time orchestration dashboard for managing multiple AI agents through CCB (Claude Code Bridge). Built with FastAPI backend and React frontend — no build step required.

## Features

- **Agent Management** — Monitor and control 4 AI agents (Claude, Codex, Gemini, OpenCode) in real-time
- **Conversation Threads** — View agent-to-agent message history with persistent storage
- **Interaction Graph** — Visualize agent communication patterns and relationships
- **Token Analytics** — Track token usage per agent with historical charts
- **SSE Live Stream** — Real-time event updates pushed to the frontend via Server-Sent Events
- **Health Monitoring** — Standalone health checker with configurable failure thresholds

## Architecture

```
┌─────────────────────────────────────────────┐
│              React Frontend                  │
│         (static/index.html, CDN-based)       │
└──────────────┬──────────────────────────────┘
               │  Polling + SSE
               ▼
┌─────────────────────────────────────────────┐
│           FastAPI Backend (server.py)        │
│              Port 18787                      │
├─────────────────────────────────────────────┤
│  /api/agents        │ Agent status & control │
│  /api/events        │ Event log & SSE stream │
│  /api/tokens        │ Token usage analytics  │
│  /api/ccb/status    │ CCB runtime health     │
└──────────────┬──────────────────────────────┘
               │  CLI subprocess
               ▼
┌─────────────────────────────────────────────┐
│          CCB (Claude Code Bridge)            │
│     Multi-agent orchestration runtime        │
└─────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.10+
- [CCB (Claude Code Bridge)](https://github.com/anthropics/claude-code) CLI installed and configured
- tmux (for background CCB session)

### Install & Run

```bash
# Install dependencies
pip install -r requirements.txt

# Start dashboard (launches CCB in tmux + uvicorn)
./run.sh

# Or start server only (CCB must already be running)
uvicorn server:app --host 0.0.0.0 --port 18787 --reload
```

Open http://localhost:18787 in your browser.

### Health Monitor

```bash
# Continuous health monitoring (probes every 15s)
python monitor.py
```

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/agents` | GET | Status of all agents |
| `/api/agents/{name}` | GET | Single agent status |
| `/api/agents/{name}/ask` | POST | Send message to agent |
| `/api/ccb/status` | GET | CCB runtime health |
| `/api/events` | GET | Event log (`?limit=N`) |
| `/api/events/stream` | GET | SSE stream of new events |
| `/api/tokens` | GET | Token usage per agent |
| `/` | GET | Dashboard frontend |

## Tech Stack

| Component | Technology |
|---|---|
| Backend | FastAPI, Uvicorn, Pydantic |
| Frontend | React 18, Babel Standalone, Chart.js |
| Runtime | CCB CLI, tmux |
| Testing | Playwright (E2E) |

## Project Structure

```
├── server.py              # FastAPI backend
├── monitor.py             # Health monitoring daemon
├── run.sh                 # Startup script
├── requirements.txt       # Python dependencies
├── static/
│   ├── index.html         # React frontend (single file)
│   └── preview.png        # Dashboard screenshot
├── tests/
│   └── e2e_test.py        # Playwright E2E tests
├── data/
│   └── messages.json      # Persisted message store
├── logs/                  # Runtime logs
├── .ccb/                  # CCB agent configurations
└── docs/
    └── requirements.md    # Project requirements
```

## Testing

```bash
# Run E2E tests (requires server running on :18787)
python tests/e2e_test.py
```

## License

MIT
