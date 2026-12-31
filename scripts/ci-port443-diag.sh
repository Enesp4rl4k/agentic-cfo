#!/usr/bin/env bash
# CI ONLY (.github/workflows/stack.yml). Diagnoses the intermittent
# "failed to bind host port 0.0.0.0:443/tcp: address already in use" of the up-prod step. It only reads and prints;
# it changes nothing on the runner.
#
# What it found (run 53040352043): `tcp LISTEN 127.0.0.2:443 users:(("outbound-proxy",pid=1981))`, present before the
# job's first step on some runner VMs and absent on others. docker-compose.ci.yml now publishes on 127.0.0.1 only.
# This script stays so that a different holder, should one appear, is named in the log of the failing run.
#
#   ci-port443-diag.sh snapshot        every socket whose LOCAL port is 443, plus the facts around it
#   ci-port443-diag.sh watch FILE      once a second, append the sockets on local port 443 to FILE (run in background)
set -u

sockets() { sudo ss -H -tuanp 'sport = :443' 2>&1; }

case "${1:-}" in
  snapshot)
    echo "--- sockets with local port 443 (tcp + udp, every state) ---"
    sockets
    echo "--- ephemeral and reserved port settings ---"
    sysctl net.ipv4.ip_local_port_range net.ipv4.ip_local_reserved_ports net.ipv4.ip_unprivileged_port_start
    echo "--- docker ---"
    docker version --format 'server {{.Server.Version}}'
    docker ps -a --format '{{.Names}}  {{.Status}}  {{.Ports}}'
    echo "--- docker-proxy and web server processes ---"
    ps -eo pid,ppid,lstart,args | grep -E '[d]ocker-proxy|[n]ginx|[a]pache2|[c]addy'
    echo "--- docker daemon journal (last 40 lines) ---"
    sudo journalctl -u docker --no-pager -n 40
    ;;
  watch)
    while true; do
      sockets | while IFS= read -r line; do printf '%s %s\n' "$(date -u +%T)" "$line"; done >> "$2"
      sleep 1
    done
    ;;
  *)
    echo "usage: $0 snapshot | watch FILE" >&2
    exit 2
    ;;
esac
exit 0
