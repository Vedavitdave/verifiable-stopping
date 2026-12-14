"""Pipeline-validation batch A: three packaged combinational tasks x seeds 0, 1, 2 = nine
formal-gated ACE runs. This validates the pipeline; it is NOT a GBT dataset and NOT an
evaluation result.

Subcommands (all fail closed; nothing is ever overwritten):

  lock       (laptop)  pin every package file, the pinned sources and the transfer bundle in the
                       TRACKED lock file task_specs/pilot_batch_a.lock.json
  bundle     (laptop)  write the deterministic transfer tar of the gitignored inputs
  unbundle   (NSCC)    check the tar against the lock, extract only the expected files
  preflight  (job)     git state, lock, rebuild, description reviews, tool/model versions,
                       harness settings, and a full real-tool package validation per task;
                       creates the batch root and writes preflight.json
  run        (job)     one seed: run_ace_loop with the fixed policy into <batch>/seed_<s>
  report     (job/laptop) outcomes, tokens, checker time, formal rejections, unresolved runs,
                       and dataset-adapter validation (no model fitting)

Batches (`--batch`, default pilot_batch_a): pilot_batch_a = package v2, formal_gate/v1 (ran as
pilot-a-r1; unchanged); pilot_batch_a2 = package v3, formal_gate/v2 with the restricted-language
pilot contract rtl_language/v1. See BATCHES.

The fixed policy (formal-gated ACE, baseline-v1 ladder, give-up off) lives in POLICY below and
is not parameterised.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import pathlib
import platform
import re
import subprocess
import sys
import tarfile
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import task_packager as TP                               # noqa: E402

ROOT = TP.ROOT
BATCH_SCHEMA = "pilot_batch/v1"
BATCH_NAME = "pilot_batch_a"
TASKS = ("oc26_mux4to1", "oc22_gray2bin", "oc02_bitscan")
SEEDS = (0, 1, 2)
PACKAGE_DIR = TP.PACKAGE_ROOT                            # external_sources/task_packages/v2
LOCK_PATH = HERE / "task_specs" / "pilot_batch_a.lock.json"
REVIEWS_PATH = HERE / "task_specs" / "description_reviews.json"
BUNDLE_PATH = ROOT / "external_sources" / "transfer" / "pilot_batch_a_inputs.tar"
RESULTS_ROOT = ROOT / "results" / "ace" / BATCH_NAME
MODEL = "qwen2.5-coder:7b"
NUM_PREDICT = 2048
POLICY = {
    "success_gate": "formal",
    "termination": "fixed", "termination_n": 20, "hard_cap": 20,
    "reset_after_no_improvement": 2, "reason_rung": True,
    "temperature": 0.0, "model": MODEL, "num_predict": NUM_PREDICT,
    "policy_id": "baseline-v1-ladder/give-up-off/formal-gate",
}
# NSCC versions recorded in D-59/D-62/D-74 (Yosys tool env D-58). A mismatch fails preflight.
EXPECTED_VERSIONS = {"python": "3.11.", "iverilog": "Icarus Verilog version 13.0",
                     "yosys": "Yosys 0.69", "ollama": "0.33.1"}
OLLAMA_API = "http://127.0.0.1:11434"


class BatchConfig:
    """One pipeline-validation batch: its package version, gate contract, lock, bundle, results
    tree and policy. pilot_batch_a (package v2, formal_gate/v1) is the default and unchanged;
    pilot_batch_a2 adds the restricted-language pilot contract (package v3, formal_gate/v2)."""

    def __init__(self, name, package_version, gate_contract, language_contract, policy_id,
                 pbs_script, id_prefix, tasks=TASKS, seeds=SEEDS, package_dir=None, scope=None,
                 checker=None):
        self.name = name
        self.package_version = package_version
        self.gate_contract = gate_contract
        self.language_contract = language_contract
        self.checker = checker                  # formal_gate/v3, v4 batches: the gate's checker version
        self.tasks = tuple(tasks)
        self.seeds = tuple(seeds)
        self.package_dir = pathlib.Path(package_dir) if package_dir else TP.package_root(package_version)
        self.scope = scope or ("Pipeline validation of 3 small tasks x 3 seeds. Seeds share early candidates at "
                               "temperature 0. Not a GBT dataset and not an evaluation result.")
        self.lock_path = HERE / "task_specs" / f"{name}.lock.json"
        self.bundle_path = ROOT / "external_sources" / "transfer" / f"{name}_inputs.tar"
        self.results_root = ROOT / "results" / "ace" / name
        self.policy = dict(POLICY, policy_id=policy_id)
        self.pbs_script = pbs_script
        self.id_prefix = id_prefix


BATCHES = {
    "pilot_batch_a": BatchConfig("pilot_batch_a", "v2", "formal_gate/v1", None,
                                 POLICY["policy_id"], "nscc/run_pilot_batch_a.pbs", "pilot-a-r"),
    "pilot_batch_a2": BatchConfig("pilot_batch_a2", "v3", "formal_gate/v2", "rtl_language/v1",
                                  "baseline-v1-ladder/give-up-off/formal-gate-v2+rtl_language-v1",
                                  "nscc/run_pilot_batch_a2.pbs", "pilot-a2-r"),
    # D-96: first live collection batch. Nine new external tasks (7 projects, 2 sources); ONE run
    # per task (seed 0); repeats are decided after the histories are inspected.
    # D-97 (before any launch): moved from package v4 / formal_gate/v3 / checker v2 to package v5 /
    # formal_gate/v4 / checker formal_equivalence/v3 (`proc -norom`), because under v2 a correct
    # constant case-table candidate (>= 8 entries) is refused as a ROM (scope_violation) and the
    # run halts unresolved. Prompts, references and vectors are byte-identical to v4, so the D-96
    # reviews still bind. ot_ascon_sbox stays out: adding it is a separate batch decision.
    "collection_b1": BatchConfig(
        "collection_b1", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b1.pbs", "collection-b1-r",
        tasks=("oc13_qadd", "cvw_aplusbeq0", "cvw_prioritythermometer", "cv32_popcnt", "cv32_ff_one",
               "ot_onehot_enc", "present_permutation", "axis_priority_encoder", "nyuzi_oh_to_idx"),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_r1",
        checker="formal_equivalence/v3",
        scope=("First live collection batch: 9 external combinational tasks from 7 projects and 2 sources, "
               "one run each (seed 0). Exploratory: decides whether repeats and the next tasks are worth "
               "running. Not yet a GBT dataset (see docs/first_collection_plan.md readiness criteria) and "
               "not an evaluation result.")),
    # D-104: second collection batch. Six new external tasks (3 projects, 2 sources) under EXACTLY
    # collection_b1's contract and policy id (package v5 / formal_gate/v4 / checker v3 /
    # rtl_language/v1, cap 20), so b1 and b2 pool; one run per task (seed 0). Packages from
    # v5_collection_b2_r2 (D-103 rebuild; the first b2 build is kept, never used).
    "collection_b2": BatchConfig(
        "collection_b2", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b2.pbs", "collection-b2-r",
        tasks=("ot_ascon_sbox", "present_sbox", "ot_hamming_enc22", "ot_hamming_dec22", "cvw_clmul",
               "cvw_comparator16"),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b2_r2",
        checker="formal_equivalence/v3",
        scope=("Second collection batch: 6 external combinational tasks (S-boxes, SECDED checksum, carry-less "
               "multiply, comparison) from 3 projects and 2 sources, one run each (seed 0), same contract as "
               "collection_b1 so the two pool. Exploratory; not yet a GBT dataset (docs/first_collection_plan.md "
               "readiness criteria) and not an evaluation result.")),
    "collection_b3": BatchConfig(
        "collection_b3", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b3.pbs", "collection-b3-r",
        tasks=("nyuzi_reciprocal_rom", "secworks_sha256_k", "zipcpu_iscachable", "caliptra_axi_addr"),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b3_r2",
        checker="formal_equivalence/v3",
        scope=("Third collection batch: four new external combinational tasks from four projects, "
               "one run each (seed 0), under the same contract and repair policy as b1 and b2. "
               "Adds histories for exploratory GBT fitting; not an evaluation result.")),
    "collection_b4": BatchConfig(
        "collection_b4", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b4.pbs", "collection-b4-r",
        tasks=('jt12_pg_detune', 'jt12_eg_final', 'jt12_pg_inc', 'jt51_lin2exp', 'usbh_crc16', 'c906_booth_code33', 'c906_plic_arb4', 'serv_rf_if'),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b4_r1",
        checker="formal_equivalence/v3",
        scope=("Fourth collection batch: eight new combinational tasks from five projects, "
               "one run each (seed 0), same collection contract as b1-b3. "
               "jt12 and jt51 share held-out family jotego. Exploratory data, not an evaluation result.")),
    "collection_b5": BatchConfig(
        "collection_b5", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b5.pbs", "collection-b5-r",
        tasks=('j80_scancode_translator', 'hazard3_onehot_encode', 'pulp_divsqrt_iteration', 'c906_ifu_pre_decd', 'c906_fcnvt_xtoh_sh', 'jt51_pm', 'jt12_eg_step'),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b5_r1",
        checker="formal_equivalence/v3",
        scope=("Fifth collection batch: seven new combinational tasks, one run each (seed 0), "
               "under the unchanged b1-b4 contract and repair policy. Related source families "
               "must remain grouped in later GBT testing; see task_specs/source_families.json. "
               "Exploratory repair histories, not an evaluation result.")),
    "collection_b6": BatchConfig(
        "collection_b6", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b6.pbs", "collection-b6-r",
        tasks=('c910_fadd_close_s0', 'c910_decd_special', 'cva5_fp_special', 'hazard3_shift_barrel', 'uhd_float_to_fixed', 'uhd_cic_dec_shifter', 'j80_jump_test'),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b6_r2",
        checker="formal_equivalence/v3",
        scope=("Sixth collection batch: seven Mac-qualified combinational tasks, one run each at seed 0. "
               "Same collection policy as B1-B5; no learned early stopping. "
               "New histories for GBT training, not benchmark evaluation.")),
    # D-113: seventh collection batch. Two Mac-validated tasks (r7/r8 sourcing), one run each at seed 0,
    # under exactly B1-B6's contract and policy. c910_pmp_comp_hit needs cpu_cfig.h (support_files/v1),
    # which input_files() pins and transfers like B6's dependencies.
    "collection_b7": BatchConfig(
        "collection_b7", "v5", "formal_gate/v4", "rtl_language/v1",
        "baseline-v1-ladder/give-up-off/formal-gate-v4+rtl_language-v1",
        "nscc/run_collection_b7.pbs", "collection-b7-r",
        tasks=('c910_pmp_comp_hit', 'jku_alu16_flags'),
        seeds=(0,), package_dir=ROOT / "external_sources" / "task_packages" / "v5_collection_b7_r1",
        checker="formal_equivalence/v3",
        scope=("Seventh collection batch: two Mac-validated combinational tasks (T-Head PMP address match; "
               "JKU 16-bit ALU with flags), one run each at seed 0. Same collection policy as B1-B6; "
               "no learned early stopping. New histories for GBT training, not benchmark evaluation.")),
}
# Bounded late-recovery probe: stage A only. Stage B needs its own audited setup.
BATCHES["late_recovery_a"] = BatchConfig(
    "late_recovery_a", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["collection_b7"].policy["policy_id"],
    "nscc/run_late_recovery_a.pbs", "late-recovery-a-r",
    tasks=('c906_booth_code33', 'uhd_float_to_fixed', 'ot_hamming_enc22', 'cvw_comparator16'),
    seeds=(1,), package_dir=ROOT / "external_sources/task_packages/v5_late_recovery_a",
    checker="formal_equivalence/v3",
    scope="Late-recovery probe stage A: four previously capped external tasks, seed 1 only. Same policy and checker; no learned stopping. Stage B is not automatically submitted. Selected diagnostic sample, not new independent tasks or benchmark evaluation.")
# Stage B follows the completed seed-1 operational/diversity audit (no outcome-based selection).
BATCHES["late_recovery_b"] = BatchConfig(
    "late_recovery_b", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["late_recovery_a"].policy["policy_id"],
    "nscc/run_late_recovery_b.pbs", "late-recovery-b-r",
    tasks=BATCHES["late_recovery_a"].tasks, seeds=(2,), package_dir=BATCHES["late_recovery_a"].package_dir,
    checker="formal_equivalence/v3",
    scope="Late-recovery probe stage B: same four previously capped external tasks, seed 2 only. Stage A operational/diversity audit passed. No task substitution, policy changes or learned stopping; not benchmark evaluation.")
# Late-recovery wave C, stage C1 (docs/late_recovery_wave_c.md). Ten previously capped external tasks, the FIRST
# new seed of each: seed 1 where only seed 0 exists, seed 3 where seeds 0-2 exist. One BatchConfig has one seed,
# so C1 is two sub-batches run by ONE job (nscc/run_late_recovery_c1.pbs); late_recovery_c.py pins the schedule.
# Same packages (byte-identical to the collected runs), checker, repair policy and 20-attempt budget as B7.
_LRC_PKG = ROOT / "external_sources/task_packages/v5_late_recovery_c"
BATCHES["late_recovery_c1_s1"] = BatchConfig(
    "late_recovery_c1_s1", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["collection_b7"].policy["policy_id"],
    "nscc/run_late_recovery_c1.pbs", "late-recovery-c1-r",
    tasks=('cvw_clmul', 'jt12_pg_detune', 'jt12_pg_inc', 'c906_plic_arb4', 'ot_hamming_dec22', 'serv_rf_if'),
    seeds=(1,), package_dir=_LRC_PKG, checker="formal_equivalence/v3",
    scope="Late-recovery wave C, stage C1 (seed-1 part): six previously capped external tasks with only seed 0 so far, seed 1 only. Same policy and checker as B7; no learned stopping. Selected diagnostic sample of hard tasks, not new independent tasks or benchmark evaluation.")
BATCHES["late_recovery_c1_s3"] = BatchConfig(
    "late_recovery_c1_s3", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["collection_b7"].policy["policy_id"],
    "nscc/run_late_recovery_c1.pbs", "late-recovery-c1-r",
    tasks=('cvw_comparator16', 'uhd_float_to_fixed', 'c906_booth_code33', 'ot_hamming_enc22'),
    seeds=(3,), package_dir=_LRC_PKG, checker="formal_equivalence/v3",
    scope="Late-recovery wave C, stage C1 (seed-3 part): four previously capped external tasks already run at seeds 0-2, seed 3 only. Same policy and checker as B7; no learned stopping. Selected diagnostic sample of hard tasks, not new independent tasks or benchmark evaluation.")
# Wave C, stage C2 (after the C1 audit and diversity gate passed): the SAME ten tasks, packages and policy, the
# NEXT new seed of each (seed 2 where C1 used seed 1, seed 4 where C1 used seed 3). Run by nscc/run_late_recovery_c2.pbs.
BATCHES["late_recovery_c2_s2"] = BatchConfig(
    "late_recovery_c2_s2", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["collection_b7"].policy["policy_id"],
    "nscc/run_late_recovery_c2.pbs", "late-recovery-c2-r",
    tasks=BATCHES["late_recovery_c1_s1"].tasks, seeds=(2,), package_dir=_LRC_PKG, checker="formal_equivalence/v3",
    scope="Late-recovery wave C, stage C2 (seed-2 part): the six C1 seed-1 tasks, seed 2 only. Same packages, policy and checker as C1/B7; no learned stopping. Replication of selected hard tasks, not new independent tasks or benchmark evaluation.")
BATCHES["late_recovery_c2_s4"] = BatchConfig(
    "late_recovery_c2_s4", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["collection_b7"].policy["policy_id"],
    "nscc/run_late_recovery_c2.pbs", "late-recovery-c2-r",
    tasks=BATCHES["late_recovery_c1_s3"].tasks, seeds=(4,), package_dir=_LRC_PKG, checker="formal_equivalence/v3",
    scope="Late-recovery wave C, stage C2 (seed-4 part): the four C1 seed-3 tasks, seed 4 only. Same packages, policy and checker as C1/B7; no learned stopping. Replication of selected hard tasks, not new independent tasks or benchmark evaluation.")
CFG = BATCHES["pilot_batch_a"]


def use(name: str) -> BatchConfig:
    """Select the batch every function below refers to by default."""
    global CFG
    if name not in BATCHES:
        raise BatchError(f"unknown batch {name!r}")
    CFG = BATCHES[name]
    return CFG


class BatchError(RuntimeError):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    return sha256_bytes(pathlib.Path(p).read_bytes())


def _write_new(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as fh:
        fh.write(text)


def _dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, allow_nan=False) + "\n"


# ------------------------------------------------------------------ inputs and lock

def input_files(pkg_dir=None, root=ROOT, tasks=None) -> dict:
    """Repo-relative path -> absolute path for every gitignored input of the batch."""
    pkg_dir, root = pathlib.Path(pkg_dir or CFG.package_dir), pathlib.Path(root)
    tasks = tasks or CFG.tasks
    out = {}
    for tid in tasks:
        spec = TP.load_spec(HERE / "task_specs" / f"{tid}.json")
        src = root / spec["provenance"]["local_file"]
        out[str(src.relative_to(root))] = src
        # Multi-file tasks must rebuild from pinned dependencies on the destination.
        for support in TP.support_files(spec):
            dep = root / support["local_file"]
            out[str(dep.relative_to(root))] = dep
        for suffix in ("prompt.txt", "ref.sv", "test.sv", "gate.json", "package.json"):
            p = pkg_dir / f"{tid}_{suffix}"
            out[str(p.relative_to(root))] = p
    return dict(sorted(out.items()))


def bundle_bytes(files: dict) -> bytes:
    """Deterministic tar: sorted names, fixed mode/owner/mtime, regular files only."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for rel, p in sorted(files.items()):
            data = pathlib.Path(p).read_bytes()
            info = tarfile.TarInfo(rel)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make_lock(pkg_dir=None, root=ROOT, tasks=None) -> dict:
    pkg_dir = pathlib.Path(pkg_dir or CFG.package_dir)
    tasks = tasks or CFG.tasks
    tasks_out = {}
    for tid in tasks:
        m = TP.verify(pkg_dir, tid)                       # package files match their manifest
        tasks_out[tid] = {"manifest_sha256": sha256_file(pkg_dir / f"{tid}_package.json"),
                          "files": m["files"], "spec_sha256": m["spec"]["sha256"],
                          "source_sha256": m["provenance"]["source_sha256"],
                          "prompt_sha256": m["files"][f"{tid}_prompt.txt"],
                          "test_mode": m["test"]["mode"], "vectors": m["test"]["vectors"],
                          "vectors_sha256": m["test"]["vectors_sha256"],
                          "formal_available_at_evaluation": m["formal_available_at_evaluation"],
                          "project_id": m["provenance"]["project"], "source": m["provenance"]["source"]}
        if m["package_version"] != CFG.package_version:
            raise BatchError(f"{tid}: package {m['package_version']} is not {CFG.name}'s {CFG.package_version}")
        if CFG.language_contract:
            if m["gate"].get("language_contract") != CFG.language_contract:
                raise BatchError(f"{tid}: package gate does not name {CFG.language_contract}")
            tasks_out[tid]["language_contract"] = CFG.language_contract
        if CFG.checker:
            if m["gate"].get("checker_version") != CFG.checker:
                raise BatchError(f"{tid}: package gate does not name checker {CFG.checker}")
            tasks_out[tid]["checker"] = CFG.checker
            tasks_out[tid]["replay_timeout_s"] = m["gate"].get("replay_timeout_s")
    files = input_files(pkg_dir, root, tasks)
    return {"schema": "pilot_batch_lock/v1", "batch": CFG.name,
            "package_version": CFG.package_version, "packager": TP.VERSIONS[CFG.package_version]["packager"],
            "package_dir": str(pkg_dir.relative_to(root)), "tasks": tasks_out,
            "inputs": {rel: sha256_file(p) for rel, p in files.items()},
            "bundle": {"path": str(CFG.bundle_path.relative_to(ROOT)),
                       "sha256": sha256_bytes(bundle_bytes(files))}}


