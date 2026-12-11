#!/usr/bin/env python3
"""Preview, back up, deploy and verify the personal T3 fleet scope."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def snapshot(path):
    path = Path(path)
    if path.is_symlink():
        return {'link': os.readlink(path)}
    if path.is_file():
        return {'hash': hashlib.sha256(path.read_bytes()).hexdigest(),
                'mode': path.stat().st_mode & 0o777}
    if path.is_dir():
        return {p.name: snapshot(p) for p in sorted(path.iterdir())}
    return None


# Client MCP config files and the key that holds their servers.
CLIENTS = {
    'codex': ('.codex/config.toml', 'mcp_servers'),
    'claude': ('.claude.json', 'mcpServers'),
    'copilot': ('.copilot/mcp-config.json', 'mcpServers'),
    'cursor': ('.cursor/mcp.json', 'mcpServers'),
    'opencode': ('.config/opencode/opencode.json', 'mcp'),
    # T3 links the first into its Antigravity profile; its Tools page reads the second.
    'antigravity': ('.gemini/config/mcp_config.json', 'mcpServers'),
    'antigravity-ide': ('.gemini/antigravity/mcp_config.json', 'mcpServers'),
}
# Codex, Claude and Antigravity configs are created when missing and must match
# the source. The other clients are managed only where their config already
# exists, and a server name they already define is left to its local owner.
STRICT = ('codex', 'claude', 'antigravity', 'antigravity-ide')


def render(client, spec):
    spec = {k: v for k, v in spec.items() if k != 'clients'}
    if client in ('codex', 'cursor'):
        return spec
    if client.startswith('antigravity'):
        return {'serverUrl': spec['url']} if 'url' in spec else spec
    if client in ('claude', 'copilot'):
        entry = {'type': 'http', **spec} if 'url' in spec else {'type': 'stdio', **spec}
        return {**entry, 'tools': ['*']} if client == 'copilot' else entry
    if 'url' in spec:
        return {'type': 'remote', 'url': spec['url'], 'enabled': True}
    entry = {'type': 'local', 'command': [spec['command'], *spec.get('args', [])], 'enabled': True}
    return {**entry, 'environment': spec['env']} if spec.get('env') else entry


def read_servers(home, client):
    relative, key = CLIENTS[client]
    path = home / relative
    if not path.exists():
        return {} if client in STRICT else None
    text = path.read_text()
    return (tomllib.loads(text) if client == 'codex' else json.loads(text or '{}')).get(key, {})


def wanted_servers(payload, client):
    default = payload.get('mcpClients') or ('codex', 'claude')
    return {name: spec for name, spec in payload['mcpServers'].items() if client in spec.get('clients', default)}


def toml_key(text):
    return [a or b or c for a, b, c in re.findall(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|([A-Za-z0-9_-]+)', text)]


def drop_toml_tables(text, names):
    """Remove [mcp_servers.<name>] tables and their subtables from Codex TOML."""
    kept, skipping = [], False
    for line in text.splitlines(keepends=True):
        header = re.match(r'\s*\[\[?([^\]]+)\]\]?\s*(#.*)?$', line)
        if header:
            parts = toml_key(header.group(1))
            skipping = len(parts) > 1 and parts[0] == 'mcp_servers' and parts[1] in names
        if not skipping:
            kept.append(line)
    return ''.join(kept)


def remote(command, payload):
    home = Path.home()
    state = home / '.local/state/t3-fleet'
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    planfile = state / 'plan.json'
    if command == 'rollback':
        return rollback(home, state / Path(payload['run']).name)
    # Subsets owns user skill views after takeover; skip its roots and keep managing MCP config.
    ownership = home / '.local/state/subsets-fleet/profiles/ownership.json'
    owned = set(json.loads(ownership.read_text()).get('roots', {}).values()) if ownership.exists() else set()
    payload = dict(payload)
    payload['subsetsOwned'] = sorted(p for p in payload['skills'] if str((home / p).parent) in owned)
    payload['skills'] = {p: files for p, files in payload['skills'].items() if p not in payload['subsetsOwned']}
    if command == 'plan':
        payload['before'] = {p: snapshot(home / p) for p in payload['skills']}
        payload['preservedSkills'] = [p for p, before in payload['before'].items()
            if payload.get('additive') and (
                any(parent.is_symlink() for parent in (home / p).parents if parent != home)
                or (before is not None and before != desired_snapshot(payload['skills'][p])))]
        payload['configBefore'] = {relative: snapshot(home / relative) for relative, _ in CLIENTS.values()}
        additions, removals, preserved = {}, {}, {}
        for client in CLIENTS:
            current = read_servers(home, client)
            if current is None:
                continue
            additions[client], preserved[client] = [], []
            removals[client] = [name for name in payload.get('retiredMcpServers', []) if name in current]
            for name, spec in wanted_servers(payload, client).items():
                wanted = render(client, spec)
                if client == 'claude' and name in payload.get('claudeAccountManaged', []):
                    if name in current:
                        backups = list(state.glob('*/before/.claude.json'))
                        introduced = any(name not in json.loads(p.read_text() or '{}').get('mcpServers', {}) for p in backups)
                        if current[name] != wanted or not introduced:
                            raise RuntimeError('Preserve preexisting account MCP entry: ' + name)
                        removals[client].append(name)
                    continue
                if name not in current:
                    additions[client].append(name)
                elif client not in STRICT:
                    preserved[client].append(name)
                elif any(current[name].get(k) != v for k, v in wanted.items()):
                    raise RuntimeError(f'Preserve conflicting {client} MCP entry: {name}')
        payload['additions'] = additions
        payload['removals'] = removals
        planfile.write_text(json.dumps(payload))
        planfile.chmod(0o600)
        print(json.dumps({'skillsChanged': [p for p, before in payload['before'].items() if p not in payload['preservedSkills'] and before != desired_snapshot(payload['skills'][p])], 'preservedSkills': payload['preservedSkills'], 'subsetsOwned': payload['subsetsOwned'], 'mcpAdditions': additions, 'mcpRemovals': removals, 'mcpKeptLocal': preserved}))
        return
    if not planfile.exists():
        raise RuntimeError('No preview at ' + str(planfile) + '; run plan first')
    plan = json.loads(planfile.read_text())
    if plan.get('subsetsOwned', []) != payload['subsetsOwned']:
        raise RuntimeError('Subsets ownership changed since plan; preview again')
    if plan.get('revision') != payload['revision'] or plan['skills'] != payload['skills'] or plan['mcpServers'] != payload['mcpServers'] or plan.get('additive') != payload.get('additive') \
            or plan.get('mcpClients') != payload.get('mcpClients') or plan.get('retiredMcpServers') != payload.get('retiredMcpServers'):
        raise RuntimeError('Source changed since plan; preview again')
    managed_skills = {p: files for p, files in payload['skills'].items() if p not in plan.get('preservedSkills', [])}
    if command == 'apply':
        for p, expected in {**plan['before'], **plan['configBefore']}.items():
            if snapshot(home / p) != expected:
                raise RuntimeError('Destination changed since preview: ' + p)
        run = state / str(time.time_ns())
        run.mkdir(mode=0o700)
        (run / 'plan.json').write_text(json.dumps(plan))
        (run / 'plan.json').chmod(0o600)
        for relative, files in managed_skills.items():
            path = home / relative
            if snapshot(path) == desired_snapshot(files):
                continue
            backup = run / 'before' / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() or path.is_symlink():
                if path.is_dir() and not path.is_symlink():
                    shutil.copytree(path, backup, symlinks=True)
                elif path.is_symlink():
                    backup.symlink_to(os.readlink(path))
                else:
                    shutil.copy2(path, backup)
            temp = path.with_name(path.name + '.t3-fleet-new')
            if temp.exists():
                raise RuntimeError('Preserve pending destination: ' + str(temp))
            temp.parent.mkdir(parents=True, exist_ok=True)
            if 'link' in files:
                temp.symlink_to(files['link'])
            else:
                temp.mkdir()
                for name, entry in files.items():
                    dest = temp / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(base64.b64decode(entry['content']))
                    dest.chmod(entry['mode'])
            if path.is_symlink() or path.is_file():
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
            os.replace(temp, path)
        for client, names in plan['additions'].items():
            removals = plan['removals'][client]
            if not names and not removals:
                continue
            relative, key = CLIENTS[client]
            path = home / relative
            old = path.read_bytes() if path.exists() else b''
            mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
            backup = run / 'before' / relative
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(old); backup.chmod(0o600)
            if client == 'codex':
                content = drop_toml_tables(old.decode(), removals) + '\n'
                for name in names:
                    content += '\n[mcp_servers.' + json.dumps(name) + ']\n'
                    for field, value in render(client, payload['mcpServers'][name]).items():
                        encoded = '{' + ', '.join(json.dumps(k) + ' = ' + json.dumps(v) for k, v in value.items()) + '}' if isinstance(value, dict) else json.dumps(value)
                        content += field + ' = ' + encoded + '\n'
                left = [name for name in removals if name in tomllib.loads(content).get('mcp_servers', {})]
                if left:
                    raise RuntimeError('Could not remove Codex MCP entries; edit them by hand: ' + ', '.join(left))
            else:
                config = json.loads(old) if old else {}
                for name in removals:
                    del config[key][name]
                for name in names:
                    config.setdefault(key, {})[name] = render(client, payload['mcpServers'][name])
                content = json.dumps(config, indent=2) + '\n'
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + '.t3-fleet-new')
            temp.write_text(content);temp.chmod(mode)
            if (path.read_bytes() if path.exists() else b'') != old:
                temp.unlink()
                raise RuntimeError('Config changed during deployment; preview again: ' + relative)
            os.replace(temp, path)
        (run / 'after.json').write_text(json.dumps({p: snapshot(home / p) for p in {**plan['before'], **plan['configBefore']}}))
        print('Backup and deployment receipt: ' + str(run))
    failures = [p for p, files in managed_skills.items() if snapshot(home / p) != desired_snapshot(files)]
    for client in CLIENTS:
        current = read_servers(home, client)
        if current is None:
            continue
        failures += [f'{client}: retired {name} still present' for name in payload.get('retiredMcpServers', []) if name in current]
        for name, spec in wanted_servers(payload, client).items():
            if client == 'claude' and name in payload.get('claudeAccountManaged', []):
                if name in current:
                    failures.append('duplicate account MCP: ' + name)
                continue
            if client not in STRICT:
                if name not in current:
                    failures.append(client + ':' + name)
                continue
            if any(current.get(name, {}).get(k) != v for k, v in render(client, spec).items()):
                failures.append(client + ':' + name)
    if failures:
        raise RuntimeError('Verification failed: ' + ', '.join(failures))
    print(json.dumps({'verifiedSkillDirectories': len(managed_skills), 'preservedSkills': plan.get('preservedSkills', []), 'subsetsOwned': payload['subsetsOwned'], 'sharedMcpServers': list(payload['mcpServers']), 'revision': payload['revision']}))


def rollback(home, run):
    plan = json.loads((run / 'plan.json').read_text())
    after = json.loads((run / 'after.json').read_text())
    before = {**plan['before'], **plan['configBefore']}
    changed = [p for p in after if after[p] != before[p]]
    for relative in changed:
        if snapshot(home / relative) != after[relative]:
            raise RuntimeError('Changed since deployment; preserve it: ' + relative)
    for relative in changed:
        path, backup = home / relative, run / 'before' / relative
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
        if before[relative] is None:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if backup.is_symlink():
            path.symlink_to(os.readlink(backup))
        elif backup.is_dir():
            shutil.copytree(backup, path, symlinks=True)
        else:
            shutil.copy2(backup, path)
            path.chmod(before[relative]['mode'])
    print(json.dumps({'restored': changed, 'run': str(run)}))


def desired_snapshot(files):
    if 'link' in files:
        return files
    result = {}
    for name, entry in files.items():
        node = result
        parts = name.split('/')
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = {'hash': hashlib.sha256(base64.b64decode(entry['content'])).hexdigest(), 'mode': entry['mode']}
    return result


def main():
    manifest = json.loads((ROOT / 'catalog/t3-fleet.json').read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['plan', 'apply', 'verify', 'rollback'])
    parser.add_argument('--host', required=True, choices=manifest['hosts'])
    parser.add_argument('--additive', action='store_true', help='Install missing skills while preserving differing existing owners and linked roots')
    parser.add_argument('--run', help='Receipt directory name for rollback')
    args = parser.parse_args()
    if args.command == 'rollback' and not args.run:
        parser.error('--run required')
    host_home = manifest.get('hostHomes', {}).get(args.host, '/home/onnwee')
    host_python = manifest.get('hostPython', {}).get(args.host, 'python3')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()

    def committed_files(source):
        files = {}
        for path in sorted(source.rglob('*')):
            if not path.is_file():
                continue
            relative = str(path.relative_to(ROOT))
            committed = subprocess.check_output(['git', 'show', 'HEAD:' + relative], cwd=ROOT)
            if path.read_bytes() != committed:
                raise RuntimeError('Commit selected source before deployment: ' + relative)
            files[str(path.relative_to(source))] = {'content': base64.b64encode(committed).decode(), 'mode': path.stat().st_mode & 0o777}
        return files

    def fill(value):
        if isinstance(value, str):
            return value.replace('{home}', host_home)
        if isinstance(value, list):
            return [fill(v) for v in value]
        return {k: fill(v) for k, v in value.items()} if isinstance(value, dict) else value

    skills = {}
    for folder in manifest['skillSources']:
        for source in sorted((ROOT / folder).iterdir()):
            if not (source / 'SKILL.md').exists():
                continue
            root = '.codex/skills' if folder == 'skills' else '.agents/skills'
            skills[root + '/' + source.name] = committed_files(source)
            skills['.claude/skills/' + source.name] = {'link': host_home + '/' + root + '/' + source.name}
    # Helper directories (MCP wrappers) deploy, back up and verify like skill directories.
    for source, target in manifest.get('fleetDirectories', {}).items():
        skills[target] = committed_files(ROOT / source)
    mcp_servers = {name: fill({**spec, **manifest.get('hostMcpOverrides', {}).get(args.host, {}).get(name, {})}) for name, spec in manifest['mcpServers'].items()}
    payload = {'additive': args.additive, 'revision': revision, 'skills': skills, 'mcpServers': mcp_servers, 'claudeAccountManaged': manifest.get('claudeAccountManaged', []),
               'mcpClients': manifest.get('mcpClients'), 'retiredMcpServers': manifest.get('retiredMcpServers', []), 'run': args.run}
    code = "__file__ = '/tmp/t3-fleet-deployer.py'\n" + Path(__file__).read_text().replace("if __name__ == '__main__':\n    main()", "remote(sys.argv[1], json.load(sys.stdin))")
    command = [host_python, '-c', code, args.command] if args.host == 'kvant' else ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', args.host, shlex.join([host_python, '-c', code, args.command])]
    subprocess.run(command, input=json.dumps(payload), text=True, check=True)


if __name__ == '__main__':
    main()
