"""Validate one packaged task with the real tools, then run it through the real gated loop
with a scripted model. Needs Icarus and Yosys; makes NO model call.

1. Package integrity: every file hash matches the manifest; a rebuild is byte-identical.
2. Reference against itself: passes its own pinned testbench through the ACE verifier
   (`compile_and_simulate`), with no X/Z on any reference output; the gate preflight
   (Yosys reference vs itself) is EQUIVALENT.
3. Known candidates from the spec (written before any result was seen): for each, the
   pinned sampled test (the real ACE verifier), the formal gate, and an exhaustive Icarus
   comparison where the input space allows (the exact share of inputs exposing the bug and
   the implied chance that the pinned random vectors miss it). Coverage is REPORTED; the
   test settings are never changed to suit these candidates.
4. Scripted gated run: `run_ace_loop.run_problem` with the package's own files, the real
   verifier and the real formal gate, and a scripted model producing
   (a) a known-wrong candidate, (b) a candidate wrong on exactly ONE input that the pinned
   vectors do not contain (constructed from the pinned vector set, so the sampled test
   passes it and the formal gate must reject it), (c) a correct candidate. When the pinned
   test covers every input, (b) cannot exist and the script is (a), (c).
   The trajectory is then fed to the dataset adapter and the labels/features checked.

Exit status 0 only if every check passed. Outputs go to an immutable work directory.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diff_sim as DS                                    # noqa: E402
import formal_gate as FG                                 # noqa: E402
import stopping_dataset as SD                            # noqa: E402
import task_packager as TP                               # noqa: E402
from verilog_pipeline import IVERILOG, compile_and_simulate  # noqa: E402

EXHAUSTIVE_LIMIT_BITS = DS.MAX_EXHAUSTIVE_INPUT_BITS
REFLECTION_JSON = json.dumps({"failure_category": "functional", "observed_problem": "wrong output",
                              "root_cause": "scripted", "recommended_change": "scripted",
                              "confidence": 0.5})
TELEM = {"call_type": "scripted", "input_tokens": 100, "output_tokens": 50, "total_duration_ns": 0,
         "eval_duration_ns": 0, "wall_latency_s": 0.0, "done_reason": "stop"}


def _bench(cand: pathlib.Path, ref: pathlib.Path, tb_text: str, workdir: pathlib.Path, n: int,
           iface: DS.Interface, timeout_s: float = 300) -> dict:
    """Compile cand + tb + ref with the ACE verifier's own iverilog flags; parse diff-sim lines."""
    workdir.mkdir(parents=True, exist_ok=True)
    tb = workdir / "tb.sv"
    tb.write_text(tb_text)
    out = workdir / "sim.vvp"
    t0 = time.monotonic()
    c = subprocess.run(IVERILOG + ["-o", str(out), str(cand), str(tb), str(ref)],
                       capture_output=True, text=True)
    if c.returncode != 0:
        return {"ok": False, "error": c.stderr[-500:]}
    r = subprocess.run(["vvp", "-n", str(out)], capture_output=True, text=True, timeout=timeout_s)
    try:
        parsed = DS.parse_output(r.stdout, iface, n)
    except DS.SimUnknown as e:
        return {"ok": False, "error": e.detail}
    parsed.update(ok=True, seconds=round(time.monotonic() - t0, 3))
    return parsed


def exhaustive(cand, ref, iface, workdir) -> dict:
    vecs = DS.exhaustive_vectors(iface)
    vfile = (workdir / "all_vectors.mem").resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    vfile.write_text("\n".join(vecs) + "\n")
    tb = DS.build_testbench(iface, "RefModule", "TopModule", len(vecs), vec_file=str(vfile), module_name="tb")
    r = _bench(cand, ref, tb, workdir, len(vecs), iface)
    if r.get("ok"):
        r["distinguishing_share"] = r["mismatched_samples"] / len(vecs)
    return r


