#!/bin/sh
# Container entrypoint: wait for PostgreSQL (when configured), migrate, then run.
set -e

if [ -n "$POSTGRES_HOST" ]; then
    echo "Waiting for PostgreSQL at ${POSTGRES_HOST}:${POSTGRES_PORT:-5432} ..."
    until python - <<'PY'
import os
import socket
import sys

host = os.environ.get("POSTGRES_HOST", "db")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
with socket.socket() as sock:
    sock.settimeout(2)
    sys.exit(0 if sock.connect_ex((host, port)) == 0 else 1)
PY
    do
        echo "  database not ready yet, retrying in 1s"
        sleep 1
    done
    echo "PostgreSQL is accepting connections."
fi

python manage.py migrate --noinput

# Gather admin/DRF static files into STATIC_ROOT so WhiteNoise can serve them.
python manage.py collectstatic --noinput

exec "$@"
