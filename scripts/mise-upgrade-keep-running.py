#!/usr/bin/env python3
"""Run `mise upgrade`, then uninstall the replaced versions that no running process uses.

`mise upgrade --prune` deletes the version it replaced at once, even while a program
started from it is still running. A Claude Code session then loses its Grep tool,
because Claude Code starts its own executable as `rg`. This runs
`mise upgrade --no-prune` with the given arguments, then uninstalls each replaced
version unless a process's executable or command line is inside it. Kept versions
are recorded, and a later run uninstalls them once nothing uses them. A dry run
shows the upgrade without scheduling any removal.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

PROC = Path('/proc')
STATE = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state') / 'mise-upgrade-keep-running/kept.json'
NO_CLEANUP = {'-n', '--dry-run', '--dry-run-code', '-h', '--help'}


def active():
    """Map (tool, version) to install path for every installed version the config selects."""
    listing = json.loads(subprocess.run(['mise', 'ls', '--json', '--installed'], check=True,
                                        capture_output=True, text=True).stdout)
    return {(tool, entry['version']): entry['install_path']
            for tool, entries in listing.items() for entry in entries if entry.get('active')}


def in_use(paths, proc=PROC):
    """Return the paths that hold a running process's executable or a file on its command line."""
    roots = {path: (path.rstrip('/') + '/', os.path.realpath(path) + '/') for path in paths}
    used = set()
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        files = []
        try:
            files.append(os.readlink(entry / 'exe').removesuffix(' (deleted)'))
        except OSError:
            pass
        try:
            files += (entry / 'cmdline').read_bytes().decode(errors='replace').split('\0')
        except OSError:
            pass
        used.update(path for path, prefixes in roots.items() if any(f.startswith(prefixes) for f in files))
    return used


def main(args):
    upgrade = ['mise', 'upgrade', '--no-prune', *[a for a in args if a != '--prune']]
    if NO_CLEANUP.intersection(args):
        return subprocess.run(upgrade).returncode
    before = active()
    code = subprocess.run(upgrade).returncode
    after = active()
    kept = {(tool, version): path for tool, version, path in json.loads(STATE.read_text())} if STATE.exists() else {}
    candidates = {key: path for key, path in {**kept, **before}.items() if key not in after and Path(path).exists()}
    busy = in_use(candidates.values())
    remaining = []
    for (tool, version), path in sorted(candidates.items()):
        if path in busy:
            print(f'Keeping {tool}@{version}: a running process uses it.', file=sys.stderr)
        elif subprocess.run(['mise', 'uninstall', f'{tool}@{version}']).returncode == 0:
            continue
        remaining.append([tool, version, path])
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(remaining, indent=2) + '\n')
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
