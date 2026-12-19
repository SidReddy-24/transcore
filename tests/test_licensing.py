import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from transcore.licensing import (DEMO_DURATION_SECONDS, LicenseManager,
                                 activation_code, canonical_json)


class LicenseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "transcore").mkdir()
        self.private_key = Ed25519PrivateKey.generate()
        public_path = self.root / "transcore" / "license_public_key.pem"
        public_path.write_bytes(self.private_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        self.now = [1_800_000_000]
        self.machine_id = "A" * 32
        self.registry_read = patch("transcore.licensing._read_registry_state", return_value=None)
        self.registry_write = patch("transcore.licensing._write_registry_state")
        self.registry_read.start()
        self.registry_write.start()
        self.addCleanup(self.registry_write.stop)
        self.addCleanup(self.registry_read.stop)
        self.manager = LicenseManager(self.root, strict=True, state_dir=self.root / "state",
                                      machine_id=self.machine_id, clock=lambda: self.now[0],
                                      protector=(lambda data: data, lambda data: data))
        self.manager.public_key_path = public_path
        self.demo_payload = {
            "product": "TransCore", "license_id": "TC-DEMO-TEST-001", "type": "demo",
            "machine_ids": [self.machine_id], "issued_at": self.now[0],
            "expires_at": self.now[0] + DEMO_DURATION_SECONDS, "max_channels": 50,
        }
        self.write_license(self.demo_payload)

    def write_license(self, payload):
        payload_bytes = canonical_json(payload)
        signature = self.private_key.sign(payload_bytes)
        envelope = {"payload": base64.b64encode(payload_bytes).decode("ascii"),
                    "signature": base64.b64encode(signature).decode("ascii")}
        (self.root / "TransCore.license").write_text(json.dumps(envelope), encoding="utf-8")
        return activation_code(payload_bytes, signature)

    def tearDown(self):
        self.temp.cleanup()

    def test_demo_uses_signed_expiry_and_persists_countdown(self):
        state = self.manager.status()
        self.assertTrue(state["valid"])
        self.assertEqual(state["type"], "demo")
        self.assertEqual(state["remaining_seconds"], DEMO_DURATION_SECONDS)
        self.now[0] += 37
        self.assertEqual(self.manager.status()["remaining_seconds"], DEMO_DURATION_SECONDS - 37)

    def test_deleting_local_state_does_not_restart_trial(self):
        self.manager.status()
        self.now[0] += 600
        self.manager.state_path.unlink()
        state = self.manager.status()
        self.assertTrue(state["valid"])
        self.assertEqual(state["remaining_seconds"], DEMO_DURATION_SECONDS - 600)

    def test_demo_expires_at_signed_date_even_if_state_is_deleted(self):
        self.manager.status()
        self.now[0] += DEMO_DURATION_SECONDS
        self.manager.state_path.unlink()
        state = self.manager.status()
        self.assertFalse(state["valid"])
        self.assertIn("expired", state["message"])

    def test_clock_rollback_is_rejected_when_state_exists(self):
        self.manager.status()
        self.now[0] += 120
        self.manager.status()
        self.now[0] -= 120
        state = self.manager.status()
        self.assertFalse(state["valid"])
        self.assertIn("backwards", state["message"])

    def test_demo_key_requires_assigned_pc_id(self):
        self.manager.machine_id = "B" * 32
        state = self.manager.status()
        self.assertFalse(state["valid"])
        self.assertIn("different PC", state["message"])

    def test_modified_demo_license_is_rejected(self):
        envelope = json.loads((self.root / "TransCore.license").read_text())
        envelope["signature"] = base64.b64encode(b"X" * 64).decode("ascii")
        (self.root / "TransCore.license").write_text(json.dumps(envelope), encoding="utf-8")
        self.assertFalse(self.manager.status()["valid"])


if __name__ == "__main__":
    unittest.main()
