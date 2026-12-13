#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --python-runtime ) ]]; then
  echo "Usage: $0 [--python-runtime]" >&2
  exit 2
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

bazel build --output_groups=sources //test/languages:{go,python,typescript-fetch}
out=bazel-bin/test/languages
cp "$out/go/"{model_widget,utils}.go test/languages/widget_test.go "$tmp/"
(
  cd "$tmp"
  GOPROXY=off GOTOOLCHAIN=local go test model_widget.go utils.go widget_test.go
)

# Keep the dependency-free checks available on all platforms.
python3 -X pycache_prefix="$tmp/pycache" -m compileall -q "$out/python/openapi_client"
grep -Fx '    serial: StrictStr' "$out/python/openapi_client/models/widget.py"
grep -Fx '    note: Optional[StrictStr] = None' "$out/python/openapi_client/models/widget.py"
if [[ $# -eq 1 ]]; then
  python3 -m venv "$tmp/venv"
  "$tmp/venv/bin/python" -m pip install --require-hashes --only-binary=:all: \
    -r test/languages/requirements.txt
  PYTHONPATH="$PWD/$out/python" "$tmp/venv/bin/python" -B test/languages/consume.py
fi

cp test/languages/{package.json,package-lock.json,consume.ts} "$tmp/"
ln -s "$PWD/$out/typescript-fetch" "$tmp/client"
npm ci --prefix "$tmp" --ignore-scripts --no-audit --no-fund --prefer-offline
"$tmp/node_modules/.bin/tsc" --strict --target ES2020 --module commonjs --outDir "$tmp/js" "$tmp/consume.ts"
node "$tmp/js/consume.js"