def load_lock(path=None) -> dict:
    path = path or CFG.lock_path
    lock = json.loads(pathlib.Path(path).read_text())
    if (lock.get("schema") != "pilot_batch_lock/v1" or sorted(lock["tasks"]) != sorted(CFG.tasks)
            or lock.get("batch") != CFG.name):
        raise BatchError(f"{path}: not the {CFG.name} lock")
    return lock


def check_inputs(lock: dict, root=ROOT) -> dict:
    """Every gitignored input present with the locked bytes."""
    root = pathlib.Path(root)
    bad = {rel: ("missing" if not (root / rel).is_file() else "sha256 differs")
           for rel, h in lock["inputs"].items()
           if not (root / rel).is_file() or sha256_file(root / rel) != h}
    if bad:
        raise BatchError(f"gitignored inputs differ from the lock: {bad}")
    return {"files_checked": len(lock["inputs"])}


def check_rebuild(lock: dict, workdir: pathlib.Path) -> dict:
    """Rebuild every package from its tracked spec and pinned source; must equal the lock."""
    out = {}
    for tid, t in lock["tasks"].items():
        m = TP.build(HERE / "task_specs" / f"{tid}.json", workdir / tid, version=lock["package_version"])
        if m["files"] != t["files"]:
            raise BatchError(f"{tid}: rebuilt package differs from the lock")
        if sha256_file(workdir / tid / f"{tid}_package.json") != t["manifest_sha256"]:
            raise BatchError(f"{tid}: rebuilt manifest differs from the lock")
        out[tid] = "identical"
    return out


