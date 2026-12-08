import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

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

    def test_fresh_main_seeds_http_storage_with_gateway_proxies(self):
        env = {"LZC_HA_PROXY_V4": "172.28.6.194", "LZC_HA_PROXY_V6": "fd03:1136:3800::6c2"}
        with mock.patch.object(startup, "gateway_environment", return_value=env):
            startup.main(self.root)
        stored = json.loads((self.root / ".storage" / "http").read_text())
        self.assertTrue(stored["data"]["yaml_migration_done"])
        self.assertIsNone(stored["data"]["pending"])
        self.assertTrue(stored["data"]["stable"]["use_x_forwarded_for"])
        self.assertEqual(
            stored["data"]["stable"]["trusted_proxies"],
            ["172.28.6.194/32", "fd03:1136:3800::6c2/128"],
        )

    def test_sync_http_storage_recovers_not_promoted_and_rotates_gateway_ips(self):
        (self.root / ".storage").mkdir()
        http_path = self.root / ".storage" / "http"
        http_path.write_text(json.dumps({
            "version": 3,
            "minor_version": 1,
            "key": "http",
            "data": {
                "stable": {"server_port": 8123, "ip_ban_enabled": True},
                "pending": {
                    "server_port": 8123,
                    "use_x_forwarded_for": True,
                    "trusted_proxies": ["172.28.6.194/32", "fd03:1136:3800::6c2/128"],
                    "error": "not_promoted",
                },
                "yaml_migration_done": True,
            },
        }))
        startup.sync_http_storage(self.root, {"LZC_HA_PROXY_V4": "172.28.6.194", "LZC_HA_PROXY_V6": "fd03:1136:3800::6c2"})
        stored = json.loads(http_path.read_text())
        self.assertIsNone(stored["data"]["pending"])
        self.assertTrue(stored["data"]["stable"]["use_x_forwarded_for"])
        self.assertEqual(
            stored["data"]["stable"]["trusted_proxies"],
            ["172.28.6.194/32", "fd03:1136:3800::6c2/128"],
        )

        # User adds a custom proxy, then container restarts with a new gateway IP and no YAML http block.
        stored["data"]["stable"]["trusted_proxies"].insert(0, "192.168.1.0/24")
        http_path.write_text(json.dumps(stored))
        (self.root / "configuration.yaml").write_text("default_config:\n")
        with mock.patch.object(startup, "gateway_environment", return_value={"LZC_HA_PROXY_V4": "172.28.3.194", "LZC_HA_PROXY_V6": "fd03:1136:3800::3c2"}):
            startup.main(self.root)
        rotated = json.loads(http_path.read_text())
        self.assertEqual(
            rotated["data"]["stable"]["trusted_proxies"],
            ["192.168.1.0/24", "172.28.3.194/32", "fd03:1136:3800::3c2/128"],
        )

    def test_custom_owner_config_never_creates_or_touches_http_storage(self):
        (self.root / "configuration.yaml").write_text("!include owner-settings.yaml\n")
        with mock.patch.object(startup, "gateway_environment", side_effect=AssertionError("must not resolve")):
            startup.main(self.root)
        self.assertFalse((self.root / ".storage").exists())
