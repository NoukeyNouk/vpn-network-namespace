#!/bin/bash
# Explicit installation and one-time activation; requires a host terminal.
set -euo pipefail
DIR="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")/.." && pwd)"
[[ $EUID == 0 ]] || { echo 'Run with sudo from the host terminal'; exit 1; }
source "$DIR/vpn-common.sh"
require_host_namespace
systemctl is-active --quiet sing-box.service || { echo 'sing-box is stopped; refusing implicit startup'; exit 1; }
getent passwd sing-box >/dev/null
rules="$DIR/.local-stage/rules/category-ru.srs"
[[ -s $rules ]] || { echo 'Prepare rules with routing/update-geosite.py first'; exit 1; }
install -d -m 0755 /usr/local/lib/mega-vpn
install -d -o sing-box -g sing-box -m 0755 /var/lib/mega-vpn-rules
install -o root -g root -m 0755 "$DIR/routing/update-geosite.py" /usr/local/lib/mega-vpn/update-geosite.py
# Install a validated seed. Daily updates are atomic and reload without restart.
if [[ ! -s /var/lib/mega-vpn-rules/category-ru.srs ]]; then
  install -o sing-box -g sing-box -m 0644 "$rules" /var/lib/mega-vpn-rules/category-ru.srs
fi
install -m 0644 "$DIR/routing/mega-vpn-rules.service" "$DIR/routing/mega-vpn-rules.timer" /etc/systemd/system/
install -d -m 0700 /root/mega-vpn-backup
candidate=$(mktemp /root/mega-vpn-backup/routing-candidate.XXXXXXXX.json)
python3 "$DIR/routing/build-config.py" --input /etc/sing-box/config.json --output "$candidate" --rules /var/lib/mega-vpn-rules/category-ru.srs
export ENABLE_DEPRECATED_OUTBOUND_DNS_RULE_ITEM=true
sing-box check -c "$candidate"
backup=$(mktemp /root/mega-vpn-backup/before-routing.XXXXXXXX.json)
cp -a /etc/sing-box/config.json "$backup"
was_active=0
if systemctl is-active --quiet vpn-watchdog.service; then was_active=1; fi
changed=0
rollback() {
  result=$?
  trap - EXIT
  if (( result != 0 && changed == 1 )); then
    echo "Activation failed; restoring $backup" >&2
    cp -a "$backup" /etc/sing-box/config.json
    timeout 45s systemctl restart sing-box.service sing-vpn.service || true
    if (( was_active == 1 )); then systemctl start vpn-watchdog.service || true; fi
  fi
  exit "$result"
}
trap rollback EXIT
echo "Stopping watchdog; configuration backup: $backup"
timeout 20s systemctl stop vpn-watchdog.service
changed=1
cat "$candidate" > /etc/sing-box/config.json
echo "Activating routing (maximum service wait: 45 seconds)..."
systemctl daemon-reload
timeout 45s systemctl restart sing-box.service sing-vpn.service
echo "Services started; checking connectivity..."
healthy=0
for attempt in 1 2 3; do
  if probe vpn >/dev/null; then healthy=1; break; fi
  sleep 2
done
[[ $healthy == 1 ]] || { echo 'VPN check failed'; exit 1; }
systemctl enable --now mega-vpn-rules.timer
if (( was_active == 1 )); then systemctl start vpn-watchdog.service; fi
changed=0
printf 'Routing active. Backup: %s\n' "$backup"
systemctl list-timers mega-vpn-rules.timer --no-pager
