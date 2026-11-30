#!/usr/bin/env bash
# Build-time acceptance for the exact upstream digest chosen by lazycat-action.
# Use a disposable Docker volume; never mount an operator's real /config.
set -euo pipefail
cd "$(dirname "$0")/.."
image=$(sed -n 's/^    # upstream: \(ghcr\.io\/home-assistant\/home-assistant:[^ ]*\) *$/\1/p' lzc-manifest.yml)
[[ "$image" =~ @sha256:[0-9a-f]{64}$ ]]
auth_dir=$(mktemp -d)
volume=$(docker volume create)
container=""
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null || true; fi
  docker volume rm "$volume" >/dev/null || true
  rmdir "$auth_dir"
}
trap cleanup EXIT
docker --config "$auth_dir" pull --platform linux/amd64 "$image"
mounts=(-v "$volume:/config" -v "$PWD/content:/adapter:ro")
docker run --rm --platform linux/amd64 "${mounts[@]}" --entrypoint /bin/sh "$image" -ec '
  printf "default_config:\\n" > /config/owner.yaml
  printf "!include owner.yaml\\n" > /config/configuration.yaml
  cp /config/configuration.yaml /config/expected.yaml
'
container=$(docker run -d --platform linux/amd64 "${mounts[@]}" --entrypoint python3 "$image" /adapter/startup.py)
check() {
  for ((i=0; i<100; i++)); do
    if docker exec "$container" python3 -c 'from urllib.request import urlopen; assert urlopen("http://localhost:8123/api/onboarding",timeout=5).status==200' >/dev/null 2>&1; then
      docker exec "$container" cmp /config/configuration.yaml /config/expected.yaml
      return
    fi
    sleep 2
  done
  docker logs --tail 40 "$container" >&2
  return 1
}
check
docker restart "$container" >/dev/null
check