def rare_candidate(spec: dict, pinned: list) -> tuple:
    """A candidate equal to the correct one (P1) except on ONE input absent from the pinned
    vectors, where output bit 0 is flipped. Returns (code, the input vector)."""
    iface = TP.interface_of(spec)
    pinned_set, w = set(pinned), iface.input_bits
    target = next((format(i, f"0{w}b") for i in range(1 << w) if format(i, f"0{w}b") not in pinned_set), None)
    if target is None:
        raise TP.PackageError("the pinned vectors cover every input; no off-test input exists")
    correct = next(c for c in spec["validation_candidates"] if c["expect"] == "correct")["code"]
    outs = iface.outputs
    o = outs[0]
    cat = "{" + ", ".join(p.name for p in iface.inputs) + "}"
    code = correct.replace("module TopModule(", "module TopModule__base(", 1)
    ports = ", ".join(f".{p.name}({p.name})" for p in iface.inputs)
    outconn = ", ".join(f".{p.name}({p.name}_b)" for p in outs)
    wires = "\n".join(f"  wire [{p.width - 1}:0] {p.name}_b;" for p in outs)
    assigns = "\n".join(
        f"  assign {p.name} = {p.name}_b ^ (({cat} == {w}'b{target}) ? {p.width}'d1 : {p.width}'d0);"
        if p is o else f"  assign {p.name} = {p.name}_b;" for p in outs)
    top = (f"module TopModule({TP._ports_decl(iface)});\n{wires}\n"
           f"  TopModule__base base ({ports}, {outconn});\n{assigns}\nendmodule\n")
    return top + "\n" + code, target


def _stage_error(e: Exception) -> dict:
    """A validation stage that raised: recorded as a failed check with the error, so the report
    is always written and says which stage failed and why (D-103)."""
    return {"ok": False, "error": f"{type(e).__name__}: {e}"[:2000]}


