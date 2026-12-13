#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
# Tree artifacts contain read-only directories. Never follow workspace symlinks.
trap 'find "$tmp" -type d -exec chmod u+w {} +; rm -rf "$tmp"' EXIT
ln -s "$PWD" "$tmp/rules_openapi"
mkdir "$tmp/client"
cp test/petstore.yaml "$tmp/client/"
cd "$tmp/client"
cat > WORKSPACE <<'EOF'
workspace(name = "legacy")
local_repository(name = "io_bazel_rules_openapi", path = "../rules_openapi")
load("@io_bazel_rules_openapi//openapi:extensions.bzl", "cli_repository")
cli_repository(
    name = "io_bazel_rules_openapi_cli",
    provider = "swagger",
    version = "2.4.16",
    sha256 = "154b5a37254a3021a8cb669a1c57af78b45bb97e89e0425e3f055b1c79f74a93",
)
EOF
cat > BUILD <<'EOF'
load("@io_bazel_rules_openapi//openapi:openapi.bzl", "openapi_gen")
openapi_gen(name = "client", language = "java", spec = "petstore.yaml")
EOF
bazel --batch --output_base="$tmp/out" build --noenable_bzlmod //:client
unzip -p bazel-bin/client_codegen.srcjar '*/Pet.java' | grep -F 'class Pet' > /dev/null
