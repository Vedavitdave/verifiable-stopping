"""Baseline for STEP-TYPE #3: reasoning steps (CaRT-style "stop thinking and answer").

Idea: with reasoning, a "step" = one more segment of chain-of-thought the model
is allowed before it has to commit to final code. For each VerilogEval problem
we first ask the model to reason step by step about HOW it would implement
module TopModule (no code yet), numbered "Step 1:", "Step 2:", ... Then, for
every budget k = 0..num_steps, we re-prompt with the spec + the first k
reasoning steps and force a final answer ("stop thinking, write the code"),
verify it with iverilog, and record pass/fail. The resulting pass-rate-vs-k
curve is the reasoning BASELINE the value model must beat.

Outputs:
  results/reasoning_raw.json           per-problem, per-step-budget pass/fail (trajectory data)
  results/reasoning_pass_vs_steps.png  cumulative pass-rate vs reasoning steps allowed (if matplotlib)

Run (model + iverilog must be set up):
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_reasoning_baseline.py
"""
import json
import re
import subprocess
import urllib.request
import pathlib
import statistics

MODEL = "qwen2.5-coder:7b"
MAX_STEPS = 6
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


def extract_steps(text: str) -> list[str]:
    matches = re.findall(
        r"Step\s*\d+\s*:\s*(.*?)(?=Step\s*\d+\s*:|\Z)", text, re.DOTALL | re.IGNORECASE
    )
    steps = [m.strip() for m in matches if m.strip()]
    if not steps:
        stripped = text.strip()
        steps = [stripped] if stripped else []
    return steps[:MAX_STEPS]


def verify(name: str, code: str, k: int) -> bool:
    cand = PROB_DIR / f"{name}_k{k}.sv"
    cand.write_text(code + "\n")
    sim = PROB_DIR / f"{name}_k{k}_sim"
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
    return "Mismatches: 0" in out and "TIMEOUT" not in out


def run_problem(name: str, base_prompt: str) -> tuple[list[dict], int]:
    reasoning_prompt = (
        base_prompt
        + "\n\nThink step by step about how you would implement module TopModule. "
        + 'Number your reasoning steps clearly as "Step 1:", "Step 2:", etc. '
        + "Do NOT write any Verilog code yet -- only reasoning."
    )
    reasoning = ask_model(reasoning_prompt, TEMPERATURE)
    steps = extract_steps(reasoning)
    num_steps = len(steps)

    trajectory = []
    for k in range(num_steps + 1):
        prompt = base_prompt
        if k > 0:
            step_text = "\n".join(f"Step {i + 1}: {s}" for i, s in enumerate(steps[:k]))
            prompt += f"\n\nReasoning so far:\n{step_text}\n"
        prompt += "\n\nNow write ONLY the final SystemVerilog for module TopModule."
        code = extract_verilog(ask_model(prompt, TEMPERATURE))
        passed = verify(name, code, k)
        trajectory.append({"step_budget": k, "pass": passed})

    return trajectory, num_steps


def main():
    RESULTS.mkdir(exist_ok=True)
    names = sorted(f.name[: -len("_prompt.txt")] for f in PROB_DIR.glob("*_prompt.txt"))
    print(f"Reasoning baseline: up to {MAX_STEPS} reasoning steps @ temp {TEMPERATURE} | "
          f"{len(names)} problems | {MODEL}\n")

    raw = {}
    for n in names:
        base_prompt = (PROB_DIR / f"{n}_prompt.txt").read_text()
        trajectory, num_steps = run_problem(n, base_prompt)
        solved_at = next((t["step_budget"] for t in trajectory if t["pass"]), None)
        raw[n] = {"num_steps": num_steps, "trajectory": trajectory, "solved_at_step": solved_at}
        bar = "".join("P" if t["pass"] else "." for t in trajectory)
        print(f"  {n:26} [{bar}]  steps={num_steps}"
              + (f"  solved@k{solved_at}" if solved_at is not None else "  unsolved"))

    print("\ncumulative pass-rate vs reasoning steps allowed:")
    for k in range(MAX_STEPS + 1):
        solved_by_k = sum(
            1 for n in names
            if raw[n]["solved_at_step"] is not None and raw[n]["solved_at_step"] <= k
        )
        label = "k=0 (no reasoning)" if k == 0 else f"k={k}"
        print(f"  {label:24} pass-rate = {solved_by_k}/{len(names)} = {solved_by_k / len(names):.1%}")

    solved = [n for n in names if raw[n]["solved_at_step"] is not None]
    if solved:
        avg_k = statistics.mean(raw[n]["solved_at_step"] for n in solved)
        print(f"\nsolve rate within {MAX_STEPS} reasoning steps: {len(solved)}/{len(names)} = {len(solved) / len(names):.1%}")
        print(f"avg steps to first pass (solved only): {avg_k:.2f}  <- cost of reasoning-budget stopping")

    (RESULTS / "reasoning_raw.json").write_text(json.dumps(raw, indent=2))
    print(f"\nsaved {RESULTS / 'reasoning_raw.json'}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ks = list(range(MAX_STEPS + 1))
        ys = [
            sum(1 for n in names
                if raw[n]["solved_at_step"] is not None and raw[n]["solved_at_step"] <= k)
            / len(names) * 100
            for k in ks
        ]
        plt.figure(figsize=(6, 4))
        plt.plot(ks, ys, "-o", color="#1baf7a")
        plt.xlabel("reasoning steps allowed (0 = none)")
        plt.ylabel("cumulative pass-rate (%)")
        plt.title("Reasoning baseline: pass-rate vs steps")
        plt.grid(True, color="#e1e0d9")
        plt.tight_layout()
        plt.savefig(RESULTS / "reasoning_pass_vs_steps.png", dpi=130)
        print(f"saved {RESULTS / 'reasoning_pass_vs_steps.png'}")
    except ImportError:
        print("(matplotlib not installed -> skipped plot; run `pip3 install matplotlib` to enable)")


if __name__ == "__main__":
    main()
