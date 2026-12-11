#!/usr/bin/env python3
"""Check the T3 agent-link mesh, renew links close to expiry, alert on gaps.

Runs on Kvant, which reaches every fleet host over SSH. For each host it reads
`t3 environment list --json`. A link that expires within RENEW_DAYS is renewed
by pairing again at its current address, with a five-minute pairing code that
moves between processes through pipes and is never printed. Problems go to the
ntfy `homelab` topic when NTFY_URL and NTFY_TOKEN are set (the systemd unit
reads /etc/ntfy-publisher/env). Laptops and the TV box are often off, so links
to or from them are reported only when they expire. Receipt:
~/.local/state/t3-links/last.json.

    t3-links.py [--dry-run]
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shlex
import socket
import subprocess
import sys
import urllib.request

HOSTS = ['soyuz', 'kvant', 'almaz', 'dozor', 'nuc', 'buran', 'sputnik', 'surfcult']
ALWAYS_ON = {'kvant', 'almaz', 'dozor', 'nuc', 'buran'}
RENEW_DAYS = 7
ALERT_DAYS = 3
# Soyuz runs T3 from its desktop app; the Linux hosts run the newest downloaded runtime.
T3 = {'soyuz': '"$HOME/.local/bin/t3"'}
RUNTIME = ('"$(ls -d "$HOME"/.t3/runtime/versions/*/t3 2>/dev/null | sort -V | tail -1)"')


def run(host, command, stdin=None, timeout=120):
    t3 = T3.get(host, RUNTIME)
    script = f't3={t3}; [ -x "$t3" ] || t3="$HOME/.local/bin/t3"; "$t3" {command}'
    local = socket.gethostname().split('.')[0] == host
    argv = ['bash', '-c', script] if local else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', host, script]
    return subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout)


def links(host):
    try:
        result = run(host, 'environment list --json 2>/dev/null')
        data = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        return None
    return data if isinstance(data, list) else data.get('links') or data.get('environments') or []


def assess(lists, now):
    """Return (renewals, problems) from {host: links or None}."""
    up = {h for h, l in lists.items() if l is not None}
    renewals, problems = [], []
    for source in HOSTS:
        if source not in up:
            if source in ALWAYS_ON:
                problems.append(f'{source}: T3 or SSH did not answer')
            continue
        found = {link['label']: link for link in lists[source] if link['label'] in HOSTS}
        for dest in HOSTS:
            if dest == source:
                continue
            link = found.get(dest)
            if link is None:
                problems.append(f'{source} has no link to {dest}')
                continue
            left = datetime.fromisoformat(link['expiresAt'].replace('Z', '+00:00')) - now
            if left < timedelta(days=RENEW_DAYS):
                if dest in up:
                    renewals.append((source, dest, link['urls'], left))
                elif left < timedelta(days=ALERT_DAYS):
                    problems.append(f'{source}->{dest} expires in {left.days} days and {dest} is off')
            elif link['status'] != 'reachable' and source in ALWAYS_ON and dest in ALWAYS_ON:
                problems.append(f'{source}->{dest} is {link["status"]}')
    return renewals, problems


def renew(source, dest, urls):
    pairing = run(dest, 'auth pairing create --ttl 5m --json --label link-renewal-from-' + source + ' 2>/dev/null')
    try:
        code = json.loads(pairing.stdout)['credential']
    except (ValueError, KeyError):
        return False
    alternate = f' --url {shlex.quote(urls[1])}' if len(urls) > 1 else ''
    result = run(source, f'environment link {shlex.quote(urls[0])}{alternate} --pairing-code "$(cat)" --access full-access >/dev/null 2>&1; echo $?', stdin=code)
    return result.stdout.strip().endswith('0')


def notify(problems):
    url, token = os.environ.get('NTFY_URL'), os.environ.get('NTFY_TOKEN')
    if not (url and token):
        return False
    request = urllib.request.Request(url.rstrip('/') + '/homelab', data='\n'.join(problems).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + token, 'Title': 'T3 link mesh needs attention', 'Tags': 'link',
                                              # Cloudflare refuses urllib's default user agent (error 1010).
                                              'User-Agent': 't3-links'})
    urllib.request.urlopen(request, timeout=20).read()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='report only: no renewals and no alert')
    args = parser.parse_args()
    lists = {host: links(host) for host in HOSTS}
    renewals, problems = assess(lists, datetime.now(timezone.utc))
    renewed = []
    for source, dest, urls, left in renewals:
        if args.dry_run:
            renewed.append(f'{source}->{dest} would renew ({left.days} days left)')
        elif renew(source, dest, urls):
            renewed.append(f'{source}->{dest} renewed')
        else:
            problems.append(f'{source}->{dest} renewal failed ({left.days} days left)')
    alerted = bool(problems) and not args.dry_run and notify(problems)
    receipt = {'checkedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'answered': sorted(h for h, l in lists.items() if l is not None),
               'renewed': renewed, 'problems': problems, 'alerted': alerted}
    state = Path.home() / '.local/state/t3-links'
    state.mkdir(parents=True, exist_ok=True)
    (state / 'last.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt, indent=2))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
