import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('tailnet_serve', Path(__file__).parents[1] / 'scripts/tailnet-serve/tailnet-serve.py')
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


def healthy():
    t3 = {'listener': ':443/', 'target': 'http://127.0.0.1:3773', 'answers': True}
    return {host: {'operator': serve.OPERATORS.get(host), 'entries': [t3]} for host in serve.HOSTS}


class EntryTests(unittest.TestCase):
    def test_reads_background_foreground_and_tcp_entries(self):
        config = {
            'TCP': {'443': {'HTTPS': True}, '2222': {'TCPForward': '127.0.0.1:22'}},
            'Web': {'kvant.example.ts.net:443': {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3773'}}}},
            'Foreground': {'abc': {'TCP': {'5173': {'HTTPS': True}},
                                   'Web': {'kvant.example.ts.net:5173': {'Handlers': {'/': {'Proxy': 'http://localhost:5173'}}}}}},
        }
        self.assertEqual(list(serve.entries(config)), [(':2222', '127.0.0.1:22'), (':443/', 'http://127.0.0.1:3773'),
                                                       (':5173/', 'http://localhost:5173')])

    def test_static_files_and_text_are_not_targets(self):
        config = {'Web': {'h:443': {'Handlers': {'/': {'Path': '/srv/www'}, '/hi': {'Text': 'hello'}}}}}
        self.assertEqual(list(serve.entries(config)), [])

    def test_target_forms(self):
        self.assertEqual(serve.address('3000'), ('127.0.0.1', 3000))
        self.assertEqual(serve.address('localhost:5173'), ('localhost', 5173))
        self.assertEqual(serve.address('http://127.0.0.1:3773'), ('127.0.0.1', 3773))
        self.assertEqual(serve.address('https+insecure://localhost'), ('localhost', 443))


class AssessmentTests(unittest.TestCase):
    def test_healthy_fleet_has_no_problems(self):
        self.assertEqual(serve.assess(healthy()), [])

    def test_reports_entry_with_nothing_listening(self):
        results = healthy()
        results['kvant']['entries'].append({'listener': ':5173/', 'target': 'http://127.0.0.1:5173', 'answers': False})
        self.assertEqual(serve.assess(results), ['kvant: tailscale serve :5173/ -> http://127.0.0.1:5173 has nothing listening'])

    def test_expects_sputniks_own_user(self):
        results = healthy()
        results['sputnik']['operator'] = 'onnwee'
        self.assertEqual(serve.assess(results), ['sputnik: Tailscale operator is onnwee, not patrick; '
                                                 'fix with sudo tailscale set --operator=patrick'])

    def test_reports_missing_operator_on_linux_only(self):
        results = healthy()
        results['nuc']['operator'] = ''
        self.assertEqual(serve.assess(results), ['nuc: Tailscale operator is unset, not onnwee; '
                                                 'fix with sudo tailscale set --operator=onnwee'])

    def test_skips_sleeping_laptops_but_not_always_on_hosts(self):
        results = healthy()
        results['soyuz'] = results['sputnik'] = None
        self.assertEqual(serve.assess(results), [])
        results['dozor'] = None
        self.assertEqual(serve.assess(results), ['dozor: SSH or the probe did not answer'])

    def test_reports_probe_error(self):
        results = healthy()
        results['buran'] = {'error': 'tailscale CLI not found'}
        self.assertEqual(serve.assess(results), ['buran: tailscale CLI not found'])


if __name__ == '__main__':
    unittest.main()
