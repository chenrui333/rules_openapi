#!/usr/bin/env bash
# Run in a new consumer workspace on each client. Never accept a local result.
set -euo pipefail
cd "$(dirname "$0")/../.."
repo=$PWD
mode=${1:?execute or cache}
endpoint=${2:?private grpc endpoint}
case "$mode" in
  execute) flags=(--remote_executor="$endpoint" --spawn_strategy=remote --noremote_accept_cached) ;;
  cache) flags=(--remote_executor= --experimental_remote_require_cached --noremote_upload_local_results) ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
trap 'find "$work" -type d -exec chmod u+w {} +; rm -rf "$work"' EXIT
cp -R test/consumer "$work/client"
cp test/petstore.yaml .bazelversion "$work/client/"
cd "$work/client"
mv BUILD.bazel.in BUILD.bazel
# No Windows target runtime should be required to run a Linux/macOS tool.
echo 'bazel_dep(name = "platforms", version = "1.0.0")' >> MODULE.bazel
echo 'platform(name = "cross", constraint_values = ["@platforms//os:windows", "@platforms//cpu:x86_64"])' >> BUILD.bazel
bazel --batch --output_base="$work/output" build \
  --override_module="rules_openapi=$repo" --platforms=//:cross \
  --tool_java_runtime_version=remotejdk_17 --java_runtime_version=local_jdk \
  --remote_default_exec_properties=cpu_count=1 --remote_cache="$endpoint" \
  --noremote_local_fallback --disk_cache= --remote_download_outputs=all \
  --execution_log_json_file=spawns.json "${flags[@]}" //:client
jq -es --arg mode "$mode" '
  map(select(.mnemonic | startswith("OpenApi"))) as $actions |
  ($actions | map(.mnemonic) | sort) == ["OpenApiArchive", "OpenApiCompileArchive", "OpenApiGenerate"] and
  all($actions[]; if $mode == "execute" then .runner == "remote" and (.cacheHit | not)
                  else .cacheHit and (.runner | startswith("remote")) end)
' spawns.json
jq -r '[.mnemonic,.runner,.digest.hash,.commandArgs[0]] | @tsv' spawns.json
for model in Widget Owner; do
  path="src/main/java/demo/model/$model.java"
  unzip -p bazel-bin/client_codegen.srcjar "$path" > "$model.java"
  cmp "$model.java" "bazel-bin/client/$path"
done
javac -d . Main.java Widget.java Owner.java
test "$(java Main)" = "safe \$HOME value:123:42"
shasum -a 256 bazel-bin/client_codegen.srcjar
