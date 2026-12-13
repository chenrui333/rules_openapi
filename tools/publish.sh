#!/usr/bin/env bash
# Called only by the protected release job after validation and attestation.
set -euo pipefail
[[ $GITHUB_ACTIONS == true && $GITHUB_REPOSITORY == chenrui333/rules_openapi && $GITHUB_REF == refs/heads/master ]]
[[ $VERSION =~ ^[0-9]+\.[0-9]+\.[0-9]+$ && $(git rev-parse HEAD) == "$GITHUB_SHA" ]]
tag="v$VERSION"
archive="rules_openapi-$VERSION.tar.gz"
notes="$RUNNER_TEMP/notes.md"
awk -v heading="## $VERSION" '/^## / {active = ($0 == heading); next} active' CHANGELOG.md > "$notes"
grep -q '[^[:space:]]' "$notes" || { echo "Missing CHANGELOG.md section for $tag" >&2; exit 1; }

# A previous attempt may have uploaded only part of the release. Never adopt
# another commit's draft, repoint a tag or replace an asset.
releases=$(gh api --paginate "repos/$GITHUB_REPOSITORY/releases" | jq -sc --arg tag "$tag" '
  [ .[][] | select(.tag_name == $tag) ] | if length > 1 then error("ambiguous release") else .[0] end')
existing=$(git ls-remote --tags origin "refs/tags/$tag")
if [[ $releases == null ]]; then
  [[ -z $existing ]] || { echo "Refusing to reuse existing tag $tag" >&2; exit 1; }
  [[ $(gh api "repos/$GITHUB_REPOSITORY/branches/master" --jq .commit.sha) == "$GITHUB_SHA" ]]
  gh release create "$tag" --draft --target "$GITHUB_SHA" --title "$tag" --notes-file "$notes"
elif jq -e '.draft' <<< "$releases" >/dev/null; then
  jq -e --arg sha "$GITHUB_SHA" '.target_commitish == $sha and .prerelease == false' <<< "$releases"
  [[ -z $existing ]]
else
  jq -e '.immutable == true and .prerelease == false' <<< "$releases"
  [[ $(gh api "repos/$GITHUB_REPOSITORY/commits/refs/tags/$tag" --jq .sha) == "$GITHUB_SHA" ]]
fi

assets=$(gh release view "$tag" --json assets)
if ! jq -e 'all(.assets[]; (.state | ascii_downcase) == "uploaded")' <<< "$assets" >/dev/null; then
  echo "Incomplete asset on $tag: inspect the draft and remove only a failed starter upload before retrying." >&2
  exit 1
fi
for file in "$archive" "$archive.sha256"; do
  present=$(jq --arg name "$file" 'any(.assets[]; .name == $name)' <<< "$assets")
  if [[ $present == false ]]; then
    [[ $releases == null ]] || jq -e '.draft' <<< "$releases"
    gh release upload "$tag" "dist/$file"
  fi
done
verified=$(mktemp -d)
trap 'rm -rf "$verified"' EXIT
gh release download "$tag" --dir "$verified" -p "$archive" -p "$archive.sha256"
cmp "dist/$archive" "$verified/$archive"
cmp "dist/$archive.sha256" "$verified/$archive.sha256"
if [[ $releases == null ]] || jq -e '.draft' <<< "$releases" >/dev/null; then
  existing=$(git ls-remote --tags origin "refs/tags/$tag")
  [[ -z $existing ]]
  gh release view "$tag" --json targetCommitish,isDraft,isPrerelease,assets,body |
    jq -e --arg sha "$GITHUB_SHA" --arg name "$archive" --rawfile notes "$notes" '
      .isDraft and (.isPrerelease == false) and .targetCommitish == $sha and
      (.assets | map(.name) | sort) == [$name, ($name + ".sha256")] and
      (.body | gsub("\\r\\n"; "\n") | sub("\\s+$"; "")) == ($notes | sub("\\s+$"; ""))'
  gh release edit "$tag" --draft=false
fi
gh release verify "$tag"
[[ $(gh api "repos/$GITHUB_REPOSITORY/commits/refs/tags/$tag" --jq .sha) == "$GITHUB_SHA" ]]
gh api "repos/$GITHUB_REPOSITORY/releases/tags/$tag" | jq -e '.immutable == true'
gh release verify-asset "$tag" "dist/$archive"
gh release verify-asset "$tag" "dist/$archive.sha256"
