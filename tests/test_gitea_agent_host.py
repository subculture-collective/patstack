import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gitea_agent_host', ROOT / 'scripts/gitea-agent-host.py')
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)


class GiteaAgentHostTests(unittest.TestCase):
    def test_identity_guard_raises_without_assert(self):
        with patch.object(host, 'api', return_value={'login': 'human'}):
            with self.assertRaisesRegex(RuntimeError, 'not subcult-agent'):
                host.verify('tea')

    def test_backs_up_the_file_git_global_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp); config_home = home / '.config'
            self.assertEqual(host.global_gitconfig(home, config_home), home / '.gitconfig')
            (config_home / 'git').mkdir(parents=True)
            (config_home / 'git/config').write_text('[user]\n')
            self.assertEqual(host.global_gitconfig(home, config_home), config_home / 'git/config')
            (home / '.gitconfig').write_text('[core]\n')
            self.assertEqual(host.global_gitconfig(home, config_home), home / '.gitconfig')

    def test_transport_sends_credentials_first_and_backs_up_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp); config_home = home / '.config'
            (home / '.gitconfig').write_text('[user]\n\tname = x\n')
            env = {'HOME': tmp, 'XDG_CONFIG_HOME': str(config_home), 'GIT_CONFIG_NOSYSTEM': '1'}
            with patch.dict(os.environ, env):
                backup = host.proactive_auth(home, config_home)
                self.assertEqual(Path(backup).read_text(), '[user]\n\tname = x\n')
                value = subprocess.run(['git', 'config', '--global', '--get', host.PROACTIVE_AUTH_KEY],
                                       capture_output=True, text=True).stdout.strip()
                self.assertEqual(value, 'basic')
                self.assertIsNone(host.proactive_auth(home, config_home))
            self.assertEqual(sorted(p.name for p in home.iterdir() if p.name.startswith('.gitconfig')),
                             ['.gitconfig', Path(backup).name])


if __name__ == '__main__':
    unittest.main()
