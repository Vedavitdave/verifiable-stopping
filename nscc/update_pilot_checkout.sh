#!/bin/bash
# Fast-forward the NSCC pilot checkout from a Git bundle (D-91). No network, no GitHub.
#
# The checkout ~/verifiable-stopping-pilot-a was cloned from ~/ureca-pilot-a.bundle, so its
# `origin` is that file and `git pull` cannot see new GitHub commits. This script applies a new
# bundle instead, and refuses unless ALL of these hold:
#   - the checkout has no tracked changes (staged or unstaged) and no in-progress git operation;
#   - HEAD is the commit pilot-a-r1 ran at (3f0d2f74...), or the target already;
#   - the bundle verifies, its tip is exactly EXPECTED (full SHA) and HEAD is its ancestor
#     (a fast-forward; never a merge, rebase or reset);
#   - no file the update would create already exists untracked (it would be refused by git
#     anyway; checked first so nothing is half-applied);
#   - pilot-a-r1 is byte-identical to its recorded inventory before AND after the update.
# Untracked results (pilot-a-r1 and its logs) and ignored inputs are never touched.
#
#   bash update_pilot_checkout.sh <checkout> <bundle> <ref> <expected-40-hex> <inventory.sha256>
set -euo pipefail
CHECKOUT="${1:?checkout dir}"; BUNDLE="${2:?bundle file}"; REF="${3:?bundle ref, e.g. pilot-a2-launch}"
EXPECTED="${4:?expected commit (40 hex)}"; INVENTORY="${5:?pilot-a-r1 batch_inventory.sha256}"
A1_COMMIT="${A1_COMMIT:-3f0d2f74bfd38df1bb62c415b65db94b137c504b}"   # override only in tests
fail() { echo "REFUSED: $*" >&2; exit 2; }
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ ]] || fail "expected commit must be a full 40-hex SHA"
BUNDLE="$(cd "$(dirname "$BUNDLE")" && pwd)/$(basename "$BUNDLE")"
INVENTORY="$(cd "$(dirname "$INVENTORY")" && pwd)/$(basename "$INVENTORY")"
type module >/dev/null 2>&1 && module load git/2.39.2 >/dev/null 2>&1 || true
command -v git >/dev/null || fail "git not available (module load git/2.39.2)"
cd "$CHECKOUT"
[ "$(git rev-parse --show-toplevel)" = "$(pwd)" ] || fail "not the repository root"

echo "=== 1. local state ==="
GITDIR="$(git rev-parse --git-dir)"
for f in MERGE_HEAD REBASE_HEAD CHERRY_PICK_HEAD rebase-merge rebase-apply index.lock; do
  [ ! -e "$GITDIR/$f" ] || fail "git operation or lock in progress: $GITDIR/$f"
done
TRACKED="$(git status --porcelain --untracked-files=no)"
[ -z "$TRACKED" ] || { printf '%s\n' "$TRACKED" >&2; fail "tracked changes present; resolve before updating"; }
HEAD="$(git rev-parse HEAD)"; BRANCH="$(git symbolic-ref --short -q HEAD || echo DETACHED)"
echo "HEAD $HEAD on $BRANCH"
[ "$HEAD" = "$A1_COMMIT" ] || [ "$HEAD" = "$EXPECTED" ] || fail "HEAD is neither the pilot-a-r1 commit nor the target"
echo "untracked files (kept as they are): $(git status --porcelain --untracked-files=all | grep -c '^??' || true)"

echo "=== 2. pilot-a-r1 before ==="
( cd results/ace/pilot_batch_a && sha256sum -c --quiet "$INVENTORY" ) || fail "pilot-a-r1 differs from its inventory"
echo "pilot-a-r1: $(wc -l < "$INVENTORY") files match the inventory"

echo "=== 3. bundle ==="
sha256sum "$BUNDLE"
git bundle verify "$BUNDLE" || fail "bundle does not verify against this repository"
git fetch --no-tags "$BUNDLE" "refs/heads/$REF:refs/remotes/bundle/$REF"
TIP="$(git rev-parse "refs/remotes/bundle/$REF")"
[ "$TIP" = "$EXPECTED" ] || fail "bundle tip $TIP is not the expected $EXPECTED"
git merge-base --is-ancestor "$HEAD" "$TIP" || fail "not a fast-forward from $HEAD"
echo "commits to apply:"; git log --oneline "$HEAD..$TIP"

echo "=== 4. collisions with untracked files ==="
COLL=0
while IFS= read -r p; do
  if [ -e "$p" ] && ! git ls-files --error-unmatch -- "$p" >/dev/null 2>&1; then
    echo "  would overwrite untracked: $p" >&2; COLL=1
  fi
done < <(git diff --name-only --diff-filter=A "$HEAD" "$TIP")
[ "$COLL" -eq 0 ] || fail "the update would overwrite untracked files (see above)"
echo "none"

if [ "$HEAD" != "$TIP" ]; then
  echo "=== 5. fast-forward ==="
  git merge --ff-only "$TIP"
fi
[ "$(git rev-parse HEAD)" = "$EXPECTED" ] || fail "HEAD did not reach the expected commit"
[ -z "$(git status --porcelain --untracked-files=no)" ] || fail "tracked changes after the update"

echo "=== 6. pilot-a-r1 after ==="
( cd results/ace/pilot_batch_a && sha256sum -c --quiet "$INVENTORY" ) || fail "pilot-a-r1 changed during the update"
echo "pilot-a-r1 unchanged; HEAD $(git rev-parse HEAD); tracked checkout clean"
