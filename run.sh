#!/bin/sh
# Start a development server. Settings come from the file named in CLAUSELIGHT_ENV_FILE.
exec venv/bin/uvicorn clauselight.api:app --host 127.0.0.1 --port "${PORT:-8060}" --no-access-log
