#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf 'Open http://127.0.0.1:8000 after application startup completes.\n'
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
