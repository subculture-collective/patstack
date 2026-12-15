import contextlib
import importlib.util
import io
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('public_edition', ROOT / 'scripts/public-edition.py')
edition = importlib.util.module_from_spec(spec)
spec.loader.exec_module(edition)


class PublicEditionTest(unittest.TestCase):
    def test_compatibility_moves_into_metadata(self):
        text = '---\nname: x\ndescription: d\ncompatibility: Needs Bun.\nmetadata:\n  a: b\n---\n# x\n'
        out = edition.move_to_metadata(text, ['compatibility'])
        self.assertIn('metadata:\n  a: b\n  compatibility: Needs Bun.\n---', out)
        self.assertNotIn('\ncompatibility:', out)

    def test_every_listed_skill_exists_and_check_passes(self):
        config = json.loads((ROOT / 'catalog/public-edition.json').read_text())
        for name in config['skills']:
            edition.source_dir(name)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / 'provenance.json').write_text('{"skills": [], "files": {}}')
            for name in config['skills']:
                (target / 'skills' / name).mkdir(parents=True)
                (target / 'skills' / name / 'LICENSE').write_text('MIT License\n')
            edition.export(target, check_only=True)

    def test_forbidden_text_refuses_the_export(self):
        config = json.loads((ROOT / 'catalog/public-edition.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / 'provenance.json').write_text('{"skills": [], "files": {}}')
            for name in config['skills']:
                (target / 'skills' / name).mkdir(parents=True)
                (target / 'skills' / name / 'LICENSE').write_text('MIT License\n')
            # A synthetic probe: real fleet names or addresses would end up in CI logs.
            probe = 'Subsets'
            rule = next(i for i, p in enumerate(config['forbidden']) if re.search(p, probe))
            leak = edition.source_dir(config['skills'][0]) / 'leak-probe.md'
            stderr = io.StringIO()
            try:
                leak.write_text(f'See the {probe} list.\n')
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(stderr):
                    edition.export(target, check_only=True)
            finally:
                leak.unlink()
            self.assertFalse((target / '.skills-export').exists())
            self.assertIn(f'leak-probe.md:1: matches forbidden rule {rule} ', stderr.getvalue())
            self.assertNotIn(probe, stderr.getvalue())

    def test_license_comes_from_any_earlier_name(self):
        # Merged skills have several retired names; the published copy may use any of them.
        config = json.loads((ROOT / 'catalog/public-edition.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / 'provenance.json').write_text('{"skills": [], "files": {}}')
            for name in config['skills']:
                old = 'pg-plan-reader' if name == 'postgres' else name
                (target / 'skills' / old).mkdir(parents=True)
                (target / 'skills' / old / 'LICENSE').write_text('MIT License\n')
            edition.export(target, check_only=True)

    def test_differing_earlier_licenses_refuse_the_export(self):
        config = json.loads((ROOT / 'catalog/public-edition.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / 'provenance.json').write_text('{"skills": [], "files": {}}')
            for name in config['skills']:
                olds = {'pg-plan-reader': 'MIT', 'schema-migrator': 'Apache'} if name == 'postgres' else {name: 'MIT'}
                for old, text in olds.items():
                    (target / 'skills' / old).mkdir(parents=True)
                    (target / 'skills' / old / 'LICENSE').write_text(text)
            stderr = io.StringIO()
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(stderr):
                edition.export(target, check_only=True)
            self.assertIn('Earlier copies of postgres have different licenses', stderr.getvalue())


if __name__ == '__main__':
    unittest.main()
