"""Close the loop: local LLM writes Verilog -> the verifier checks it.

Flow:
  1. Ask the local Ollama model to write a `full_adder` module.
  2. Extract the Verilog from its reply (strip markdown / prose).
  3. Compile it with the testbench (tb_full_adder.v) using iverilog.
  4. Run the simulation and report PASS / FAIL / COMPILE_ERROR.

Run (after `ollama pull qwen2.5-coder:7b` finishes):
    cd ~/Documents/URECA/verifiable-stopping/verilog_verifier_demo
    python3 generate_and_verify.py

Stdlib only — no pip installs needed.
"""
import json
import re
import subprocess
import urllib.request
import pathlib

MODEL = "qwen2.5-coder:7b"
HERE = pathlib.Path(__file__).resolve().parent
PROMPT = (
    "Write a Verilog module named full_adder with inputs a, b, cin and "
    "outputs sum and cout, implementing a 1-bit full adder. "
    "Output ONLY the Verilog code, no explanation."
)


def ask_model(prompt: str) -> str:
    """Send a prompt to the local Ollama server and return the text reply."""
    payload = json.dumps({"model": MODEL, "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request(
        "http://localhost:11434/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["response"]


def extract_verilog(text: str) -> str:
    """Pull the Verilog out of the model's reply."""
    # 1) prefer a fenced ```verilog ... ``` block if present
    fence = re.search(r"```(?:verilog|systemverilog)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    code = fence.group(1) if fence else text
    # 2) keep from the first `module` to the last `endmodule`
    body = re.search(r"(module\b.*endmodule)", code, re.DOTALL)
    return (body.group(1) if body else code).strip()


def verify(verilog_code: str):
    """Compile + simulate the candidate against the testbench. Returns (verdict, detail)."""
    gen = HERE / "generated.v"
    gen.write_text(verilog_code + "\n")

    build = subprocess.run(
        ["iverilog", "-o", str(HERE / "gen_test"), str(HERE / "tb_full_adder.v"), str(gen)],
        capture_output=True, text=True,
    )
    if build.returncode != 0:
        return "COMPILE_ERROR", build.stderr.strip()

    run = subprocess.run(["vvp", str(HERE / "gen_test")], capture_output=True, text=True)
    out = run.stdout.strip()
    verdict = "PASS" if "RESULT: PASS" in out else "FAIL"
    return verdict, out


def main():
    print(f"Prompting {MODEL} (running locally)...\n")
    reply = ask_model(PROMPT)
    code = extract_verilog(reply)
    print("--- the model's Verilog ---")
    print(code)
    print("---------------------------\n")

    verdict, detail = verify(code)
    print(f"VERIFIER VERDICT: {verdict}\n")
    print(detail)


if __name__ == "__main__":
    main()