def unbundle(bundle_path=None, lock_path=None, root=ROOT) -> dict:
    lock, root = load_lock(lock_path), pathlib.Path(root)
    bundle_path = bundle_path or CFG.bundle_path
    data = pathlib.Path(bundle_path).read_bytes()
    if sha256_bytes(data) != lock["bundle"]["sha256"]:
        raise BatchError("bundle sha256 differs from the lock")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r") as tar:
        members = tar.getmembers()
        names = [m.name for m in members]
        if sorted(names) != sorted(lock["inputs"]) or any(not m.isfile() for m in members):
            raise BatchError("bundle members differ from the locked input list")
        for m in members:
            body = tar.extractfile(m).read()
            if sha256_bytes(body) != lock["inputs"][m.name]:
                raise BatchError(f"{m.name}: bundled bytes differ from the lock")
            dst = root / m.name
            if dst.exists():
                if dst.read_bytes() != body:
                    raise BatchError(f"{dst} exists with different content; not overwritten")
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(body)
    return check_inputs(lock, root)


# ------------------------------------------------------------------ reviews

def check_reviews(lock: dict, path=REVIEWS_PATH) -> dict:
    """Each task's exact prompt must carry an approving review for this batch. AI technical
    reviews are accepted for the pilot but reported as such, never as human certification."""
    revs = json.loads(pathlib.Path(path).read_text())["reviews"]
    out = {}
    for tid, t in lock["tasks"].items():
        ok = [r for r in revs if r["task_id"] == tid and r["prompt_sha256"] == t["prompt_sha256"]
              and r["verdict"] == "approved" and CFG.name in r["approved_for"]]
        if not ok:
            raise BatchError(f"{tid}: no approving review of prompt {t['prompt_sha256'][:12]} for {CFG.name}")
        out[tid] = sorted({r["kind"] for r in ok})
    return out


