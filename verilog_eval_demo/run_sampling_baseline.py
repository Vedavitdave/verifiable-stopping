"""Baseline for STEP-TYPE #1: sampling (best-of-N).

Idea: with sampling, a "step" = one more independent attempt at the problem.
For each VerilogEval problem we draw N candidate solutions at nonzero temperature
(so they differ), verify each with iverilog, and record which pass. Then we report
the pass@k curve -- how the solve rate grows as more attempts are allowed. That
curve, plus "stop on first pass", is the sampling BASELINE the value model must beat.

Outputs:
  results/sampling_raw.json        per-problem pass/fail of every sample (trajectory data)
  results/sampling_pass_at_k.png   the pass@k curve (if matplotlib is installed)

Run (model + iverilog must be set up):
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_sampling_baseline.py

Tunables below: N_SAMPLES, TEMPERATURE. ~30 problems x 5 samples takes ~15-20 min
on an M-series laptop; drop N_SAMPLES to 3 for a quicker first run.
"""
import json
import math
import re
import subprocess
import urllib.request
import pathlib
import statistics

MODEL = "qwen2.5-coder:7b"
N_SAMPLES = 5
TEMPERATURE = 0.8

HERE = pathlib.Path(__file__).resolve().parent
PROB_DIR = HERE / "problems"
RESULTS = HERE.parent / "results"
IVERILOG = ["iverilog", "-Wall", "-Winfloop", "-Wno-timescale", "-g2012", "-s", "tb"]


def ask_model(prompt: str, temperature: float) -> str:
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False,
        "options": {"temperature": temperature},
    }).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/generate", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["response"]


def extract_verilog(text: str) -> str:
    fence = re.search(r"```(?:systemverilog|verilog)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    code = fence.group(1) if fence else text
    top = re.search(r"(module\s+TopModule\b.*endmodule)", code, re.DOTALL)
    if top:
        return top.group(1).strip()
    anym = re.search(r"(module\b.*endmodule)", code, re.DOTALL)
    return (anym.group(1) if anym else code).strip()


def verify(name: str, code: str, tag: int) -> bool:
    cand = PROB_DIR / f"{name}_s{tag}.sv"
    cand.write_text(code + "\n")
    sim = PROB_DIR / f"{name}_s{tag}_sim"
    build = subprocess.run(
        IVERILOG + ["-o", str(sim), str(cand),
                    str(PROB_DIR / f"{name}_test.sv"), str(PROB_DIR / f"{name}_ref.sv")],
        capture_output=True, text=True,
    )
    if build.returncode != 0:
        return False
    try:
        out = subprocess.run(["vvp", str(sim)], capture_output=True, text=True, timeout=40).stdout
    except subprocess.TimeoutExpired:
        return False
    m = re.search(r"Mismatches:\s*(\d+)\s+in", out)
    return bool(m) and int(m.group(1)) == 0 and "TIMEOUT" not in out


def pass_at_k(n: int, c: int, k: int) -> float:
    """Unbiased pass@k estimator (Codex/HumanEval): given c of n samples pass,
    probability that at least one of k randomly drawn samples passes."""
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def main():
    RESULTS.mkdir(exist_ok=True)
    names = sorted(f.name[: -len("_prompt.txt")] for f in PROB_DIR.glob("*_prompt.txt"))
    print(f"Sampling {N_SAMPLES}/problem @ temp {TEMPERATURE} | {len(names)} problems | {MODEL}\n")

    raw = {}
    for n in names:
        prompt = (PROB_DIR / f"{n}_prompt.txt").read_text() + \
                 "\n\nReply with ONLY the SystemVerilog code for module TopModule."
        results = [verify(n, extract_verilog(ask_model(prompt, TEMPERATURE)), i)
                   for i in range(N_SAMPLES)]
        c = sum(results)
        first = next((i + 1 for i, r in enumerate(results) if r), None)
        raw[n] = {"results": results, "num_pass": c, "first_pass": first}
        bar = "".join("P" if r else "." for r in results)
        print(f"  {n:26} [{bar}]  {c}/{N_SAMPLES}" + (f"  first@{first}" if first else ""))

    print("\npass@k (unbiased, averaged over problems):")
    for k in range(1, N_SAMPLES + 1):
        pk = statistics.mean(pass_at_k(N_SAMPLES, raw[n]["num_pass"], k) for n in names)
        print(f"  pass@{k} = {pk:.1%}")

    solved = [n for n in names if raw[n]["num_pass"] > 0]
    if solved:
        avg_first = statistics.mean(raw[n]["first_pass"] for n in solved)
        print(f"\nsolve rate within {N_SAMPLES}: {len(solved)}/{len(names)} = {len(solved)/len(names):.1%}")
        print(f"avg samples to first pass (solved only): {avg_first:.2f}  <- cost of 'stop on first pass'")

    (RESULTS / "sampling_raw.json").write_text(json.dumps(raw, indent=2))
    print(f"\nsaved {RESULTS / 'sampling_raw.json'}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ks = list(range(1, N_SAMPLES + 1))
        ys = [statistics.mean(pass_at_k(N_SAMPLES, raw[n]["num_pass"], k) for n in names) * 100 for k in ks]
        plt.figure(figsize=(6, 4))
        plt.plot(ks, ys, "-o", color="#1baf7a")
        plt.xlabel("k  (attempts allowed)")
        plt.ylabel("pass@k  (%)")
        plt.title("Sampling baseline: pass@k vs attempts")
        plt.grid(True, color="#e1e0d9")
        plt.tight_layout()
        plt.savefig(RESULTS / "sampling_pass_at_k.png", dpi=130)
        print(f"saved {RESULTS / 'sampling_pass_at_k.png'}")
    except ImportError:
        print("(matplotlib not installed -> skipped plot; run `pip3 install matplotlib` to enable)")


if __name__ == "__main__":
    main()