def validate(spec_path, pkg_dir, work_root=None) -> dict:
    spec = TP.load_spec(spec_path)
    tid = spec["task_id"]
    pkg_dir = pathlib.Path(pkg_dir)
    run_tag = time.strftime("%Y%m%dT%H%M%S")
    work = pathlib.Path(work_root or (TP.ROOT / "external_sources" / "task_validation" / f"{tid}_{run_tag}"))
    if work.exists():
        raise TP.PackageError(f"{work} exists; validation outputs are never overwritten")
    work.mkdir(parents=True)
    rep = {"task_id": tid, "work_dir": str(work), "checks": {}}
    ck = rep["checks"]

    # 1. integrity + determinism
    try:
        m = TP.verify(pkg_dir, tid)
        rebuilt = TP.build(spec_path, work / "rebuild", version=m["package_version"])
        ck["integrity"] = {"hashes_match": True, "rebuild_identical": rebuilt["files"] == m["files"]}
        rep["package"] = {"files": m["files"], "test": m["test"]}
        iface = TP.interface_of(spec)
        ref = pkg_dir / f"{tid}_ref.sv"
        test = pkg_dir / f"{tid}_test.sv"
        gate = FG.FormalGate(FG.TaskGateSpec.load(pkg_dir / f"{tid}_gate.json", ref))
    except Exception as e:                       # D-103: nothing else can run; say so in the report
        ck["integrity"] = _stage_error(e)
        rep["summary"] = {"integrity": False, "stage_errors": ["integrity"], "all_checks_passed": False}
        return rep

    # 2. reference against itself
    try:
        self_cand = gate.candidate_form_reference(work / "self")
        v = compile_and_simulate(self_cand, test, ref, work / "self" / "sim")
        xline = DS.parse_output(v.get("sim_output") or "", iface, m["test"]["vectors"]) if v.get("sim_output") else None
        ck["reference_self"] = {"icarus_passed": v["passed"], "mismatches": v["mismatches"],
                                "samples": v["mismatch_total"],
                                "x_ref_samples": xline["x_ref_samples"] if xline else None,
                                "compile_ok": v.get("compile_ok"),
                                "compile_output": None if v.get("compile_ok") else (v.get("compile_output") or "")[-800:],
                                "ok": bool(v["passed"] and xline and xline["x_ref_samples"] == 0)}
    except Exception as e:                       # D-103: recorded, never a crash before the report
        ck["reference_self"] = _stage_error(e)
    try:
        pre = gate.preflight(work / "preflight")
        ck["gate_preflight"] = {"ok": True, **pre}
    except FG.GateError as e:
        ck["gate_preflight"] = {"ok": False, "error": str(e)}

    # 3. known candidates
    rows = []
    for c in spec["validation_candidates"]:
      try:
        d = work / "candidates" / c["id"]
        d.mkdir(parents=True)
        cand = d / "candidate.v"
        cand.write_text(c["code"])
        t0 = time.monotonic()
        sv = compile_and_simulate(cand, test, ref, d / "sim")
        sim_s = round(time.monotonic() - t0, 3)
        f = gate.check(cand, d / "formal")
        ex = exhaustive(cand, ref, iface, d / "exhaustive") if iface.input_bits <= EXHAUSTIVE_LIMIT_BITS else None
        share = ex.get("distinguishing_share") if ex and ex.get("ok") else None
        n = m["test"]["vectors"]
        miss_p = ((1 - share) ** n) if (share is not None and m["test"]["mode"] == "uniform_random") else None
        fclass = FG.classify_formal(f)
        want_wrong = c["expect"] == "wrong"
        lang = [v.to_dict() for v in gate.language_violations(c["code"])]
        ok = (fclass == (FG.F_COUNTEREXAMPLE if want_wrong else FG.F_EQUIVALENT)
              and (ex is None or (ex.get("ok") and (share > 0) == want_wrong))
              and (want_wrong or sv["passed"])
              # under a language contract the correct candidate must itself be permitted
              and (want_wrong or not lang)
              # an exhaustive pinned test must never pass a wrong candidate
              and not (want_wrong and sv["passed"] and m["test"]["mode"] == "every_input"))
        rows.append({"id": c["id"], "expect": c["expect"], "kind": c["kind"],
                     "sampled_icarus_passed": sv["passed"], "sampled_mismatches": sv["mismatches"],
                     "sampled_samples": sv["mismatch_total"], "sampled_seconds": sim_s,
                     "formal": f.get("result"), "formal_class": fclass, "formal_reason": f.get("reason"),
                     "formal_seconds": f.get("elapsed_s"),
                     "exhaustive_distinguishing_share": share,
                     "exhaustive_seconds": ex.get("seconds") if ex else None,
                     "implied_miss_probability_pinned_random": miss_p,
                     "sampled_missed_a_wrong_candidate": want_wrong and sv["passed"],
                     "language_violations": lang,
                     "ok": bool(ok)})
      except Exception as e:                     # D-103
        rows.append({"id": c["id"], "expect": c["expect"], "kind": c.get("kind"),
                     "sampled_missed_a_wrong_candidate": False, **_stage_error(e)})
    ck["candidates"] = rows

    # 4. scripted gated run through the real loop + adapter
    try:
        # Preserve the established scripted path unless its first wrong control
        # demonstrably passes the sampled test (a legitimate formal-only bug).
        first_wrong = next(c for c in spec["validation_candidates"] if c["expect"] == "wrong")
        measured = next((r for r in rows if r["id"] == first_wrong["id"]), {})
        if measured.get("sampled_icarus_passed") is True:
            wrong_control = sampled_wrong_control(spec, rows)
            ck["scripted_gated_run"] = scripted_gated_run(
                spec, pkg_dir, work / "scripted", wrong_code=wrong_control["code"])
            ck["scripted_gated_run"]["ordinary_failure_control"] = wrong_control["id"]
        else:
            ck["scripted_gated_run"] = scripted_gated_run(spec, pkg_dir, work / "scripted")
    except Exception as e:                       # D-103
        ck["scripted_gated_run"] = _stage_error(e)

    rep["summary"] = {
        "integrity": ck["integrity"]["rebuild_identical"],
        "reference_self": ck["reference_self"]["ok"],
        "gate_preflight": ck["gate_preflight"]["ok"],
        "candidates_ok": f"{sum(r['ok'] for r in rows)}/{len(rows)}",
        "sampled_test_missed": [r["id"] for r in rows if r["sampled_missed_a_wrong_candidate"]],
        "scripted_gated_run": ck["scripted_gated_run"]["ok"],
    }
    rep["summary"]["stage_errors"] = sorted(
        [k for k in ("reference_self", "gate_preflight", "scripted_gated_run") if ck[k].get("error")]
        + [f"candidate {r['id']}" for r in rows if r.get("error")])
    rep["summary"]["all_checks_passed"] = bool(
        rep["summary"]["integrity"] and rep["summary"]["reference_self"] and rep["summary"]["gate_preflight"]
        and all(r["ok"] for r in rows) and ck["scripted_gated_run"]["ok"])
    return rep


