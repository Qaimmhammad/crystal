#!/bin/sh
set -e

echo "Applying database migrations..."
python -m alembic upgrade head

echo "Preparing seed data and dashboard admin..."
python -m app.setup_server

exec "$@"
