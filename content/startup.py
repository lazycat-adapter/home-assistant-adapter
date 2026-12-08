"""Initialize a fresh HA volume without replacing any existing configuration."""
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import socket
import tempfile

GATEWAY = "app.iamxiaoe.lzcapp.homeassistant.lzcapp"
DEFAULT = """default_config:

http:
  use_x_forwarded_for: true
  trusted_proxies:
    - !env_var LZC_HA_PROXY_V4
    - !env_var LZC_HA_PROXY_V6

frontend:
  themes: !include_dir_merge_named themes
automation: !include automations.yaml
script: !include scripts.yaml
scene: !include scenes.yaml
"""


def create_once(path, body):
    # A racing start, symlink or existing user file must win. Publish only
    # fully written files on the same filesystem, including after a retry.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8") as staged:
        staged.write(body)
        staged.flush()
        os.fsync(staged.fileno())
        try:
            os.link(staged.name, path)
        except FileExistsError:
            pass


def prepare(root):
    config = root / "configuration.yaml"
    if config.is_file():
        return
    if config.is_symlink() or (root / ".storage").exists() or any(root.glob("home-assistant_v2.db*")):
        raise RuntimeError("Existing instance has no readable configuration.yaml; restore it from backup")
    for name, body in (("automations.yaml", "[]\n"), ("scripts.yaml", "{}\n"), ("scenes.yaml", "[]\n")):
        create_once(root / name, body)
    (root / "themes").mkdir(exist_ok=True)
    create_once(config, DEFAULT)


def gateway_environment():
    addresses = {family: address[0] for family, _, _, _, address in
                 socket.getaddrinfo(GATEWAY, None, type=socket.SOCK_STREAM)}
    return {"LZC_HA_PROXY_V4": addresses.get(socket.AF_INET, "127.0.0.1"),
            "LZC_HA_PROXY_V6": addresses.get(socket.AF_INET6, "::1")}


def _write_private_atomic(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as staged:
        staged_path = Path(staged.name)
        try:
            staged.write(body)
            staged.flush()
            os.fsync(staged.fileno())
            os.chmod(staged_path, 0o600)
        except Exception:
            staged_path.unlink(missing_ok=True)
            raise
    os.replace(staged_path, path)


def _gateway_cidrs(env):
    cidrs = []
    for key in ("LZC_HA_PROXY_V4", "LZC_HA_PROXY_V6"):
        value = env.get(key)
        if value:
            cidr = str(ipaddress.ip_network(value, strict=False))
            if cidr not in cidrs:
                cidrs.append(cidr)
    return cidrs


def _merge_trusted_proxies(existing, previous_managed, current_cidrs):
    previous_set = set(previous_managed)
    merged = [item for item in (existing or []) if item not in previous_set]
    for cidr in current_cidrs:
        if cidr not in merged:
            merged.append(cidr)
    return merged


def _build_default_http_store(current_cidrs):
    return {
        "version": 3,
        "minor_version": 1,
        "key": "http",
        "data": {
            "stable": {
                "server_port": 8123,
                "use_x_forwarded_for": True,
                "trusted_proxies": list(current_cidrs),
                "cors_allowed_origins": ["https://cast.home-assistant.io"],
                "login_attempts_threshold": -1,
                "ip_ban_enabled": True,
                "ssl_profile": "intermediate_v6",
                "use_x_frame_options": True,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "error": None,
                "error_message": None,
            },
            "pending": None,
            "yaml_migration_done": True,
        },
    }


def sync_http_storage(root, env):
    """Keep HA 2026.11+ .storage/http synced with the current LazyCat gateway IPs."""
    storage_dir = root / ".storage"
    http_path = storage_dir / "http"
    marker_path = storage_dir / ".lzc_trusted_proxies"
    current_cidrs = _gateway_cidrs(env)
    if not current_cidrs:
        return

    previous_managed = []
    if marker_path.is_file():
        try:
            loaded = json.loads(marker_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                previous_managed = [item for item in loaded if isinstance(item, str)]
        except (OSError, ValueError):
            previous_managed = []

    if not http_path.exists():
        _write_private_atomic(http_path, json.dumps(_build_default_http_store(current_cidrs), indent=2) + "\n")
        _write_private_atomic(marker_path, json.dumps(current_cidrs) + "\n")
        return

    try:
        payload = json.loads(http_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        return

    data = payload["data"]
    changed = False
    for slot_name in ("stable", "pending"):
        slot = data.get(slot_name)
        if not isinstance(slot, dict):
            continue
        if slot_name == "pending" and slot.get("error") == "not_promoted":
            data["pending"] = None
            changed = True
            continue
        if slot.get("use_x_forwarded_for") is not True:
            slot["use_x_forwarded_for"] = True
            changed = True
        updated_proxies = _merge_trusted_proxies(slot.get("trusted_proxies"), previous_managed, current_cidrs)
        if slot.get("trusted_proxies") != updated_proxies:
            slot["trusted_proxies"] = updated_proxies
            changed = True

    if changed:
        _write_private_atomic(http_path, json.dumps(payload, indent=2) + "\n")
    if previous_managed != current_cidrs or not marker_path.is_file():
        _write_private_atomic(marker_path, json.dumps(current_cidrs) + "\n")


def main(root=None):
    if root is None:
        root = Path("/config")
    prepare(root)
    config_text = (root / "configuration.yaml").read_text(encoding="utf-8")
    marker_exists = (root / ".storage" / ".lzc_trusted_proxies").is_file()
    if "LZC_HA_PROXY_" in config_text or marker_exists:
        env = gateway_environment()
        os.environ.update(env)
        sync_http_storage(root, env)


if __name__ == "__main__":
    main()
    os.execl("/init", "/init")
