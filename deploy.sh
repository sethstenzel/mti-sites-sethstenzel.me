#!/bin/bash
# Deploys sethstenzel.me on the server. The GitHub webhook runs `deploy.sh update` on every push to release.
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUPS="$APP_DIR/var/backups"
HEALTH_URL="http://127.0.0.1:18001/healthz"
export PATH="$HOME/.local/bin:$PATH"
cd "$APP_DIR"

manage() { .venv/bin/python manage.py "$@"; }

# Copy the database (safely, while the site is running) and uploads. Keeps the newest 14.
backup() {
    [ -f var/data/db.sqlite3 ] || return 0
    local target
    target="$BACKUPS/$(date +%Y%m%d-%H%M%S)"
    mkdir -p "$target"
    chmod 700 "$BACKUPS"
    .venv/bin/python - "$target/db.sqlite3" <<'PY'
import sqlite3, sys
with sqlite3.connect("var/data/db.sqlite3") as source, sqlite3.connect(sys.argv[1]) as copy:
    source.backup(copy)
PY
    [ -d var/media ] && tar czf "$target/media.tar.gz" --exclude=media/images -C var media
    ls -1d "$BACKUPS"/*/ | head -n -14 | xargs -r rm -rf
    echo "Backed up to $target"
}

# HUP makes gunicorn start new workers on the new code. It needs no sudo, which the webhook lacks.
reload_site() {
    kill -HUP "$(cat var/gunicorn.pid)"
}

# Healthy means the new code is answering: /healthz replies with the release it was started from.
healthy() {
    for _ in $(seq 30); do
        [ "$(curl -fsS -m 5 -H "Host: sethstenzel.me" "$HEALTH_URL" 2>/dev/null)" = "$(cat var/release)" ] && return 0
        sleep 1
    done
    return 1
}

# Chained with && because bash ignores `set -e` in a function used as an `if` condition.
build() {
    uv sync --frozen --no-dev --quiet &&
        manage check --deploy --fail-level ERROR &&
        manage migrate --noinput &&
        manage collectstatic --noinput -v0 &&
        git rev-parse HEAD >var/release
}

update() {
    local previous
    previous="$(git rev-parse HEAD)"
    git fetch --quiet origin release
    git reset --hard --quiet origin/release
    # Continue in the script that was just pulled, not the one bash already has open.
    exec bash "$APP_DIR/deploy.sh" finish "$previous"
}

finish() {
    local previous="$1"
    echo "Deploying $(git log -1 --format='%h %s')"
    backup
    if build && reload_site && healthy; then
        echo "Deployed."
        return 0
    fi
    echo "Deploy failed. Returning to $previous. The database backup above predates any migration." >&2
    git reset --hard --quiet "$previous"
    build || true
    # If the new code crashed gunicorn, systemd is already restarting it on the old code.
    reload_site || true
    exit 1
}

case "${1:-}" in
    update) update ;;
    finish) finish "$2" ;;
    backup) backup ;;
    reload) reload_site ;;
    logs) tail -n 50 -f logs/site.log ;;
    *) echo "Usage: $0 {update|backup|reload|logs}" >&2; exit 2 ;;
esac
