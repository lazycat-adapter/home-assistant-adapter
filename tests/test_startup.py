import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("startup", Path(__file__).resolve().parents[1] / "content/startup.py")
startup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(startup)


class StartupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_owner_config_is_untouched_even_without_http(self):
        config = self.root / "configuration.yaml"
        config.write_text("!include owner-settings.yaml\n")
        (self.root / "automations.yaml").write_text("custom")
        startup.prepare(self.root)
        self.assertEqual(config.read_bytes(), b"!include owner-settings.yaml\n")
        self.assertEqual((self.root / "automations.yaml").read_text(), "custom")

    def test_fresh_install_only_creates_configuration_files(self):
        startup.prepare(self.root)
        self.assertIn("LZC_HA_PROXY_V4", (self.root / "configuration.yaml").read_text())
        self.assertFalse((self.root / ".storage").exists())
        self.assertFalse(list(self.root.glob("*.db*")))
        (self.root / "scripts.yaml").write_text("user-script")
        startup.prepare(self.root)
        self.assertEqual((self.root / "scripts.yaml").read_text(), "user-script")

    def test_missing_config_in_used_volume_requires_recovery(self):
        (self.root / ".storage").mkdir()
        with self.assertRaises(RuntimeError):
            startup.prepare(self.root)
        self.assertFalse((self.root / "configuration.yaml").exists())

    def test_existing_include_files_survive_fresh_initialization(self):
        (self.root / "automations.yaml").write_text("existing rule")
        startup.prepare(self.root)
        self.assertEqual((self.root / "automations.yaml").read_text(), "existing rule")

    def test_missing_configuration_with_only_recorder_left_is_preserved(self):
        (self.root / "home-assistant_v2.db").write_bytes(b"db-fixture")
        with self.assertRaises(RuntimeError):
            startup.prepare(self.root)
        self.assertEqual((self.root / "home-assistant_v2.db").read_bytes(), b"db-fixture")
