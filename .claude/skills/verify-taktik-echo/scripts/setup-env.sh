#!/usr/bin/env bash
# Create the checkout's .venv with the README's standalone install. Idempotent.
set -euo pipefail
checkout="$(cd "$(dirname "$0")/../../../.." && pwd)"
cd "$checkout"
if [ -L .venv ]; then
    echo "Refusing: .venv links to $(readlink -f .venv), a shared environment." >&2
    echo "An editable install here would repoint it at this checkout; run from the checkout that owns it." >&2
    exit 1
fi
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --quiet --constraint requirements.lock --editable .
.venv/bin/python -c 'import taktik; print("taktik imports from", taktik.__file__)'
