from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('t3_links', Path(__file__).parents[1] / 'scripts/t3-links/t3-links.py')
links = importlib.util.module_from_spec(spec)
spec.loader.exec_module(links)

NOW = datetime(2026, 12, 11, tzinfo=timezone.utc)


def link(dest, days=30, status='reachable'):
    expires = (NOW + timedelta(days=days)).isoformat().replace('+00:00', 'Z')
    return {'label': dest, 'status': status, 'expiresAt': expires, 'urls': [f'https://{dest}.example', f'http://{dest}.example:3775']}


def mesh():
    return {source: [link(dest) for dest in links.HOSTS if dest != source] for source in links.HOSTS}


class LinkAssessmentTests(unittest.TestCase):
    def test_full_mesh_needs_nothing(self):
        self.assertEqual(links.assess(mesh(), NOW), ([], []))

    def test_renews_link_close_to_expiry_when_destination_answers(self):
        lists = mesh()
        lists['kvant'][0] = link(lists['kvant'][0]['label'], days=5)
        renewals, problems = links.assess(lists, NOW)
        self.assertEqual([(s, d) for s, d, _, _ in renewals], [('kvant', 'soyuz')])
        self.assertEqual(renewals[0][2][0], 'https://soyuz.example')
        self.assertEqual(problems, [])

    def test_alerts_when_expiring_link_cannot_be_renewed(self):
        lists = mesh()
        lists['kvant'][0] = link('soyuz', days=2)
        lists['soyuz'] = None
        renewals, problems = links.assess(lists, NOW)
        self.assertEqual(renewals, [])
        self.assertEqual(problems, ['kvant->soyuz expires in 2 days and soyuz is off'])

    def test_ignores_sleeping_laptops_but_not_always_on_hosts(self):
        lists = mesh()
        lists['sputnik'] = None
        lists['kvant'] = [l if l['label'] != 'sputnik' else link('sputnik', status='unreachable') for l in lists['kvant']]
        self.assertEqual(links.assess(lists, NOW), ([], []))
        lists['nuc'] = None
        self.assertEqual(links.assess(lists, NOW)[1], ['nuc: T3 or SSH did not answer'])

    def test_reports_missing_and_unreachable_links_between_servers(self):
        lists = mesh()
        lists['almaz'] = [l for l in lists['almaz'] if l['label'] != 'buran']
        lists['dozor'] = [l if l['label'] != 'nuc' else link('nuc', status='unreachable') for l in lists['dozor']]
        self.assertEqual(links.assess(lists, NOW)[1], ['almaz has no link to buran', 'dozor->nuc is unreachable'])


if __name__ == '__main__':
    unittest.main()
