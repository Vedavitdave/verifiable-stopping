"""Baseline for STEP-TYPE #2: revision rounds.

Idea: with revision, a "step" = one more write -> verify -> revise cycle on the
SAME problem. For each VerilogEval problem the model writes an initial candidate;
if iverilog fails it (compile error or Mismatches > 0), we feed the failing
output back to the model as feedback and ask it to fix its own code, up to
ROUNDS revision attempts. We record pass/fail at every round (trajectory data)
and report the cumulative pass-rate as a function of rounds allowed -- that
curve is the revision BASELINE the value model must beat.

Outputs:
  results/revision_raw.json         per-problem, per-round pass/fail (trajectory data)
  results/revision_pass_vs_round.png  cumulative pass-rate vs rounds allowed (if matplotlib)

Run (model + iverilog must be set up):
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_revision_baseline.py
"""
import json
import re
import subprocess
import urllib.request
import pathlib
import statistics

MODEL = "qwen2.5-coder:7b"
ROUNDS = 4  # max revision attempts after the initial (round 0) generation
TEMPERATURE = 0.0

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


def verify(name: str, code: str, round_idx: int) -> tuple[bool, str]:
    """Compile + simulate one round's candidate. Returns (passed, feedback_text)."""
    cand = PROB_DIR / f"{name}_r{round_idx}.sv"
    cand.write_text(code + "\n")
    sim = PROB_DIR / f"{name}_r{round_idx}_sim"
    build = subprocess.run(
        IVERILOG + ["-o", str(sim), str(cand),
                    str(PROB_DIR / f"{name}_test.sv"), str(PROB_DIR / f"{name}_ref.sv")],
        capture_output=True, text=True,
    )
    if build.returncode != 0:
        err = build.stderr.strip() or "(no compiler message)"
        return False, f"COMPILE ERROR:\n{err}"
    try:
        out = subprocess.run(["vvp", str(sim)], capture_output=True, text=True, timeout=40).stdout
    except subprocess.TimeoutExpired:
        return False, "SIMULATION TIMEOUT"
    m = re.search(r"Mismatches:\s*(\d+)\s+in\s+(\d+)", out)
    if m and int(m.group(1)) == 0 and "TIMEOUT" not in out:
        return True, ""
    return False, f"SIMULATION OUTPUT:\n{out.strip()[:2000]}"


def run_problem(name: str, base_prompt: str, rounds: int) -> list[dict]:
    instruction = "\n\nReply with ONLY the SystemVerilog code for module TopModule."
    prompt = base_prompt + instruction
    trajectory = []
    for round_idx in range(rounds + 1):  # round 0 = initial generation, 1..rounds = revisions
        code = extract_verilog(ask_model(prompt, TEMPERATURE))
        passed, feedback = verify(name, code, round_idx)
        trajectory.append({"round": round_idx, "pass": passed})
        if passed or round_idx == rounds:
            break
        prompt = (
            base_prompt
            + "\n\nHere is your previous attempt at module TopModule:\n\n"
            + f"```systemverilog\n{code}\n```\n\n"
            + f"It FAILED verification with the following output:\n{feedback}\n\n"
            + "Please fix the bug(s) and provide a corrected, complete implementation."
            + instruction
        )
    return trajectory


def main():
    RESULTS.mkdir(exist_ok=True)
    names = sorted(f.name[: -len("_prompt.txt")] for f in PROB_DIR.glob("*_prompt.txt"))
    print(f"Revision baseline: up to {ROUNDS} revision rounds @ temp {TEMPERATURE} | "
          f"{len(names)} problems | {MODEL}\n")

    raw = {}
    for n in names:
        base_prompt = (PROB_DIR / f"{n}_prompt.txt").read_text()
        trajectory = run_problem(n, base_prompt, ROUNDS)
        solved_at = next((t["round"] for t in trajectory if t["pass"]), None)
        raw[n] = {"trajectory": trajectory, "solved_at_round": solved_at}
        bar = "".join("P" if t["pass"] else "." for t in trajectory)
        print(f"  {n:26} [{bar}]" + (f"  solved@round{solved_at}" if solved_at is not None else "  unsolved"))

    print("\ncumulative pass-rate vs rounds allowed:")
    for k in range(ROUNDS + 1):
        solved_by_k = sum(
            1 for n in names
            if raw[n]["solved_at_round"] is not None and raw[n]["solved_at_round"] <= k
        )
        label = "round 0 (no revision)" if k == 0 else f"round {k}"
        print(f"  {label:24} pass-rate = {solved_by_k}/{len(names)} = {solved_by_k / len(names):.1%}")

    solved = [n for n in names if raw[n]["solved_at_round"] is not None]
    if solved:
        avg_round = statistics.mean(raw[n]["solved_at_round"] for n in solved)
        print(f"\nsolve rate within {ROUNDS} revisions: {len(solved)}/{len(names)} = {len(solved) / len(names):.1%}")
        print(f"avg rounds to first pass (solved only): {avg_round:.2f}  <- cost of revision-loop stopping")

    (RESULTS / "revision_raw.json").write_text(json.dumps(raw, indent=2))
    print(f"\nsaved {RESULTS / 'revision_raw.json'}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ks = list(range(ROUNDS + 1))
        ys = [
            sum(1 for n in names
                if raw[n]["solved_at_round"] is not None and raw[n]["solved_at_round"] <= k)
            / len(names) * 100
            for k in ks
        ]
        plt.figure(figsize=(6, 4))
        plt.plot(ks, ys, "-o", color="#1baf7a")
        plt.xlabel("rounds allowed (0 = no revision)")
        plt.ylabel("cumulative pass-rate (%)")
        plt.title("Revision baseline: pass-rate vs rounds")
        plt.grid(True, color="#e1e0d9")
        plt.tight_layout()
        plt.savefig(RESULTS / "revision_pass_vs_round.png", dpi=130)
        print(f"saved {RESULTS / 'revision_pass_vs_round.png'}")
    except ImportError:
        print("(matplotlib not installed -> skipped plot; run `pip3 install matplotlib` to enable)")


if __name__ == "__main__":
    main()
