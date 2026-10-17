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
#
# D-98: the repository-root check compares physical paths (`pwd -P`), so a checkout reached
# through a symlink (macOS /var -> /private/var) is accepted; subdirectories are still refused.
#
# D-96 additions (defaults keep the D-91 behaviour exactly):
#   FROM_COMMITS="<40-hex> ..."   the HEADs the checkout may be updated FROM (default: the
#                                  pilot-a-r1 commit). For collection_b1: the pilot-a2-launch commit.
#   EXTRA_INVENTORIES="<inventory>=<results root> ..."   further batches that must stay
#                                  byte-identical before and after (e.g. pilot-a2-r1, whose
#                                  inventory paths are relative to results/ace/pilot_batch_a2).
set -euo pipefail
CHECKOUT="${1:?checkout dir}"; BUNDLE="${2:?bundle file}"; REF="${3:?bundle ref, e.g. pilot-a2-launch}"
EXPECTED="${4:?expected commit (40 hex)}"; INVENTORY="${5:?pilot-a-r1 batch_inventory.sha256}"
A1_COMMIT="${A1_COMMIT:-3f0d2f74bfd38df1bb62c415b65db94b137c504b}"   # override only in tests
FROM_COMMITS="${FROM_COMMITS:-$A1_COMMIT}"
EXTRA_INVENTORIES="${EXTRA_INVENTORIES:-}"
fail() { echo "REFUSED: $*" >&2; exit 2; }
[[ "$EXPECTED" =~ ^[0-9a-f]{40}$ ]] || fail "expected commit must be a full 40-hex SHA"
for c in $FROM_COMMITS; do [[ "$c" =~ ^[0-9a-f]{40}$ ]] || fail "FROM_COMMITS entries must be full 40-hex SHAs"; done
INV_LIST=()                                   # "<absolute inventory>=<results root relative to checkout>"
for e in $EXTRA_INVENTORIES; do
  inv="${e%%=*}"; root="${e#*=}"
  [ -f "$inv" ] && [ -n "$root" ] && [ "$root" != "$e" ] || fail "bad EXTRA_INVENTORIES entry: $e"
  INV_LIST+=("$(cd "$(dirname "$inv")" && pwd)/$(basename "$inv")=$root")
done
BUNDLE="$(cd "$(dirname "$BUNDLE")" && pwd)/$(basename "$BUNDLE")"
INVENTORY="$(cd "$(dirname "$INVENTORY")" && pwd)/$(basename "$INVENTORY")"
type module >/dev/null 2>&1 && module load git/2.39.2 >/dev/null 2>&1 || true
command -v git >/dev/null || fail "git not available (module load git/2.39.2)"
cd "$CHECKOUT" || fail "cannot enter $CHECKOUT"
# Repository-root guard (D-98). `git rev-parse --show-toplevel` prints the PHYSICAL path
# (symlinks resolved), while bash's `pwd` prints the LOGICAL path it was reached by; on macOS
# /var -> /private/var made the two differ for a checkout reached as /var/..., and the guard
# refused a genuine root. Both sides are now compared physically (`pwd -P`). The guard is not
# weakened: a subdirectory, a symlink to a subdirectory, or a directory outside any repository
# is still refused.
TOPLEVEL="$(git rev-parse --show-toplevel 2>/dev/null)" || fail "not inside a git repository: $CHECKOUT"
[ -n "$TOPLEVEL" ] || fail "not inside a git work tree: $CHECKOUT"
TOPLEVEL_P="$(cd "$TOPLEVEL" && pwd -P)" || fail "cannot resolve the repository top level $TOPLEVEL"
HERE_P="$(pwd -P)"
[ "$TOPLEVEL_P" = "$HERE_P" ] || fail "not the repository root (top level $TOPLEVEL_P, given $HERE_P)"

echo "=== 1. local state ==="
GITDIR="$(git rev-parse --git-dir)"
for f in MERGE_HEAD REBASE_HEAD CHERRY_PICK_HEAD rebase-merge rebase-apply index.lock; do
  [ ! -e "$GITDIR/$f" ] || fail "git operation or lock in progress: $GITDIR/$f"
done
TRACKED="$(git status --porcelain --untracked-files=no)"
[ -z "$TRACKED" ] || { printf '%s\n' "$TRACKED" >&2; fail "tracked changes present; resolve before updating"; }
HEAD="$(git rev-parse HEAD)"; BRANCH="$(git symbolic-ref --short -q HEAD || echo DETACHED)"
echo "HEAD $HEAD on $BRANCH"
FROM_OK=0
for c in $FROM_COMMITS "$EXPECTED"; do [ "$HEAD" = "$c" ] && FROM_OK=1; done
[ "$FROM_OK" -eq 1 ] || fail "HEAD is neither an allowed starting commit ($FROM_COMMITS) nor the target"
echo "untracked files (kept as they are): $(git status --porcelain --untracked-files=all | grep -c '^??' || true)"

echo "=== 2. pilot-a-r1 before ==="
( cd results/ace/pilot_batch_a && sha256sum -c --quiet "$INVENTORY" ) || fail "pilot-a-r1 differs from its inventory"
echo "pilot-a-r1: $(wc -l < "$INVENTORY") files match the inventory"
for e in "${INV_LIST[@]+"${INV_LIST[@]}"}"; do
  ( cd "${e#*=}" && sha256sum -c --quiet "${e%%=*}" ) || fail "${e#*=} differs from its inventory ${e%%=*}"
  echo "${e#*=}: $(wc -l < "${e%%=*}") files match the inventory"
done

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
for e in "${INV_LIST[@]+"${INV_LIST[@]}"}"; do
  ( cd "${e#*=}" && sha256sum -c --quiet "${e%%=*}" ) || fail "${e#*=} changed during the update"
done
echo "pilot-a-r1 unchanged; HEAD $(git rev-parse HEAD); tracked checkout clean"
