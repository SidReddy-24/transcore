import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from transcore.licensing import DEMO_DURATION_SECONDS, LicenseManager

ROOT = Path(__file__).resolve().parents[1]


class LicenseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copy(ROOT / 'TransCore.license', self.root / 'TransCore.license')
        self.package = self.root / 'transcore'
        self.package.mkdir()
        shutil.copy(ROOT / 'transcore' / 'license_public_key.pem', self.package / 'license_public_key.pem')
        self.now = [1_800_000_000]
        self.registry_read = patch('transcore.licensing._read_registry_state', return_value=None)
        self.registry_write = patch('transcore.licensing._write_registry_state')
        self.registry_read.start()
        self.registry_write.start()
        self.addCleanup(self.registry_write.stop)
        self.addCleanup(self.registry_read.stop)
        self.manager = LicenseManager(self.root, strict=True, state_dir=self.root / 'state',
                                      machine_id='A' * 32, clock=lambda: self.now[0],
                                      protector=(lambda data: data, lambda data: data))

    def tearDown(self):
        self.temp.cleanup()

    def test_demo_starts_on_first_launch_and_persists(self):
        state = self.manager.status()
        self.assertTrue(state['valid'])
        self.assertEqual(state['type'], 'demo')
        self.assertEqual(state['remaining_seconds'], DEMO_DURATION_SECONDS)
        self.now[0] += 37
        self.assertEqual(self.manager.status()['remaining_seconds'], DEMO_DURATION_SECONDS - 37)

    def test_demo_expires_at_72_hours(self):
        self.assertTrue(self.manager.status()['valid'])
        self.now[0] += DEMO_DURATION_SECONDS
        state = self.manager.status()
        self.assertFalse(state['valid'])
        self.assertIn('expired', state['message'])

    def test_clock_rollback_is_rejected(self):
        self.manager.status()
        self.now[0] += 120
        self.manager.status()
        self.now[0] -= 120
        state = self.manager.status()
        self.assertFalse(state['valid'])
        self.assertIn('backwards', state['message'])

    def test_modified_demo_license_is_rejected(self):
        envelope = json.loads((self.root / 'TransCore.license').read_text())
        envelope['signature'] = 'A' * len(envelope['signature'])
        (self.root / 'TransCore.license').write_text(json.dumps(envelope))
        self.assertFalse(self.manager.status()['valid'])


if __name__ == '__main__':
    unittest.main()
