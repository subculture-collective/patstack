#!/usr/bin/env python3
"""Check Tailscale Serve entries and the Tailscale operator across the fleet.

Agents publish dev servers with `tailscale serve --bg` and remove the entry with
`off` when they stop the server (instructions/WORKING.md). This check runs on
Kvant once a day. It sends itself to each host over SSH and runs there with
--probe, then reports two problems: a serve entry whose target no longer
answers, and a Linux host whose Tailscale operator is not its agent user (agents there
cannot run `tailscale serve` without sudo). Problems go to the ntfy `homelab`
topic when NTFY_URL and NTFY_TOKEN are set (the systemd unit reads
/etc/ntfy-publisher/env). Laptops are often off, so they are skipped when they
do not answer. Receipt: ~/.local/state/tailnet-serve/last.json.

    tailnet-serve.py [--dry-run]
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import urllib.request
from urllib.parse import urlsplit

HOSTS = ['soyuz', 'kvant', 'almaz', 'dozor', 'nuc', 'buran', 'sputnik']
ALWAYS_ON = {'kvant', 'almaz', 'dozor', 'nuc', 'buran'}
# The macOS app on Soyuz accepts serve changes from the logged-in user and has no operator.
OPERATORS = {'kvant': 'onnwee', 'almaz': 'onnwee', 'dozor': 'onnwee', 'nuc': 'onnwee', 'buran': 'onnwee', 'sputnik': 'patrick'}
TAILSCALE = ['tailscale', '/usr/local/bin/tailscale', '/Applications/Tailscale.app/Contents/MacOS/Tailscale']


def entries(config):
    """Yield (listener, target) for each proxy and TCP forward, foreground sessions included."""
    for port, tcp in (config.get('TCP') or {}).items():
        if tcp.get('TCPForward'):
            yield f':{port}', tcp['TCPForward']
    for site, web in (config.get('Web') or {}).items():
        for path, handler in (web.get('Handlers') or {}).items():
            if handler.get('Proxy'):
                yield f':{site.rsplit(":", 1)[-1]}{path}', handler['Proxy']
    for session in (config.get('Foreground') or {}).values():
        yield from entries(session)


def address(target):
    """Return the host and port a serve target points at."""
    if target.isdigit():
        return '127.0.0.1', int(target)
    url = urlsplit(target if '://' in target else 'tcp://' + target)
    return url.hostname or '127.0.0.1', url.port or (443 if url.scheme.startswith('https') else 80)


def answers(host, port):
    try:
        socket.create_connection((host, port), timeout=3).close()
        return True
    except OSError:
        return False


def probe():
    """Run on the checked host: its operator, and each serve entry with whether its target answers."""
    tailscale = next((path for path in TAILSCALE if shutil.which(path)), None)
    if not tailscale:
        return {'error': 'tailscale CLI not found'}

    def read(*args):
        result = subprocess.run([tailscale, *args], capture_output=True, text=True, timeout=30)
        return json.loads(result.stdout) if result.returncode == 0 and result.stdout.strip() else None

    prefs = read('debug', 'prefs') or {}
    config = read('serve', 'status', '--json') or {}
    return {'operator': prefs.get('OperatorUser'),
            'entries': [{'listener': listener, 'target': target, 'answers': answers(*address(target))}
                        for listener, target in entries(config)]}


def collect(host):
    """Probe one host with this script's own source; None when it did not answer."""
    if socket.gethostname().split('.')[0] == host:
        return probe()
    argv = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', host, 'python3 - --probe']
    try:
        result = subprocess.run(argv, input=Path(__file__).read_text(), capture_output=True, text=True, timeout=120)
        return json.loads(result.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        return None


def assess(results):
    """Return problems from {host: probe result or None}."""
    problems = []
    for host in HOSTS:
        result = results.get(host)
        if result is None:
            if host in ALWAYS_ON:
                problems.append(f'{host}: SSH or the probe did not answer')
            continue
        if result.get('error'):
            problems.append(f'{host}: {result["error"]}')
            continue
        operator = OPERATORS.get(host)
        if operator and result.get('operator') != operator:
            problems.append(f'{host}: Tailscale operator is {result.get("operator") or "unset"}, not {operator}; '
                            f'fix with sudo tailscale set --operator={operator}')
        for entry in result.get('entries', []):
            if not entry['answers']:
                problems.append(f'{host}: tailscale serve {entry["listener"]} -> {entry["target"]} has nothing listening')
    return problems


def notify(problems):
    url, token = os.environ.get('NTFY_URL'), os.environ.get('NTFY_TOKEN')
    if not (url and token):
        return False
    request = urllib.request.Request(url.rstrip('/') + '/homelab', data='\n'.join(problems).encode(), method='POST',
                                     headers={'Authorization': 'Bearer ' + token, 'Title': 'Tailnet serve check needs attention',
                                              'Tags': 'electric_plug',
                                              # Cloudflare refuses urllib's default user agent (error 1010).
                                              'User-Agent': 'tailnet-serve'})
    urllib.request.urlopen(request, timeout=20).read()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dry-run', action='store_true', help='report only: no alert')
    parser.add_argument('--probe', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(probe()))
        return 0
    results = {host: collect(host) for host in HOSTS}
    problems = assess(results)
    alerted = bool(problems) and not args.dry_run and notify(problems)
    receipt = {'checkedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'),
               'answered': sorted(host for host, result in results.items() if result is not None),
               'results': results, 'problems': problems, 'alerted': alerted}
    state = Path.home() / '.local/state/tailnet-serve'
    state.mkdir(parents=True, exist_ok=True)
    (state / 'last.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({key: receipt[key] for key in ('checkedAt', 'answered', 'problems', 'alerted')}, indent=2))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