def sampled_wrong_control(spec: dict, rows: list) -> dict:
    """Choose a frozen wrong control with a measured, functional sampled-test failure."""
    caught = {r["id"] for r in rows
              if r.get("expect") == "wrong" and r.get("formal_class") == FG.F_COUNTEREXAMPLE
              and r.get("sampled_icarus_passed") is False
              and (r.get("sampled_mismatches") or 0) > 0}
    for control in spec["validation_candidates"]:
        if control["expect"] == "wrong" and control["id"] in caught:
            return control
    raise TP.PackageError("No frozen wrong control has a measured functional failure on the sampled test")


def scripted_gated_run(spec: dict, pkg_dir: pathlib.Path, work: pathlib.Path, *,
                       compile_fn=None, checker=None, wrong_code=None) -> dict:
    """Real loop, real verifier and gate (unless replaced for offline tests), scripted model."""
    import run_ace_loop as loop
    from ace import termination as T
    from ace.coordinator import Coordinator, LadderPolicy

    tid = spec["task_id"]
    m = json.loads((pkg_dir / f"{tid}_package.json").read_text())
    vectors, _, _ = TP.test_vectors(spec, m.get("package_version", "v2"))
    if DS.vectors_sha256(vectors) != m["test"]["vectors_sha256"]:
        raise TP.PackageError("regenerated vectors differ from the package")
    wrong = wrong_code if wrong_code is not None else next(c for c in spec["validation_candidates"] if c["expect"] == "wrong")["code"]
    correct = next(c for c in spec["validation_candidates"] if c["expect"] == "correct")["code"]
    # If the pinned test already covers every input, no candidate can pass Icarus and fail Yosys,
    # so the formal-reject step cannot occur; the run is then fail -> accept.
    reject_possible = m["test"]["mode"] != "every_input"
    if reject_possible:
        rare, target = rare_candidate(spec, vectors)
        script = [wrong, rare, correct]
    else:
        target = None
        script = [wrong, correct]
    # Package v3 (formal_gate/v2): the run starts with a scripted candidate that violates the
    # pilot language contract (an `initial` block added to the correct design). It must be
    # language-rejected without simulation or proof, consume one attempt, and not be progress.
    language = bool(m.get("language_contract"))
    if language:
        script = [correct.replace("endmodule", "  initial begin end\nendmodule", 1)] + script
    gens = list(script)

    def fake_gen(prompt, temperature, **kw):
        return gens.pop(0), dict(TELEM)

    def fake_reflect(prompt, temperature, **kw):
        return REFLECTION_JSON, dict(TELEM)

    spec_gate = FG.TaskGateSpec.load(pkg_dir / f"{tid}_gate.json", pkg_dir / f"{tid}_ref.sv")
    gate = FG.FormalGate(spec_gate, **({"checker": checker} if checker else {}))

    def factory(ctx):
        return Coordinator(ctx, termination=T.FixedBudget(20), action_policy=LadderPolicy(), hard_cap=20)

    run_dir = work / "run"
    patches = [patch("ace.actions.ask_model", side_effect=fake_gen),
               patch("run_escalation_loop.ask_model", side_effect=fake_gen),
               patch("ace.reflector.ask_model", side_effect=fake_reflect)]
    if compile_fn is not None:
        patches.append(patch.object(loop, "compile_and_simulate", side_effect=compile_fn))
    for p in patches:
        p.start()
    try:
        summary = loop.run_problem(tid, run_dir=run_dir, run_id="scripted", seed=0, temperature=0.0,
                                   coordinator_factory=factory, success_gate=gate, problems_dir=pkg_dir)
    finally:
        for p in patches:
            p.stop()
    from ace import trajectory
    traj = run_dir / tid / "trajectory.jsonl"
    recs, term = trajectory.iterations(traj), trajectory.terminal(traj)
    decisions = [r["formal_gate"]["decision"] for r in recs]
    manifest = {"contract": {"policy_id": "baseline-v1-ladder/give-up-off/formal-gate",
                             "checker_contract_id": f"{m['packager']}+{FG.contract_for(spec_gate)}",
                             "cap": 20, "success_definition": SD.SUCCESS_GATED},
                "tasks": {tid: {"task_id": tid, "project_id": m["provenance"]["project"],
                                "source": m["provenance"]["source"],
                                "formal_available_at_evaluation": m["formal_available_at_evaluation"]}}}
    data = SD.build([run_dir], manifest)
    rows = data["rows"]
    f = [r["features"] for r in rows]
    lang_expect = {}
    if language:
        r0, f0 = recs[0], f[0] if f else {}
        lang_expect = {
            "language_reject_first": r0["formal_gate"]["decision"] == FG.LANGUAGE_REJECT,
            "language_not_simulated": r0["compile_ok"] is False and r0["sim_ran"] is False
                                      and r0["formal_gate"]["formal"] is None,
            "language_violation_recorded": [v["construct"] for v in
                                            r0["formal_gate"]["language"]["violations"]] == ["initial"],
            "language_notice_shown": r0["verifier_output_bounded"].startswith("LANGUAGE CHECK"),
            "language_not_progress": r0["context_after"]["improvement_from_best"] == "LANGUAGE_REJECT",
            "language_features": (f0.get("language_reject_last"), f0.get("language_rejects_so_far")) == (1, 1),
            "language_label_from_later_success": rows[0]["label"] == 1,
            "gate_contract_v2": all(r["formal_gate"]["contract"] == FG.contract_for(spec_gate) for r in recs),
        }
        recs, f, rows_tail = recs[1:], f[1:], rows[1:]
        decisions = decisions[1:]
    else:
        rows_tail = rows
    if not reject_possible:
        expect = {
            "terminal": term["termination_reason"] == "verifier_pass" and summary["solved"],
            "decisions": decisions == [FG.CONTINUE_FAIL, FG.ACCEPT],
            "sim_pass_per_candidate": [r["sim_pass"] for r in recs] == [False, True],
            "no_notice": [r["formal_gate"]["notice_applied"] for r in recs] == [False, False],
            "labels": [r["label"] for r in rows_tail] == [1],
            "features_state1": len(f) == 1 and f[0]["sim_pass_last"] == 0 and f[0]["formal_reject_last"] == 0
                               and (f[0]["sim_mismatch_fraction"] or 0) > 0,
            "diagnostic": [r["diagnostic_icarus_pass_later"] for r in rows_tail] == [1],
            "no_disagreement": not data["disagreement_counts"],
        }
    else:
        expect = {
        "terminal": term["termination_reason"] == "verifier_pass" and summary["solved"],
        "decisions": decisions == [FG.CONTINUE_FAIL, FG.FORMAL_REJECT, FG.ACCEPT],
        "sim_pass_per_candidate": [r["sim_pass"] for r in recs] == [False, True, True],
        "notice_on_reject_only": [r["formal_gate"]["notice_applied"] for r in recs] == [False, True, False],
        "labels": [r["label"] for r in rows_tail] == [1, 1],
        "features_state2": len(f) == 2 and (f[1]["sim_pass_last"], f[1]["formal_reject_last"],
                                            f[1]["formal_rejects_so_far"]) == (1, 1, 1),
        "features_state1": len(f) == 2 and f[0]["sim_pass_last"] == 0 and (f[0]["sim_mismatch_fraction"] or 0) > 0,
        "reject_not_progress": recs[1]["context_after"]["improvement_from_best"] == "FORMAL_REJECT",
        "diagnostic": [r["diagnostic_icarus_pass_later"] for r in rows_tail] == [1, 1],
        "disagreement_reported": data["disagreement_counts"] == {"icarus_pass_formal_counterexample": 1},
    }
    expect.update(lang_expect)
    return {"ok": all(expect.values()), "expectations": expect, "rare_input": target,
            "language_reject_step": "exercised" if language else "no language contract",
            "formal_reject_step": "exercised" if reject_possible else
            "not possible: the pinned test covers every input",
            "decisions": decisions, "labels": [r["label"] for r in rows],
            "features": f, "run_dir": str(run_dir),
            "formal_seconds": [r["formal_gate"]["formal"]["elapsed_s"] if r["formal_gate"]["formal"] else None
                               for r in recs],
            "icarus_seconds": [round((r.get("compile_latency_s") or 0) + (r.get("sim_latency_s") or 0), 4)
                               for r in recs]}
