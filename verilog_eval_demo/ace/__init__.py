"""ACE-RTL-style control layer over the existing, tested VerilogEval components.

This package is a NEW CONTROL LAYER, not a replacement pipeline. Generation,
verification, reflection parsing, code normalisation and telemetry are imported
unchanged from `verilog_pipeline`, `run_reflexion_loop` and `run_escalation_loop`.

`run_escalation_loop.py` is FROZEN: it is the reproducible implementation that
produced the 6,313-record escalation corpus (legacy fixed-ladder baseline, commit
acda5a9 and earlier). Nothing here modifies it.

Architecture (ACE-RTL, arXiv:2602.10218; NVlabs/ACE-RTL):

    SPEC -> GENERATOR -> VERIFIER -> REFLECTOR -> COORDINATOR
         -> UPDATED AGENTIC CONTEXT -> GENERATOR ...
"""
SCHEMA_VERSION = 1
