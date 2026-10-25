#!/bin/bash
# Create a separate, pinned collection checkout; never write to the source checkout.
set -euo pipefail
SOURCE="${1:?source checkout}"; DEST="${2:?new destination}"; BUNDLE="${3:?Git bundle}"
REF="${4:?bundle branch}"; EXPECTED="${5:?expected full SHA}"; BASE="${6:?base full SHA}"
fail() { echo "REFUSED: $*" >&2; exit 2; }
export GIT_OPTIONAL_LOCKS=0
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ && "$BASE" =~ ^[0-9a-f]{40}$ ]] || fail "full commit SHAs required"
[ ! -e "$DEST" ] || fail "destination already exists: $DEST"
[ -f "$BUNDLE" ] || fail "bundle not found"
[ "$(git -C "$SOURCE" rev-parse HEAD)" = "$BASE" ] || fail "source checkout is not at the pinned base"
[ -z "$(git -C "$SOURCE" status --porcelain --untracked-files=no)" ] || fail "source tracked files changed"
TIP="$(git -C "$SOURCE" bundle list-heads "$BUNDLE" "refs/heads/$REF" | awk '{print $1}')"
[ "$TIP" = "$EXPECTED" ] || fail "bundle tip does not match expected commit"
git -C "$SOURCE" bundle verify "$BUNDLE" || fail "bundle does not verify"
# The new checkout gets independent objects, and no ignored or untracked source files.
git clone --no-hardlinks --no-checkout "$SOURCE" "$DEST"
# A clone inherits the source branch name, including collection-run.
# Pin a detached HEAD instead of trying to create a possibly inherited branch.
git -C "$DEST" checkout --detach "$BASE"
git -C "$DEST" fetch --no-tags "$BUNDLE" "refs/heads/$REF:refs/remotes/bundle/$REF"
[ "$(git -C "$DEST" rev-parse "refs/remotes/bundle/$REF")" = "$EXPECTED" ] || fail "fetched tip changed"
git -C "$DEST" merge --ff-only "$EXPECTED"
[ "$(git -C "$DEST" rev-parse HEAD)" = "$EXPECTED" ] || fail "destination did not reach expected commit"
[ -z "$(git -C "$DEST" status --porcelain --untracked-files=no)" ] || fail "destination is not clean"
echo "Prepared $DEST at $EXPECTED; source checkout unchanged."
