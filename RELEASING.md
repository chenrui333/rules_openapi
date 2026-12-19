# Releasing rules_openapi

Use the [Release workflow](.github/workflows/release.yml) on `master`. Pushes and PRs can only test packaging. A live operation requires a manual dispatch with the confirmation shown below. No extra reviewer, protected environment or settings token is required by this repository. Existing GitHub and upstream BCR policies still apply.

## GitHub release

1. Prepare a reviewed `## X.Y.Z` section in `CHANGELOG.md`. Check that no conflicting tag, release or registry entry exists. Require green Main CI on the commit to publish. Run the [maintenance checks](test/benchmark/BASELINE.md) before a release.
2. Set `V=0.1.0` (substitute the approved version). On the committed checkout, run `python3 tools/release.py "$V"` or dispatch `gh workflow run release.yml --ref master -f operation=dry-run -f version="$V"`. This stamps the module and its test dependency, packages twice and tests a standalone consumer through a disposable registry.
3. Dispatch `gh workflow run release.yml --ref master -f operation=release -f version="$V" -f confirm="release v$V"`. The job uses GitHub's workflow token to attest the tested archive and publish a matching draft. Only the release job has write permissions. Immutable releases are optional.
4. Download both assets into a fresh directory. Verify the SHA-256, compare against a build of the tagged commit and check provenance with `gh attestation verify "rules_openapi-$V.tar.gz" --repo chenrui333/rules_openapi --source-digest "$(git rev-parse "v$V^{commit}")"`. For immutable releases also use `gh release verify-asset "v$V" "rules_openapi-$V.tar.gz"`. From the tagged checkout, run `python3 tools/release.py "$V" --verify-archive /absolute/path/to/rules_openapi-$V.tar.gz`. Keep the `.sha256` file next to the archive.

## Bazel Central Registry

- Check [BCR policy](https://github.com/bazelbuild/bazel-central-registry/blob/main/docs/bcr-policies.md). Disclose that the unrelated [tomato-bazel registry](https://github.com/tomato-bazel/bazel-registry/blob/main/modules/rules_openapi/metadata.json) uses the same name. Do not mix these registries: the same name and version can refer to different code.
- With a configured cross-repository `publish_token`, dispatch `gh workflow run release.yml --ref master -f operation=submit-bcr -f version="$V" -f confirm="submit-bcr v$V"`. This resolves the tag to a commit, uses its templates and tests the published bytes, even when `master` has advanced. The pinned `bazel-contrib/publish-to-bcr` action generates the entry. The push must create a new fork branch; retries cannot overwrite review changes.
- **Without a bot credential**, use authenticated `gh`. Clone the current upstream registry, create a branch from `main`, and use the same [Publish to BCR CLI](https://github.com/bazel-contrib/publish-to-bcr) revision and checksum pinned in `tools/release.py`. Run `node /path/to/publish.mjs create-entry --github-repository=chenrui333/rules_openapi --local-artifact-path=/path/to/verified-assets --local-registry=/path/to/bazel-central-registry --templates-dir=/path/to/tagged-checkout/.bcr --module-version="$V" --tag="v$V"`. Confirm `source.json` points to the public release URL, not a local file. Commit only `modules/rules_openapi`, run the validator below, push a new branch to your fork and open a PR against `bazelbuild/bazel-central-registry:main` with `gh pr create`.
- Run `bazel run //tools:bcr_validation -- --check=rules_openapi@"$V"` in the registry checkout. Resolve failures. Exit 42 means BCR maintainer review is required, not acceptance. Mark the PR ready and ask `@bazelbuild/bcr-maintainers` to unblock new-module CI when needed. Follow the [upstream checklist](https://github.com/bazelbuild/bazel-central-registry/blob/main/docs/README.md); do not skip checks.
- After acceptance, verify the [public installation](README.md#getting-started) on each supported Bazel version. Copy `BUILD.bazel` and `widget.yaml` from the downloaded archive's `.bcr/test/` into a fresh directory. Add only `bazel_dep(name = "rules_openapi", version = "X.Y.Z")` to `MODULE.bazel`, substituting the released version. Use a fresh cache for each version, with no overrides, mirrors or extra registries:

```bash
set -eo pipefail
work=$(mktemp -d)
bazel --batch --ignore_all_rc_files --output_user_root="$work/output" build \
  --repository_cache="$work/downloads" --lockfile_mode=off \
  --java_runtime_version=remotejdk_21 --tool_java_runtime_version=remotejdk_21 //:client
unzip -p bazel-bin/client_codegen.srcjar src/main/java/registry/model/Widget.java |
  grep -F 'String getSerial()'
```

## Recovery

- **Partial draft:** rerun the original workflow at the original SHA. Only missing assets are uploaded. Inspect a failed `starter` upload and remove only the incomplete draft asset before retrying. Stop on mismatched bytes, notes, source commit or an orphaned tag. Never move a published tag or replace an asset.
- **Already published:** verify the original assets and run only the BCR step. Resume an existing fork branch and PR instead of force-pushing. If push succeeded but PR creation failed, open the PR from that branch. Correct packaging mistakes in a new release.
- **Bad accepted version:** BCR is add-only. Publish a replacement and propose a metadata-only PR adding the affected version and reason to `yanked_versions`. Never delete or rewrite accepted entries. For a deprecated latest version include `deprecated` as required by [BCR yanking policy](https://github.com/bazelbuild/bazel-central-registry/blob/main/docs/README.md#yank-a-module-version).
