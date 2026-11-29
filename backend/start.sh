#!/bin/sh
# Used by the hosted deploy: make sure the demo users exist, then serve.
set -e
if [ -n "$DEMO_PASSWORD" ]; then
  uv run --no-dev python -m app.seed
fi
exec uv run --no-dev uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
