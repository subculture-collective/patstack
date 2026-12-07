import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('mise_upgrade_keep_running', ROOT / 'scripts/mise-upgrade-keep-running.py')
upgrade = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)


class FakeMise:
    """Answer `mise ls` from a queue of listings and record every other call."""

    def __init__(self, *listings):
        self.listings = list(listings)
        self.calls = []

    def __call__(self, command, **kwargs):
        if command[:2] == ['mise', 'ls']:
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(self.listings.pop(0)))
        self.calls.append(command[1:])
        return subprocess.CompletedProcess(command, 0)


class MiseUpgradeKeepRunningTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / 'state/kept.json'
        patch.object(upgrade, 'STATE', self.state).start()
        self.addCleanup(patch.stopall)

    def install(self, tool, version):
        path = self.root / 'installs' / tool / version
        path.mkdir(parents=True)
        return str(path)

    def listing(self, **tools):
        return {tool: [{'version': version, 'install_path': path, 'active': True}] for tool, (version, path) in tools.items()}

    def test_finds_running_executables_and_command_line_files(self):
        claude, node, idle = self.install('claude', '1'), self.install('node', '2'), self.install('codex', '3')
        proc = self.root / 'proc'
        for pid in ['10', '11', '12', 'self']:
            (proc / pid).mkdir(parents=True)
        (proc / '10/exe').symlink_to(claude + '/claude (deleted)')
        (proc / '11/cmdline').write_bytes(b'/usr/bin/node\0' + f'{node}/lib/cli.js\0--flag\0'.encode())
        (proc / '12/exe').symlink_to(idle + '-old/codex')
        (proc / 'self/exe').symlink_to(idle + '/codex')
        self.assertEqual(upgrade.in_use([claude, node, idle], proc), {claude, node})

    def test_keeps_a_replaced_version_in_use_and_removes_it_on_a_later_run(self):
        claude1, claude2 = self.install('claude', '1'), self.install('claude', '2')
        codex1, codex2 = self.install('codex', '1'), self.install('codex', '2')
        new = self.listing(claude=('2', claude2), codex=('2', codex2))
        mise = FakeMise(self.listing(claude=('1', claude1), codex=('1', codex1)), new)
        with patch.object(upgrade.subprocess, 'run', mise), patch.object(upgrade, 'in_use', return_value={claude1}):
            self.assertEqual(upgrade.main(['--bump', '--prune']), 0)
        self.assertEqual(mise.calls, [['upgrade', '--no-prune', '--bump'], ['uninstall', 'codex@1']])
        self.assertEqual(json.loads(self.state.read_text()), [['claude', '1', claude1]])

        mise = FakeMise(new, new)
        with patch.object(upgrade.subprocess, 'run', mise), patch.object(upgrade, 'in_use', return_value=set()):
            self.assertEqual(upgrade.main(['--bump']), 0)
        self.assertEqual(mise.calls, [['upgrade', '--no-prune', '--bump'], ['uninstall', 'claude@1']])
        self.assertEqual(json.loads(self.state.read_text()), [])

    def test_forgets_a_kept_version_that_is_selected_again(self):
        claude1 = self.install('claude', '1')
        self.state.parent.mkdir(parents=True)
        self.state.write_text(json.dumps([['claude', '1', claude1]]))
        same = self.listing(claude=('1', claude1))
        mise = FakeMise(same, same)
        with patch.object(upgrade.subprocess, 'run', mise), patch.object(upgrade, 'in_use', return_value=set()):
            upgrade.main([])
        self.assertEqual(mise.calls, [['upgrade', '--no-prune']])
        self.assertEqual(json.loads(self.state.read_text()), [])

    def test_dry_run_schedules_no_removal_and_cleans_nothing(self):
        mise = FakeMise()
        with patch.object(upgrade.subprocess, 'run', mise):
            upgrade.main(['--bump', '--prune', '--dry-run'])
        self.assertEqual(mise.calls, [['upgrade', '--no-prune', '--bump', '--dry-run']])
        self.assertFalse(self.state.exists())


if __name__ == '__main__':
    unittest.main()