# ------------------------------------------------------------------ environment

def _first_line(cmd) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    text = (r.stdout or "") + (r.stderr or "")
    if r.returncode != 0 and not text.strip():
        raise BatchError(f"{cmd[0]} failed (exit {r.returncode})")
    return text.strip().splitlines()[0] if text.strip() else ""


def tool_versions() -> dict:
    return {"python": platform.python_version(),
            "iverilog": _first_line(["iverilog", "-V"]),
            "vvp": _first_line(["vvp", "-V"]),
            "yosys": _first_line(["yosys", "-V"])}


def ollama_state(api=OLLAMA_API) -> dict:
    def get(path):
        with urllib.request.urlopen(api + path, timeout=10) as r:
            return json.loads(r.read().decode())
    ver = get("/api/version").get("version")
    models = {m["name"]: m for m in get("/api/tags").get("models", [])}
    m = models.get(MODEL)
    return {"ollama": ver, "model": MODEL, "model_present": m is not None,
            "model_digest": m.get("digest") if m else None,
            "model_details": m.get("details") if m else None}


def harness_settings() -> dict:
    import verilog_pipeline as VP
    return {"model": VP.MODEL, "num_predict": VP.MAX_OUTPUT_TOKENS, "ollama_url": VP.OLLAMA_URL}


def check_environment(versions: dict, oll: dict, harness: dict, expect_digest=None) -> list:
    problems = []
    for k, want in EXPECTED_VERSIONS.items():
        have = oll.get("ollama") if k == "ollama" else versions.get(k)
        if not have or (not str(have).startswith(want) and want not in str(have)):
            problems.append(f"{k}: expected {want!r}, found {have!r}")
    if not oll.get("model_present"):
        problems.append(f"model {MODEL} not installed in Ollama")
    norm = lambda d: str(d or "").removeprefix("sha256:")                     # noqa: E731
    if expect_digest and norm(oll.get("model_digest")) != norm(expect_digest):
        problems.append(f"model digest {oll.get('model_digest')} != expected {expect_digest}")
    if harness["model"] != MODEL:
        problems.append(f"harness model {harness['model']} != {MODEL} (is URECA_MODEL set?)")
    if harness["num_predict"] != NUM_PREDICT:
        problems.append(f"harness num_predict {harness['num_predict']} != {NUM_PREDICT}")
    if not harness["ollama_url"].startswith(("http://localhost:11434", "http://127.0.0.1:11434")):
        problems.append(f"harness Ollama URL {harness['ollama_url']} is not the local server")
    return problems


def git_state(root=ROOT) -> dict:
    def g(*a):
        r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            raise BatchError(f"git {' '.join(a)} failed: {r.stderr.strip()}")
        return r.stdout.strip()
    return {"head": g("rev-parse", "HEAD"),
            "tracked_changes": [l for l in g("status", "--porcelain", "--untracked-files=no").splitlines() if l]}


# ------------------------------------------------------------------ code pin

