#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
./venv/bin/python setup_models.py
cd "App Files"
exec ../venv/bin/python app/server.py
