"""Mac rehearsal of the C1 preflight with REAL Icarus/Yosys and scripted model responses (no Ollama, no model call).

  python3 deploy/late_recovery_c1/rehearse_real_tools.py <new-output-folder>      (from the launch checkout root)

Runs, for both C1 sub-batches, every preflight step that does not need NSCC: schedule check, locked inputs, package
rebuild from tracked specs, prompt reviews, the language-construct probe against the frozen verdicts, and the full
real-tool package validation (scripted correct/wrong candidates driven through the real loop, Icarus and Yosys).
Environment differences that only NSCC can satisfy (Python 3.11, Ollama 0.33.1, model digest, git pin) are recorded,
not hidden. Writes rehearsal.json; never touches results/ or the transfer inputs."""
import json
import pathlib
import platform
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
import late_recovery_c as LRC              # noqa: E402
import pilot_batch as PB                   # noqa: E402

DIGEST = "dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364"


def main(out):
    out = pathlib.Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    rep = {"platform": platform.platform(), "python": platform.python_version(), "tools": PB.tool_versions(),
           "schedule": LRC.check_schedule(found=LRC.recorded_seeds(tasks=set(LRC.load_schedule()["tasks"]))),
           "sub_batches": {}}
    fake_ollama = {"ollama": "not-run-on-mac", "model": PB.MODEL, "model_present": False, "model_digest": None}
    rep["environment_differences_expected_on_mac"] = PB.check_environment(
        rep["tools"] | {"python": rep["python"]}, fake_ollama, PB.harness_settings(), expect_digest=DIGEST)
    import package_validation as PV
    for sub in ("late_recovery_c1_s1", "late_recovery_c1_s3"):
        cfg = PB.use(sub)
        lock = PB.load_lock()
        r = {"seed": list(cfg.seeds), "tasks": list(cfg.tasks), "lock_sha256": PB.sha256_file(cfg.lock_path)}
        r["inputs"] = PB.check_inputs(lock)
        r["rebuild"] = PB.check_rebuild(lock, out / sub / "rebuild")
        r["reviews"] = PB.check_reviews(lock)
        r["language_probe"] = PB.check_language_probe()
        r["package_validation"], r["validation_seconds"] = {}, {}
        for tid in cfg.tasks:
            t0 = time.perf_counter()
            v = PV.validate(PB.HERE / "task_specs" / f"{tid}.json", cfg.package_dir, out / sub / f"validate_{tid}")
            r["validation_seconds"][tid] = round(time.perf_counter() - t0, 2)
            r["package_validation"][tid] = v["summary"]
        r["all_real_tool_checks_passed"] = all(s["all_checks_passed"] for s in r["package_validation"].values())
        rep["sub_batches"][sub] = r
    PB.use("pilot_batch_a")
    rep["passed"] = all(r["all_real_tool_checks_passed"] for r in rep["sub_batches"].values())
    (out / "rehearsal.json").write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"passed": rep["passed"], "tools": rep["tools"],
                      "expected_mac_differences": rep["environment_differences_expected_on_mac"],
                      "validation_seconds": {s: r["validation_seconds"] for s, r in rep["sub_batches"].items()}}, indent=1))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