CODE_DIRS = ("verilog_eval_demo", "nscc")            # sys.path[0] is the script directory
CODE_SUFFIXES = (".py", ".pyc", ".pyd", ".so", ".pbs", ".sh")
PBS_SCRIPT = "nscc/run_pilot_batch_a.pbs"
# Everything the job executes in this process: loaded before the integrity check so the
# check sees every project module actually imported.
BATCH_MODULES = ("run_ace_loop", "run_escalation_loop", "verilog_pipeline", "formal_gate",
                 "formal_equivalence", "diff_sim", "task_packager", "package_validation",
                 "stopping_dataset", "gbt_stopping", "ace.actions", "ace.reflector",
                 "ace.coordinator", "ace.termination", "ace.context", "ace.schema",
                 "ace.trajectory", "ace.seeds", "ace.metrics", "ace._reuse",
                 "language_contract", "language_probe", "pilot_diagnostics")


def _git(root, *a) -> str:
    r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    if r.returncode != 0:
        raise BatchError(f"git {' '.join(a)} failed: {r.stderr.strip()}")
    return r.stdout


def import_batch_modules() -> None:
    import importlib
    for m in BATCH_MODULES:
        importlib.import_module(m)


def loaded_project_files(root=ROOT) -> list:
    """Repo-relative paths of every module loaded in this process that lives in the repo."""
    root = pathlib.Path(root).resolve()
    out = set()
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        p = pathlib.Path(f).resolve()
        if root in p.parents and p.is_file():
            out.add(str(p.relative_to(root)))
    return sorted(out)


def code_integrity(expected_commit, root=ROOT, files=None) -> dict:
    """The reviewed code, exactly: HEAD is the expected commit; every executed project file
    (loaded modules + the PBS script) is tracked and unmodified; and no untracked or ignored
    code file sits in a directory Python or PBS executes from (it could shadow a module)."""
    if not re.fullmatch(r"[0-9a-f]{40}", expected_commit or ""):
        raise BatchError("expected commit must be the full 40-character SHA of the reviewed commit")
    head = _git(root, "rev-parse", "HEAD").strip()
    if head != expected_commit:
        raise BatchError(f"HEAD {head} is not the reviewed commit {expected_commit}")
    files = sorted(set(files if files is not None else loaded_project_files(root)) | {CFG.pbs_script})
    tracked = set(_git(root, "ls-files", "-z").split("\0")) - {""}
    untracked = [f for f in files if f not in tracked]
    if untracked:
        raise BatchError(f"executed code is not tracked: {untracked}")
    changed = [l for l in _git(root, "status", "--porcelain", "--untracked-files=no", "--", *files).splitlines() if l]
    if changed:
        raise BatchError(f"executed code differs from the commit: {changed}")
    stray = []
    for flags in (("--others", "--exclude-standard"), ("--others", "--ignored", "--exclude-standard")):
        for f in _git(root, "ls-files", *flags, "--", *CODE_DIRS).splitlines():
            if f.endswith(CODE_SUFFIXES) and "__pycache__/" not in f:
                stray.append(f)
    if stray:
        raise BatchError(f"untracked or ignored code in {CODE_DIRS}: {sorted(set(stray))}")
    blobs = _git(root, "ls-files", "-s", "--", *files)
    return {"expected_commit": expected_commit, "head": head, "files_checked": len(files),
            "files_blob_sha256": sha256_bytes(blobs.encode()), "files": files}


# ------------------------------------------------------------------ preflight

def check_language_probe(probe_fn=None) -> dict:
    """formal_gate/v2 batches: the construct probe on THESE tools must reproduce the frozen
    verdicts (language_contract.EXPECTED_PROBE_VERDICTS); any difference refuses the batch."""
    import language_contract as LC
    import language_probe as LP
    rep = (probe_fn or LP.probe)()
    got = {k: v["verdict"] for k, v in rep["constructs"].items()}
    if got != LC.EXPECTED_PROBE_VERDICTS:
        diff = {k: (LC.EXPECTED_PROBE_VERDICTS.get(k), got.get(k))
                for k in set(got) | set(LC.EXPECTED_PROBE_VERDICTS)
                if got.get(k) != LC.EXPECTED_PROBE_VERDICTS.get(k)}
        raise BatchError(f"language probe differs from the frozen contract: {diff}")
    return {"verdicts_match": True, "probe_script_sha256": rep.get("probe_script_sha256"),
            "fixture_manifest_sha256": rep.get("fixture_manifest_sha256"),
            "versions": (rep.get("environment") or {}).get("versions")}


def preflight(batch_root, *, expected_commit, expect_digest, lock_path=None, reviews_path=REVIEWS_PATH,
              pkg_dir=None, root=ROOT, allow_dirty=False, env_probe=None, validate_fn=None,
              code_check=None, probe_fn=None) -> dict:
    """Everything that must hold before the first model call. Writes <batch>/preflight.json.
    The reviewed commit and the model digest are both required. `env_probe`, `validate_fn`
    and `code_check` exist only so the offline tests can replace real tools and git."""
    lock_path, pkg_dir = lock_path or CFG.lock_path, pkg_dir or CFG.package_dir
    batch_root = pathlib.Path(batch_root)
    batch_root.mkdir(parents=True, exist_ok=False)       # a batch ID is used once
    rep = {"schema": BATCH_SCHEMA, "batch": CFG.name, "batch_root": str(batch_root), "policy": CFG.policy,
           "package_version": CFG.package_version, "gate_contract": CFG.gate_contract,
           "language_contract": CFG.language_contract,
           "tasks": list(CFG.tasks), "seeds": list(CFG.seeds), "checks": {}, "problems": []}
    ck = rep["checks"]

    def step(name, fn):
        try:
            ck[name] = fn()
        except Exception as e:                            # recorded, then the whole preflight fails
            ck[name] = {"error": f"{type(e).__name__}: {e}"}
            rep["problems"].append(f"{name}: {e}")

    git = git_state(root)
    ck["git"] = git
    if git["tracked_changes"] and not allow_dirty:
        rep["problems"].append("tracked checkout is not clean")
    rep["expected_commit"], rep["expected_model_digest"] = expected_commit, expect_digest
    if not expect_digest:
        rep["problems"].append("model digest not pinned (pass the reviewed digest)")
    import_batch_modules()
    step("code", code_check or (lambda: code_integrity(expected_commit, root)))
    lock = load_lock(lock_path)
    ck["lock"] = {"sha256": sha256_file(lock_path), "bundle_sha256": lock["bundle"]["sha256"]}
    step("inputs", lambda: check_inputs(lock, root))
    step("rebuild", lambda: check_rebuild(lock, batch_root / "preflight" / "rebuild"))
    step("reviews", lambda: check_reviews(lock, reviews_path))
    if CFG.language_contract:
        step("language_probe", lambda: check_language_probe(probe_fn))
    env = (env_probe or (lambda: (tool_versions(), ollama_state(), harness_settings())))()
    ck["tools"], ck["ollama"], ck["harness"] = env
    rep["problems"] += check_environment(*env, expect_digest=expect_digest)

    def validate_all():
        import package_validation as PV
        fn = validate_fn or PV.validate
        out = {}
        for tid in CFG.tasks:
            r = fn(HERE / "task_specs" / f"{tid}.json", pathlib.Path(pkg_dir),
                   batch_root / "preflight" / f"validate_{tid}")
            out[tid] = r["summary"]
            if not r["summary"]["all_checks_passed"]:
                raise BatchError(f"{tid}: package validation failed on these tools: {r['summary']}")
        return out
    if not rep["problems"]:
        step("package_validation", validate_all)
    rep["passed"] = not rep["problems"]
    _write_new(batch_root / "preflight.json", _dump(rep))
    return rep


