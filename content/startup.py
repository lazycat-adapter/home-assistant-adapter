"""Initialize a fresh HA volume without replacing any existing configuration."""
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


if __name__ == "__main__":
    root = Path("/config")
    prepare(root)
    if "LZC_HA_PROXY_" in (root / "configuration.yaml").read_text(encoding="utf-8"):
        os.environ.update(gateway_environment())
    os.execl("/init", "/init")
