#!/bin/bash
set -e
cd "$(dirname "$0")"

echo "▸ Checking CCB project runtime..."
if tmux has-session -t ccb-dashboard 2>/dev/null; then
  echo "  CCB tmux session already running"
else
  echo "  Starting CCB in detached tmux session..."
  tmux new-session -d -s ccb-dashboard "ccb"
  sleep 5
  echo "  CCB session created"
fi

# Verify CCB daemon is responsive
for i in $(seq 1 10); do
  if ccb ping claude >/dev/null 2>&1; then
    echo "▸ CCB daemon ready"
    break
  fi
  echo "  waiting for CCB daemon... ($i/10)"
  sleep 2
done

echo "▸ Starting dashboard on http://localhost:18787 ..."
uvicorn server:app --host 0.0.0.0 --port 18787 --reload
