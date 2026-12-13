#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

bazel build --output_groups=sources //test/languages:{go,python,typescript-fetch}
out=bazel-bin/test/languages
cp "$out/go/"{model_widget,utils}.go test/languages/widget_test.go "$tmp/"
(
  cd "$tmp"
  GOPROXY=off GOTOOLCHAIN=local go test model_widget.go utils.go widget_test.go
)

# Compile the entire package without installing the generated client's dependencies.
python3 -X pycache_prefix="$tmp/pycache" -m compileall -q "$out/python/openapi_client"
grep -Fx '    serial: StrictStr' "$out/python/openapi_client/models/widget.py"
grep -Fx '    note: Optional[StrictStr] = None' "$out/python/openapi_client/models/widget.py"

cp test/languages/{package.json,package-lock.json,consume.ts} "$tmp/"
ln -s "$PWD/$out/typescript-fetch/models" "$tmp/models"
npm ci --prefix "$tmp" --ignore-scripts --no-audit --no-fund --prefer-offline
"$tmp/node_modules/.bin/tsc" --strict --noEmit "$tmp/consume.ts"
