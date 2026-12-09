#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "Applying database migrations..."
    attempt=1
    while ! alembic upgrade head; do
        if [ "$attempt" -ge "${MIGRATION_MAX_ATTEMPTS:-10}" ]; then
            echo "Database migrations failed after $attempt attempts" >&2
            exit 1
        fi
        echo "Migration attempt $attempt failed; retrying in 5s..."
        attempt=$((attempt + 1))
        sleep 5
    done
fi

if [ -n "${SEED_ADMIN_EMAIL:-}" ] && [ -n "${SEED_ADMIN_PASSWORD:-}" ]; then
    echo "Seeding admin user..."
    python create_admin.py \
        --email "$SEED_ADMIN_EMAIL" \
        --password "$SEED_ADMIN_PASSWORD" \
        --name "${SEED_ADMIN_NAME:-FastFlex Admin}" \
        --role "${SEED_ADMIN_ROLE:-Admin}" \
        --if-missing
fi

exec uvicorn app.main:app \
    --host "${HOST:-0.0.0.0}" \
    --port "${PORT:-8000}" \
    --proxy-headers \
    --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"
