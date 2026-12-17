#!/bin/sh
# Start a development server. Settings come from the file named in ODDCLAUSE_ENV_FILE.
exec venv/bin/uvicorn oddclause.api:app --host 127.0.0.1 --port "${PORT:-8060}" --no-access-log