# ------------------------------------------------------------------ run one seed

def run_argv(batch_root, seed: int, pkg_dir=None) -> list:
    p, pkg_dir = CFG.policy, pkg_dir or CFG.package_dir
    return ["--problems", *CFG.tasks, "--problems-dir", str(pkg_dir),
            "--success-gate", p["success_gate"], "--seed", str(seed),
            "--temperature", str(p["temperature"]), "--termination", p["termination"],
            "--termination-n", str(p["termination_n"]), "--hard-cap", str(p["hard_cap"]),
            "--reset-after-no-improvement", str(p["reset_after_no_improvement"]),
            "--out-root", str(batch_root), "--run-id", f"seed_{seed}"]


def run_seed(batch_root, seed: int, *, expected_commit, pkg_dir=None, root=ROOT, code_check=None) -> int:
    batch_root = pathlib.Path(batch_root)
    if seed not in CFG.seeds:
        raise BatchError(f"seed {seed} is not in {CFG.seeds}")
    pre = json.loads((batch_root / "preflight.json").read_text())
    if not pre.get("passed"):
        raise BatchError("preflight did not pass; no run")
    if pre.get("batch", "pilot_batch_a") != CFG.name:
        raise BatchError(f"preflight was for {pre.get('batch')}, not {CFG.name}")
    if pre.get("expected_commit") != expected_commit:
        raise BatchError("expected commit differs from the one the preflight checked")
    if (batch_root / f"seed_{seed}").exists():
        raise BatchError(f"seed_{seed} already exists; runs never append")
    import_batch_modules()
    import run_ace_loop
    (code_check or (lambda: code_integrity(expected_commit, root)))()   # again, just before the model
    return run_ace_loop.main(run_argv(batch_root, seed, pkg_dir))


# ------------------------------------------------------------------ report

def _call_tokens(c) -> int:
    return 0 if not c else (c.get("input_tokens") or 0) + (c.get("output_tokens") or 0)


def _call_wall(c) -> float:
    return 0.0 if not c else float(c.get("wall_latency_s") or 0.0)


def _expected_config(seed: int, pkg_dir) -> dict:
    return {"seed": seed, "temperature": CFG.policy["temperature"], "model": MODEL, "problems": list(CFG.tasks),
            "problems_dir": str(pkg_dir)}


def identity_problems(traj: pathlib.Path, tid: str, lock: dict) -> list:
    """The run must carry the locked external-task identity, never the VerilogEval label."""
    from ace import trajectory as TRAJ
    term = TRAJ.terminal(traj) or {}
    ident, t = term.get("task_identity"), lock["tasks"][tid]
    want = f"external:{t['source']}/{t['project_id']}/{tid}"
    if not ident:
        return [f"{traj}: no task identity recorded"]
    out = []
    if ident.get("dataset") != want or (term.get("context_final") or {}).get("dataset") != want:
        out.append(f"{traj}: dataset {ident.get('dataset')!r} / context "
                   f"{(term.get('context_final') or {}).get('dataset')!r}, expected {want!r}")
    if ident.get("manifest_sha256") != t["manifest_sha256"]:
        out.append(f"{traj}: package manifest differs from the lock")
    return out


def run_outcome(traj: pathlib.Path) -> dict:
    from ace import trajectory as TRAJ
    recs, term = TRAJ.iterations(traj), TRAJ.terminal(traj)
    calls = [c for r in recs for c in (r.get("generation_calls") or [])]
    calls += [r.get("reflection_call") for r in recs if r.get("reflection_call")]
    failed = (term or {}).get("failed_generation") or {}
    calls += failed.get("generation_calls") or []
    decisions, formal_results, notices = {}, {}, 0
    for r in recs:
        g = r.get("formal_gate") or {}
        decisions[g.get("decision", "MISSING")] = decisions.get(g.get("decision", "MISSING"), 0) + 1
        f = (g.get("formal") or {}).get("result") or "NOT_RUN"
        formal_results[f] = formal_results.get(f, 0) + 1
        notices += bool(g.get("notice_applied"))
    first_sim_pass = next((r["iteration"] for r in recs if r.get("sim_pass")), None)
    halt = ((term or {}).get("formal_gate") or {}).get("halt_reason")
    reason = (term or {}).get("termination_reason")
    status = ("interrupted" if term is None else "solved" if term.get("solved")
              else "unresolved" if halt else "cap" if str(reason).startswith("hard_safety_cap")
              else "action_exhausted" if term.get("action_exhausted") else "other")
    return {"status": status, "termination_reason": reason, "halt_reason": halt,
            "candidates": len(recs), "solved_at": recs[-1]["iteration"] if status == "solved" else None,
            "first_icarus_pass_at": first_sim_pass,
            "gate_decisions": decisions, "formal_results": formal_results,
            "formal_rejections": decisions.get("formal_reject", 0), "notices": notices,
            "language_rejections": decisions.get("language_reject", 0),
            "language_constructs": sorted({v["construct"] for r in recs
                                           for v in (((r.get("formal_gate") or {}).get("language") or {})
                                                     .get("violations") or [])}),
            "compile_failures": sum(not r.get("compile_ok") and
                                    (r.get("formal_gate") or {}).get("decision") != "language_reject"
                                    for r in recs),
            "model_calls": len(calls), "tokens": sum(_call_tokens(c) for c in calls),
            "input_tokens": sum((c.get("input_tokens") or 0) for c in calls),
            "output_tokens": sum((c.get("output_tokens") or 0) for c in calls),
            "truncated_calls": sum(c.get("done_reason") == "length" for c in calls),
            "model_wall_s": round(sum(_call_wall(c) for c in calls), 3),
            "icarus_s": round(sum((r.get("compile_latency_s") or 0) + (r.get("sim_latency_s") or 0)
                                  for r in recs), 3),
            "formal_s": round(sum(((r.get("formal_gate") or {}).get("formal") or {}).get("elapsed_s") or 0
                                  for r in recs), 3)}


