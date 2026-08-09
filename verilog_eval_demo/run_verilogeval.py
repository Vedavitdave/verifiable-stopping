"""Run the local LLM on real VerilogEval problems and score pass@1.

For each problem (a trio: _prompt.txt, _ref.sv, _test.sv):
  1. Send the prompt to the local Ollama model.
  2. Extract the `TopModule` Verilog from the reply.
  3. Compile candidate + testbench + reference with iverilog (-g2012, top = tb).
  4. Run the simulation; PASS iff the testbench reports "Mismatches: 0".
Then print a per-problem table and the overall pass@1.

Prereqs (all local, no GPU):
  - ollama running with the model pulled:  ollama pull qwen2.5-coder:7b
  - iverilog installed:                    brew install icarus-verilog

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_verilogeval.py
"""
import json
import re
import subprocess
import urllib.request
import pathlib

MODEL = "qwen2.5-coder:7b"
HERE = pathlib.Path(__file__).resolve().parent
PROB_DIR = HERE / "problems"
IVERILOG = ["iverilog", "-Wall", "-Winfloop", "-Wno-timescale", "-g2012", "-s", "tb"]


def ask_model(prompt: str) -> str:
    payload = json.dumps({"model": MODEL, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload, headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["response"]


def extract_verilog(text: str) -> str:
    fence = re.search(r"```(?:systemverilog|verilog)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    code = fence.group(1) if fence else text
    top = re.search(r"(module\s+TopModule\b.*endmodule)", code, re.DOTALL)
    if top:
        return top.group(1).strip()
    any_mod = re.search(r"(module\b.*endmodule)", code, re.DOTALL)
    return (any_mod.group(1) if any_mod else code).strip()


def run_problem(name: str):
    prompt = (PROB_DIR / f"{name}_prompt.txt").read_text()
    ref = PROB_DIR / f"{name}_ref.sv"
    test = PROB_DIR / f"{name}_test.sv"

    reply = ask_model(prompt + "\n\nReply with ONLY the SystemVerilog code for module TopModule.")
    cand = PROB_DIR / f"{name}_sample.sv"
    cand.write_text(extract_verilog(reply) + "\n")

    sim = PROB_DIR / f"{name}_sim"
    build = subprocess.run(IVERILOG + ["-o", str(sim), str(cand), str(test), str(ref)],
                           capture_output=True, text=True)
    if build.returncode != 0:
        first = (build.stderr.strip().splitlines() or ["(no message)"])[0]
        return "COMPILE_ERR", first
    try:
        out = subprocess.run(["vvp", str(sim)], capture_output=True, text=True, timeout=40).stdout
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    if "TIMEOUT" in out:
        return "TIMEOUT", ""
    m = re.search(r"Mismatches:\s*(\d+)\s+in\s+(\d+)", out)
    if m and int(m.group(1)) == 0:
        return "PASS", ""
    return "FAIL", (m.group(0) if m else "no verdict line")


def main():
    names = sorted(f.name[: -len("_prompt.txt")] for f in PROB_DIR.glob("*_prompt.txt"))
    print(f"Running {len(names)} VerilogEval problems with {MODEL}\n")
    passed = 0
    for n in names:
        verdict, detail = run_problem(n)
        passed += verdict == "PASS"
        print(f"  {verdict:11} {n}" + (f"   [{detail}]" if detail else ""))
    print(f"\npass@1 = {passed}/{len(names)} = {passed / len(names):.0%}")


if __name__ == "__main__":
    main()
