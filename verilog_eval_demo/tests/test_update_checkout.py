"""nscc/update_pilot_checkout.sh on scripted repositories (D-96; D-98 root-guard regression).
Needs git and bash; no network."""
import hashlib
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "nscc" / "update_pilot_checkout.sh"
HAVE = all(shutil.which(t) for t in ("git", "bash", "sha256sum"))


def sh(cwd, *a, check=True, env=None):
    r = subprocess.run(list(a), cwd=cwd, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        raise AssertionError(f"{a} failed: {r.stdout}{r.stderr}")
    return r


def git(cwd, *a, **kw):
    e = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
             GIT_COMMITTER_EMAIL="t@t")
    return sh(cwd, "git", *a, env=e, **kw)


def inventory(root: pathlib.Path, dirs, out: pathlib.Path):
    lines = []
    for d in dirs:
        for p in sorted((root / d).rglob("*")):
            if p.is_file():
                lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}")
    out.write_text("\n".join(lines) + "\n")


@unittest.skipUnless(HAVE, "git/bash/sha256sum not available")
class UpdateCheckoutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        dev = self.tmp / "dev"
        dev.mkdir()
        git(dev, "init", "-q", "-b", "main")
        (dev / "code.py").write_text("v0\n")
        git(dev, "add", "code.py"); git(dev, "commit", "-qm", "a1")
        self.a1 = git(dev, "rev-parse", "HEAD").stdout.strip()
        (dev / "code.py").write_text("v1\n")
        git(dev, "commit", "-qam", "c1")
        self.c1 = git(dev, "rev-parse", "HEAD").stdout.strip()
        git(dev, "branch", "launch1")
        # main gets an evidence commit that NSCC already holds untracked (like C2)
        ev = dev / "results/ace/pilot_batch_a/r1"
        ev.mkdir(parents=True)
        (ev / "traj.jsonl").write_text("a1 run\n")
        git(dev, "add", "results"); git(dev, "commit", "-qm", "c2 evidence")
        # the new code commit, on main (C3) and cherry-picked onto launch1 (C3')
        (dev / "batch.py").write_text("new\n")
        git(dev, "add", "batch.py"); git(dev, "commit", "-qm", "c3")
        self.c3_main = git(dev, "rev-parse", "HEAD").stdout.strip()
        wt = self.tmp / "wt"
        git(dev, "worktree", "add", "-q", "-b", "collection-launch", str(wt), "launch1")
        git(wt, "cherry-pick", self.c3_main)
        self.c3 = git(wt, "rev-parse", "HEAD").stdout.strip()
        self.dev = dev
        # NSCC checkout at C1, with untracked results of both batches
        nscc = self.tmp / "nscc"
        git(self.tmp, "clone", "-q", str(dev), str(nscc))
        git(nscc, "checkout", "-q", "-B", "main", self.c1)
        for d, body in (("results/ace/pilot_batch_a/r1/traj.jsonl", "a1 run\n"),
                        ("results/ace/pilot_batch_a2/r2/traj.jsonl", "a2 run\n"),
                        ("results/ace/pilot_batch_a2/_logs/r2/job.log", "log\n")):
            p = nscc / d
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        self.nscc = nscc
        self.inv1 = self.tmp / "a1.sha256"
        inventory(nscc / "results/ace/pilot_batch_a", ["r1"], self.inv1)
        self.inv2 = self.tmp / "a2.sha256"
        inventory(nscc / "results/ace/pilot_batch_a2", ["r2", "_logs/r2"], self.inv2)

    def bundle(self, ref, base):
        b = self.tmp / f"{ref}.bundle"
        git(self.dev, "bundle", "create", "-q", str(b), f"{base}..{ref}")
        return b

    def run_script(self, bundle, ref, expected, checkout=None, **env):
        e = dict(os.environ, **env)
        r = sh(self.tmp, "bash", str(SCRIPT), str(checkout or self.nscc), str(bundle), ref, expected,
               str(self.inv1), check=False, env=e)
        if checkout is None:
            # D-98: with the real checkout root, a refusal must never come from the root guard
            self.assertNotIn("not the repository root", r.stderr)
        return r

    def head(self):
        return git(self.nscc, "rev-parse", "HEAD").stdout.strip()

    def env(self):
        return {"FROM_COMMITS": self.c1, "EXTRA_INVENTORIES": f"{self.inv2}=results/ace/pilot_batch_a2"}

    def test_fast_forward_from_c1_keeps_both_batches(self):
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3, **self.env())
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(self.head(), self.c3)
        self.assertEqual((self.nscc / "results/ace/pilot_batch_a2/r2/traj.jsonl").read_text(), "a2 run\n")
        r2 = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3, **self.env())
        self.assertEqual(r2.returncode, 0, r2.stderr)                # idempotent rerun

    def test_default_behaviour_refuses_a_c1_head(self):
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3)
        self.assertEqual(r.returncode, 2)
        self.assertIn("neither an allowed starting commit", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_main_based_commit_collides_with_untracked_evidence(self):
        git(self.dev, "branch", "-f", "mainline", self.c3_main)
        r = self.run_script(self.bundle("mainline", self.c1), "mainline", self.c3_main, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("would overwrite untracked", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_changed_second_batch_is_refused(self):
        (self.nscc / "results/ace/pilot_batch_a2/r2/traj.jsonl").write_text("edited\n")
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("differs from its inventory", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_wrong_expected_sha_is_refused(self):
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3_main, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("is not the expected", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_tracked_change_is_refused(self):
        (self.nscc / "code.py").write_text("local edit\n")
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("tracked changes", r.stderr)

    # ---- D-98: repository-root guard compares physical paths ---------------------------------
    def test_checkout_reached_through_a_symlink_is_accepted(self):
        """The macOS case (/var -> /private/var), reproduced on any OS: the checkout root reached
        by a symlinked path. Before D-98 the logical `pwd` differed from git's physical top level."""
        alias = self.tmp / "alias_dir"
        alias.symlink_to(self.tmp, target_is_directory=True)
        via = alias / "nscc"
        self.assertNotEqual(str(via), os.path.realpath(via))
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3,
                            checkout=via, **self.env())
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(self.head(), self.c3)

    def test_temp_dir_alias_matches_git_toplevel_physically(self):
        """Direct check of the two sides of the comparison for the symlinked path."""
        alias = self.tmp / "alias_dir2"
        alias.symlink_to(self.tmp, target_is_directory=True)
        via = alias / "nscc"
        logical = sh(via, "bash", "-c", "cd \"$PWD\" 2>/dev/null; pwd", env=dict(os.environ, PWD=str(via))).stdout.strip()
        top = git(via, "rev-parse", "--show-toplevel").stdout.strip()
        physical = sh(via, "bash", "-c", "pwd -P").stdout.strip()
        self.assertEqual(logical, str(via))           # what the old guard compared ...
        self.assertNotEqual(logical, top)             # ... against git's physical path: mismatch
        self.assertEqual(physical, os.path.realpath(top))

    def test_subdirectory_is_refused(self):
        sub = self.nscc / "results"
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3,
                            checkout=sub, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("not the repository root", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_symlink_to_a_subdirectory_is_refused(self):
        link = self.tmp / "looks_like_a_root"
        link.symlink_to(self.nscc / "results", target_is_directory=True)
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3,
                            checkout=link, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertIn("not the repository root", r.stderr)
        self.assertEqual(self.head(), self.c1)

    def test_directory_outside_any_repository_is_refused(self):
        plain = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, plain)
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3,
                            checkout=plain, **self.env())
        self.assertEqual(r.returncode, 2)
        self.assertRegex(r.stderr, "not inside a git (repository|work tree)|not the repository root")
        self.assertEqual(self.head(), self.c1)

    def test_bad_extra_inventory_entry(self):
        r = self.run_script(self.bundle("collection-launch", self.c1), "collection-launch", self.c3,
                            FROM_COMMITS=self.c1, EXTRA_INVENTORIES="nonsense")
        self.assertEqual(r.returncode, 2)
        self.assertIn("bad EXTRA_INVENTORIES", r.stderr)


if __name__ == "__main__":
    unittest.main()
