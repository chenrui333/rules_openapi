#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 test/archive_test.py
bazel build //test/...
for jar in bazel-bin/test/*_java*_codegen.srcjar; do
    unzip -p "$jar" '*/Pet.java' | grep 'class Pet' > /dev/null
done
if bazel build //test:swagger_rc > "$tmp/unsupported" 2>&1; then
    echo "Unexpected Go support in Swagger 3.0.0-rc1" >&2
    exit 1
fi
grep -F "Can't load config class with name go" "$tmp/unsupported" || { cat "$tmp/unsupported"; exit 1; }
shasum -a 256 bazel-bin/test/*.srcjar > "$tmp/archives"
bazel clean
bazel build --disk_cache= --noremote_accept_cached //test/...
shasum -a 256 -c "$tmp/archives"
python3 test/consumer_test.py
