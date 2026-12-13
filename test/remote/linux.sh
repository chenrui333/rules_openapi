#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mode=${1:?execute or cache}
state=${2:?absolute path to disposable NativeLink state}
mkdir -p "$state/cache"
boot=$(sha256sum /proc/sys/kernel/random/boot_id | cut -d' ' -f1)
if [[ $mode == execute ]]; then
  printf '%s\n' "$boot" > "$state/cache/producer"
  gh release download v1.9.5 --repo TraceMachina/nativelink \
    --pattern nativelink-1.9.5-x86_64-unknown-linux-musl.tar.gz --output "$state/cache/worker.tgz"
else
  read -r producer < "$state/cache/producer"
  if [[ ! $producer =~ ^[a-f0-9]{64}$ || $producer == "$boot" ]]; then
    echo 'Cache replay requires a separate runner' >&2
    exit 1
  fi
fi

# Verify even on replay: do not trust a restored executable.
echo "7fea1fa4748c89cf1609fa9c01a649911a9002fcba01d742c768936974826554  $state/cache/worker.tgz" | sha256sum -c -
tar -xzf "$state/cache/worker.tgz" -C "$state" nativelink
network="reapi-$$"
docker network create --internal "$network"
cleanup() {
  if [[ -n ${worker:-} ]]; then
    docker stop "$worker"
    docker logs --tail 12 "$worker"
    docker rm "$worker"
  fi
  docker network rm "$network"
}
trap cleanup EXIT
worker=$(docker run -d --network "$network" --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp \
  -v "$state:/data" -v "$PWD/test/remote/cluster.json5:/cluster.json5:ro" \
  mirror.gcr.io/library/debian@sha256:311f7a192fd9a92b165a86b32fa3aae9005b11849bfb1db2d4fd784559ee464f \
  /data/nativelink /cluster.json5)
ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$worker")
[[ -n $ip ]]
bash test/remote/check.sh "$mode" "grpc://$ip:50051"
