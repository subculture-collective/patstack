import os
from pathlib import Path
import subprocess
import tempfile
import unittest

LAUNCHER = Path(__file__).resolve().parents[1] / 'scripts/claude-launcher'


class ClaudeLauncherTests(unittest.TestCase):
    def trace(self, *args):
        with tempfile.TemporaryDirectory() as folder:
            bin_dir = Path(folder)
            claude = bin_dir / 'claude-real'
            claude.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n')
            mise = bin_dir / 'mise'
            mise.write_text(f'#!/bin/sh\n[ "$1" = which ] && printf "%s\\n" "{claude}"\n')
            claude.chmod(0o755)
            mise.chmod(0o755)
            env = dict(os.environ, PATH=f'{bin_dir}:/usr/bin:/bin', PS4='+ ')
            result = subprocess.run(['bash', '-x', str(LAUNCHER), *args], env=env, capture_output=True, text=True,
                                    check=True)
            execs = [line for line in result.stderr.splitlines() if line.startswith('+ exec ')]
            return execs[-1].replace(str(claude), 'claude-real'), result.stdout.strip()

    def test_embedded_ugrep_call_keeps_its_name(self):
        call, out = self.trace('-G', '--ignore-files', '--hidden', 'needle', 'file')
        self.assertEqual(call, '+ exec -a ugrep claude-real -G --ignore-files --hidden needle file')
        self.assertEqual(out, '-G --ignore-files --hidden needle file')

    def test_embedded_bfs_call_keeps_its_name(self):
        call, _ = self.trace('-S', 'dfs', '-regextype', 'findutils-default', '.', '-name', 'x')
        self.assertEqual(call, '+ exec -a bfs claude-real -S dfs -regextype findutils-default . -name x')

    def test_ordinary_calls_are_unchanged(self):
        self.assertEqual(self.trace('--version')[0], '+ exec claude-real --version')
        self.assertEqual(self.trace()[0], '+ exec claude-real')
        self.assertEqual(self.trace('-G')[0], '+ exec claude-real -G')


if __name__ == '__main__':
    unittest.main()
