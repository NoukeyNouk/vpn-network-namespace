#!/bin/bash
# Fix the rejected direct-DNS detour in the already-installed routing config.
set -euo pipefail
DIR="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")/.." && pwd)"
[[ $EUID == 0 ]] || { echo 'Run with sudo'; exit 1; }
source "$DIR/vpn-common.sh"
require_host_namespace
install -d -m 0700 /root/mega-vpn-backup
backup=$(mktemp /root/mega-vpn-backup/before-dns-repair.XXXXXXXX.json)
cp -a /etc/sing-box/config.json "$backup"
echo "Backup: $backup"
candidate=$(mktemp /root/mega-vpn-backup/dns-repair.XXXXXXXX.json)
python3 - "$candidate" <<'PY'
import json,sys
c=json.load(open('/etc/sing-box/config.json'))
for s in c.get('dns',{}).get('servers',[]):
    if s.get('tag')=='dns-direct' and s.get('detour')=='direct':
        s.pop('detour')
with open(sys.argv[1],'w') as f:json.dump(c,f,indent=2);f.write('\n')
PY
sing-box check -c "$candidate"
watchdog_active=0
if systemctl is-active --quiet vpn-watchdog; then watchdog_active=1; fi
echo 'Stopping failed services (up to 30 seconds)...'
timeout 20s systemctl stop vpn-watchdog.service
timeout 30s systemctl stop sing-box.service sing-vpn.service
cat "$candidate" > /etc/sing-box/config.json
echo 'Starting corrected configuration (up to 45 seconds)...'
if ! timeout 45s systemctl start sing-box.service sing-vpn.service; then
  journalctl -u sing-box -u sing-vpn -n 20 --no-pager
  exit 1
fi
echo 'Checking connectivity...'
healthy=0
for attempt in 1 2 3; do
  if probe vpn >/dev/null; then healthy=1; break; fi
  sleep 2
done
[[ $healthy == 1 ]] || { echo 'Services started, but connectivity check failed; inspect journal.'; exit 1; }
systemctl daemon-reload
systemctl enable --now mega-vpn-rules.timer
if (( watchdog_active == 1 )); then systemctl start vpn-watchdog.service; fi
echo 'DNS fixed; VPN check passed; daily updates enabled.'
systemctl list-timers mega-vpn-rules.timer --no-pager