def adapter_manifest(lock: dict) -> dict:
    return {"contract": {"policy_id": CFG.policy["policy_id"],
                         "checker_contract_id": f"{lock['packager']}+{CFG.gate_contract}",
                         "cap": CFG.policy["hard_cap"], "success_definition": "icarus_and_formal"},
            "tasks": {tid: {"task_id": tid, "project_id": t["project_id"], "source": t["source"],
                            "formal_available_at_evaluation": t["formal_available_at_evaluation"]}
                      for tid, t in lock["tasks"].items()}}


def validate_adapter(seed_dirs: list, lock: dict, outcomes: dict) -> dict:
    """Build the dataset (no fitting) and check it against the trajectories."""
    import gbt_stopping as GB
    import stopping_dataset as SD
    data = SD.build(seed_dirs, adapter_manifest(lock))
    rows, problems = data["rows"], []
    names = set(GB.ARMS["history_sim_formal"])
    for r in rows:
        if r["label"] not in (0, 1, None) or (r["label"] is None) != bool(r["censor_reason"]):
            problems.append(f"{r['run_id']} state {r['state_index']}: label/censor mismatch")
        missing = names - set(r["features"])
        if missing:
            problems.append(f"{r['run_id']}: missing features {sorted(missing)}")
        bad = [k for k in names if isinstance(r["features"].get(k), float) and r["features"][k] != r["features"][k]]
        if bad:
            problems.append(f"{r['run_id']}: NaN features {bad}")
    by_run = {}
    for r in rows:
        by_run.setdefault(r["run_id"], []).append(r)
    for s in data["runs"]:
        o = outcomes.get(s["run_id"])
        if o is None:
            problems.append(f"{s['run_id']}: adapted but no outcome")
            continue
        labels = {r["label"] for r in by_run.get(s["run_id"], [])}
        if o["status"] == "solved" and labels - {1}:
            problems.append(f"{s['run_id']}: solved run has non-1 labels {labels}")
        if o["status"] != "solved" and 1 in labels:
            problems.append(f"{s['run_id']}: unsolved run has a label 1")
        if o["status"] == "unresolved" and labels - {None}:
            problems.append(f"{s['run_id']}: gate-halted run has labelled states")
        if s["cost"]["model_tokens"] != o["tokens"]:
            problems.append(f"{s['run_id']}: adapter tokens {s['cost']['model_tokens']} != {o['tokens']}")
    rejects = sum(o["formal_rejections"] for o in outcomes.values())
    if data["disagreement_counts"].get("icarus_pass_formal_counterexample", 0) != rejects:
        problems.append("adapter disagreement count differs from trajectory formal rejections")
    if len(data["runs"]) != len(outcomes):
        problems.append(f"adapter saw {len(data['runs'])} runs, trajectories {len(outcomes)}")
    censor = {}
    for r in rows:
        if r["censor_reason"]:
            censor[r["censor_reason"]] = censor.get(r["censor_reason"], 0) + 1
    return {"ok": not problems, "problems": problems, "rows": len(rows),
            "labelled": data["labelled_states"], "censored": data["censored_states"],
            "label_counts": {str(k): sum(r["label"] == k for r in rows) for k in (0, 1)},
            "censor_reasons": censor, "terminal_counts": data["terminal_counts"],
            "disagreement_counts": data["disagreement_counts"],
            "phase_counts": data.get("phase_counts"),
            "duplicate_state_groups": len(data.get("duplicate_state_groups") or []),
            "duplicate_groups_with_conflicting_labels":
                sum(g["conflicting_labels"] for g in data.get("duplicate_state_groups") or []),
            "independent": {"sources": len({r["source"] for r in rows}),
                            "projects": len({r["project_id"] for r in rows}),
                            "tasks_with_states": len({r["task_id"] for r in rows}),
                            "runs_with_states": len({r["run_id"] for r in rows}),
                            "runs_with_negative_states": len({r["run_id"] for r in rows if r["label"] == 0})},
            "note": "pipeline validation only; no model was fitted"}, data


def report(batch_root, *, lock_path=None, pkg_dir=None) -> dict:
    pkg_dir = pkg_dir or CFG.package_dir
    batch_root = pathlib.Path(batch_root)
    lock = load_lock(lock_path)
    pre = json.loads((batch_root / "preflight.json").read_text())
    rep = {"schema": BATCH_SCHEMA, "batch_root": str(batch_root), "preflight_passed": pre.get("passed"),
           "git_head": pre["checks"].get("git", {}).get("head"), "tools": pre["checks"].get("tools"),
           "batch": CFG.name, "gate_contract": CFG.gate_contract, "language_contract": CFG.language_contract,
           "ollama": pre["checks"].get("ollama"), "policy": CFG.policy, "runs": {}, "config_problems": [],
           "missing_runs": [], "errors": [], "identity_problems": [],
           "expected_commit": pre.get("expected_commit"), "model_digest": pre.get("expected_model_digest")}
    seed_dirs = []
    for seed in CFG.seeds:
        sd = batch_root / f"seed_{seed}"
        if not sd.is_dir():
            rep["missing_runs"] += [f"seed_{seed}/{t}" for t in CFG.tasks]
            continue
        seed_dirs.append(sd)
        cfg = json.loads((sd / "config.json").read_text())
        for k, v in _expected_config(seed, pkg_dir).items():
            if cfg.get(k) != v:
                rep["config_problems"].append(f"seed_{seed}: config {k}={cfg.get(k)!r}, expected {v!r}")
        if (cfg.get("success_gate") or {}).get("contract") != CFG.gate_contract:
            rep["config_problems"].append(f"seed_{seed}: gate contract is not {CFG.gate_contract}")
        summ = sd / "summary.json"
        for s in (json.loads(summ.read_text()) if summ.exists() else []):
            if s.get("error"):
                rep["errors"].append({"run": f"seed_{seed}/{s['problem_id']}", "error": s["error"]})
        for tid in CFG.tasks:
            traj = sd / tid / "trajectory.jsonl"
            if traj.exists():
                rep["runs"][f"seed_{seed}/{tid}"] = run_outcome(traj)
                rep["identity_problems"] += identity_problems(traj, tid, lock)
            else:
                rep["missing_runs"].append(f"seed_{seed}/{tid}")
    outs = rep["runs"].values()
    tot = lambda k: sum(o[k] for o in outs)                                  # noqa: E731
    rep["totals"] = {"runs_recorded": len(rep["runs"]), "runs_expected": len(CFG.tasks) * len(CFG.seeds),
                     "status": {s: sum(o["status"] == s for o in outs) for s in
                                ("solved", "cap", "action_exhausted", "unresolved", "interrupted", "other")},
                     "candidates": tot("candidates") if outs else 0,
                     "formal_rejections": tot("formal_rejections") if outs else 0,
                     "runs_with_formal_rejection": sum(o["formal_rejections"] > 0 for o in outs),
                     "language_rejections": tot("language_rejections") if outs else 0,
                     "runs_with_language_rejection": sum(o["language_rejections"] > 0 for o in outs),
                     "tokens": tot("tokens") if outs else 0,
                     "model_wall_s": round(tot("model_wall_s"), 1) if outs else 0,
                     "icarus_s": round(tot("icarus_s"), 2) if outs else 0,
                     "formal_s": round(tot("formal_s"), 2) if outs else 0,
                     "truncated_calls": tot("truncated_calls") if outs else 0}
    rep["unresolved_runs"] = {k: o["halt_reason"] for k, o in rep["runs"].items() if o["status"] == "unresolved"}
    try:
        rep["adapter"], data = validate_adapter(seed_dirs, lock, rep["runs"]) if seed_dirs else ({"ok": False, "problems": ["no runs"]}, None)
        if data is not None:
            _write_new(batch_root / "report" / "adapter_dataset.json", json.dumps(data, indent=1, allow_nan=False) + "\n")
    except Exception as e:
        rep["adapter"] = {"ok": False, "problems": [f"{type(e).__name__}: {e}"]}
    rep["pipeline_ok"] = bool(rep["preflight_passed"] and not rep["missing_runs"] and not rep["errors"]
                              and not rep["identity_problems"]
                              and not rep["config_problems"] and rep["adapter"]["ok"]
                              and rep["totals"]["status"]["interrupted"] == 0)
    rep["scope"] = CFG.scope
    _write_new(batch_root / "report" / "report.json", _dump(rep))
    _write_new(batch_root / "report" / "report.md", render_md(rep))
    return rep


