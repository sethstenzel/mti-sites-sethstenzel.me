#!/bin/bash
# Install the systemd unit, nginx site and log rotation. Run as root after changing any of them:
#   sudo bash /var/www/sethstenzel.me/deploy/server-setup.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE=/etc/nginx/sites-available/sethstenzel.me
UNIT=/etc/systemd/system/sethstenzel-site.service
BACKUP="/root/sethstenzel-backup-$(date +%Y%m%d-%H%M%S)"

mkdir -p "$BACKUP"
cp -p "$SITE" "$UNIT" "$BACKUP"/

install -m 644 "$HERE/nginx.conf" "$SITE"
if ! nginx -t; then
    cp -p "$BACKUP/sethstenzel.me" "$SITE"
    echo "nginx rejected the new config; the old one is back in place." >&2
    exit 1
fi
install -m 644 "$HERE/logrotate.conf" /etc/logrotate.d/sethstenzel-site
install -m 644 "$HERE/sethstenzel-site.service" "$UNIT"
systemctl daemon-reload
systemctl enable --quiet sethstenzel-site
systemctl restart sethstenzel-site
systemctl reload nginx
echo "Installed. Previous files are in $BACKUP"