def render_md(rep: dict) -> str:
    L = [f"# {rep.get('batch', 'pilot_batch_a')} report", "", f"`{rep['batch_root']}` · git `{(rep['git_head'] or '')[:12]}` · "
         f"pipeline ok: **{rep['pipeline_ok']}**", "", rep["scope"], "",
         "| Run | Status | Cands | Solved at | 1st Icarus pass | Language rejects | Formal rejects | Tokens | Icarus s | Formal s | Model s |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, o in sorted(rep["runs"].items()):
        L.append(f"| {k} | {o['status']}{' (' + o['halt_reason'] + ')' if o['halt_reason'] else ''} | "
                 f"{o['candidates']} | {o['solved_at'] or '-'} | {o['first_icarus_pass_at'] or '-'} | "
                 f"{o.get('language_rejections', 0)}{' ' + ','.join(o.get('language_constructs') or []) if o.get('language_constructs') else ''} | "
                 f"{o['formal_rejections']} | {o['tokens']:,} | {o['icarus_s']} | {o['formal_s']} | {o['model_wall_s']} |")
    t = rep["totals"]
    L += ["", f"**Totals:** {t['runs_recorded']}/{t['runs_expected']} runs; status {t['status']}; "
          f"{t['candidates']} candidates; {t.get('language_rejections', 0)} language rejections "
          f"(pilot restriction, not functional failures) in {t.get('runs_with_language_rejection', 0)} runs; "
          f"{t['formal_rejections']} formal rejections in "
          f"{t['runs_with_formal_rejection']} runs; {t['tokens']:,} tokens; model {t['model_wall_s']} s; "
          f"Icarus {t['icarus_s']} s; Yosys {t['formal_s']} s; truncated calls {t['truncated_calls']}.", "",
          f"**Unresolved (gate halts):** {rep['unresolved_runs'] or 'none'}  ",
          f"**Missing runs:** {rep['missing_runs'] or 'none'}  ",
          f"**Errors:** {rep['errors'] or 'none'}  ",
          f"**Task identity problems:** {rep['identity_problems'] or 'none'}  ",
          f"**Config problems:** {rep['config_problems'] or 'none'}", "",
          "## Dataset adapter (no fitting)", "", "```", json.dumps(rep["adapter"], indent=1), "```", ""]
    return "\n".join(L)


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--batch", choices=sorted(BATCHES), default="pilot_batch_a",
                    help="which batch (default pilot_batch_a, the batch that ran as pilot-a-r1)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lock")
    sub.add_parser("bundle")
    sub.add_parser("unbundle")
    p = sub.add_parser("preflight")
    p.add_argument("--batch-root", type=pathlib.Path, required=True)
    p.add_argument("--expected-commit", required=True)
    p.add_argument("--expect-model-digest", required=True)
    p = sub.add_parser("run")
    p.add_argument("--batch-root", type=pathlib.Path, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--expected-commit", required=True)
    p = sub.add_parser("report")
    p.add_argument("--batch-root", type=pathlib.Path, required=True)
    a = ap.parse_args(argv)
    use(a.batch)

    if a.cmd == "lock":
        lock = make_lock()
        text = _dump(lock)
        if CFG.lock_path.exists() and CFG.lock_path.read_text() != text:
            raise BatchError(f"{CFG.lock_path} exists with different content; a new batch needs a new lock")
        CFG.lock_path.write_text(text)
        print(f"lock written: {CFG.lock_path} (bundle sha256 {lock['bundle']['sha256']})")
    elif a.cmd == "bundle":
        lock = load_lock()
        check_inputs(lock)
        data = bundle_bytes(input_files())
        if sha256_bytes(data) != lock["bundle"]["sha256"]:
            raise BatchError("bundle differs from the lock")
        bp = CFG.bundle_path
        if bp.exists() and bp.read_bytes() != data:
            raise BatchError(f"{bp} exists with different content")
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_bytes(data)
        print(f"{bp}  sha256 {sha256_bytes(data)}  ({len(lock['inputs'])} files)")
    elif a.cmd == "unbundle":
        print(json.dumps(unbundle(), indent=1))
    elif a.cmd == "preflight":
        rep = preflight(a.batch_root, expected_commit=a.expected_commit, expect_digest=a.expect_model_digest)
        print(json.dumps({"passed": rep["passed"], "problems": rep["problems"],
                          "tools": rep["checks"].get("tools"), "ollama": rep["checks"].get("ollama")}, indent=1))
        return 0 if rep["passed"] else 2
    elif a.cmd == "run":
        return run_seed(a.batch_root, a.seed, expected_commit=a.expected_commit)
    elif a.cmd == "report":
        rep = report(a.batch_root)
        print((a.batch_root / "report" / "report.md").read_text())
        return 0 if rep["pipeline_ok"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
