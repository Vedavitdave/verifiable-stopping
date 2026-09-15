import fs from "node:fs/promises";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const OUT = "/Users/vedavitdaveicloud.com/Documents/URECA/verifiable-stopping/outputs/experiment-ledger/URECA_experiment_ledger_2026-09-15.xlsx";
const wb = Workbook.create();
const navy = "#17365D";
const blue = "#D9EAF7";
const green = "#E2F0D9";
const amber = "#FFF2CC";
const red = "#FCE4D6";
const grey = "#F2F2F2";

function title(sheet, text, subtitle, endCol) {
  sheet.mergeCells(`A1:${endCol}1`);
  sheet.getRange("A1").values = [[text]];
  sheet.getRange("A1").format = { fill: navy, font: { name: "Aptos", size: 16, bold: true, color: "#FFFFFF" }, horizontalAlignment: "left", verticalAlignment: "center" };
  sheet.getRange("A1").format.rowHeight = 28;
  sheet.mergeCells(`A2:${endCol}2`);
  sheet.getRange("A2").values = [[subtitle]];
  sheet.getRange("A2").format = { font: { name: "Aptos", size: 10, italic: true, color: "#555555" } };
}
function header(sheet, range) {
  sheet.getRange(range).format = { fill: navy, font: { name: "Aptos", size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true };
}
function body(sheet, range) {
  sheet.getRange(range).format = { font: { name: "Aptos", size: 10 }, verticalAlignment: "top", wrapText: true };
}

// 1. Overview
const s = wb.worksheets.add("Overview");
title(s, "URECA Experiment Ledger", "Verifier-Calibrated Process-Value Stopping for LLM Agents · updated 15 Sep 2026", "H");
s.getRange("A4:H4").merge();
s.getRange("A4").values = [["Current status"]];
s.getRange("A4").format = { fill: blue, font: { name: "Aptos", size: 12, bold: true, color: navy } };
s.getRange("A5:H8").merge();
s.getRange("A5").values = [["The ACE-RTL-style Verilog repair harness is implemented and tested (232 tests passing). The hand-written stopping baseline is frozen at escalation threshold 2. We measured a real reliability issue: repeated runs of the same condition can differ by ±1 solved problem, so every future model comparison will use 3 matched repeats per arm. A short, prepared recovery run is the last prerequisite before tagging baseline-v1 and collecting training trajectories."]];
s.getRange("A5").format = { font: { name: "Aptos", size: 11 }, verticalAlignment: "center", wrapText: true };
s.getRange("A5").format.rowHeight = 62;

s.getRange("A10:D10").values = [["What is implemented", "Why it matters", "Evidence", "Status"]]; header(s, "A10:D10");
s.getRange("A11:D15").values = [
  ["Verified repair loop", "The LLM writes Verilog; Icarus Verilog runs official VerilogEval tests. Only a real pass is success.", "End-to-end live runs + testbench integrity checks", "Complete"],
  ["Stopping baseline", "A fixed action ladder escalates after 2 non-improving verified candidates; stops on PASS, saturation, or safety cap.", "30-problem calibration sweep", "Frozen"],
  ["Fair comparison design", "Seeds identify an action invocation, so changing a stopping policy does not reshuffle later samples.", "Seed provenance and contract tests", "Complete"],
  ["Reliability protocol", "Run-to-run variation is measured; future baseline-vs-model comparisons use k=3 matched repeats.", "4 frozen-condition observations", "Adopted"],
  ["Generation safeguard", "Every model call is capped at 2,048 generated tokens to prevent the Prob089 runaway response.", "Unit-tested; awaiting live recovery run", "Pending live check"],
]; body(s, "A11:D15");
s.getRange("D11:D14").format.fill = green; s.getRange("D15").format.fill = amber;

s.getRange("F10:H10").values = [["Meeting talking points", "", ""]]; s.mergeCells("F10:H10"); header(s, "F10:H10");
s.getRange("F11:H15").merge();
s.getRange("F11").values = [["1. We built the measurement floor first: real code, real external verification, full trajectories.\n\n2. The calibration says threshold 2 is a reasonable fixed baseline—not an arbitrary choice.\n\n3. We found inference variability before the policy even acts; this changed the evaluation design to 3 repeats per method.\n\n4. Next: run the small Prob089 recovery check, tag the baseline if rankings remain unchanged, then collect the trajectory corpus for the first process-value model."]];
s.getRange("F11").format = { fill: grey, font: { name: "Aptos", size: 10 }, verticalAlignment: "top", wrapText: true };
s.getRange("F11").format.rowHeight = 150;

s.getRange("A17:H17").merge(); s.getRange("A17").values = [["Immediate next task"]]; s.getRange("A17").format = { fill: amber, font: { name: "Aptos", size: 12, bold: true, color: "#7F6000" } };
s.getRange("A18:H20").merge();
s.getRange("A18").values = [["Submit nscc/run_ace_prob089_recovery.pbs from the NSCC login node. It runs only Prob089 under thresholds 1, 2, and 3 with the new 2,048-token cap. If it reaches verification and does not change the calibration ranking, tag baseline-v1. Do not begin model training before this baseline closure and the CVDP feature-compatibility check."]];
s.getRange("A18").format = { font: { name: "Aptos", size: 11 }, verticalAlignment: "center", wrapText: true };
s.getRange("A18").format.rowHeight = 45;

// 2. Run ledger
const l = wb.worksheets.add("Run Ledger");
title(l, "Experiment Run Ledger", "One row per meaningful completed or prepared execution. Source paths are repository-relative.", "N");
const ledgerHeaders = ["Date", "Decision / run", "Run type", "Dataset / scope", "Policy / threshold", "Model", "Runs", "Solved", "Candidates", "Tokens", "Tokens / solved", "Key finding", "Status", "Source / job"];
l.getRange("A4:N4").values = [ledgerHeaders]; header(l, "A4:N4");
const rows = [
  ["2026-09-07", "ACE live validation", "Live validation", "2 VerilogEval problems", "D-28 diversity retry", "Qwen2.5-Coder-7B", 1, "1/2", 16, 37916, 16236, "Prob083 rescued by a meaningfully different retry; mechanism validation only (n=2).", "Complete", "docs/current_state.md"],
  ["2026-09-12", "Calibration: threshold 1", "Calibration arm", "Stratified 30-problem subset", "Escalate after 1 non-improvement", "Qwen2.5-Coder-7B", 1, "15/30", 138, 355304, 23687, "Fewer solves than 2/3; difference not statistically significant.", "Complete", "NSCC 18960026.pbs101"],
  ["2026-09-12", "Calibration: threshold 2", "Calibration arm", "Stratified 30-problem subset", "Escalate after 2 non-improvements", "Qwen2.5-Coder-7B", 1, "17/30", 131, 358433, 21084, "Chosen and frozen: ties threshold 3 on solves; robust after outlier check.", "Complete / baseline", "NSCC 18960026.pbs101"],
  ["2026-09-12", "Calibration: threshold 3", "Calibration arm", "Stratified 30-problem subset", "Escalate after 3 non-improvements", "Qwen2.5-Coder-7B", 1, "17/30", 121, 299417, 17613, "Apparent cost win comes from one threshold-2 outlier; median cost tied.", "Complete", "NSCC 18960026.pbs101"],
  ["2026-09-13", "Baseline repeat 1", "Reliability audit", "Same 30 problems", "Frozen threshold 2", "Qwen2.5-Coder-7B", 1, "17/30", 144, 375884, 22111, "Same solve count, but solve set changes versus original.", "Complete", "NSCC 19929854.pbs101"],
  ["2026-09-13", "Baseline repeat 2", "Reliability audit", "Same 30 problems", "Frozen threshold 2", "Qwen2.5-Coder-7B", 1, "16/30", 136, 347547, 21722, "±1 solve-count variation; 5 problems flip across identical-policy runs.", "Complete", "NSCC 19929854.pbs101"],
  ["2026-09-14", "Warm-start test", "Reliability diagnosis", "Same 30 problems", "Frozen threshold 2 + discarded warm-up", "Qwen2.5-Coder-7B", 1, "16/30", 139, 357811, 22363, "Warm-up did not remove variation; mechanism investigation closed.", "Complete", "NSCC 20395296"],
  ["2026-09-15", "Prob089 recovery", "Prepared recovery", "Prob089 only, 3 thresholds", "Thresholds 1 / 2 / 3 + 2,048-token cap", "Qwen2.5-Coder-7B", 3, "Not run", "—", "—", "—", "Must confirm bounded candidate reaches verifier and ranking remains unchanged before baseline tag.", "Ready to submit", "nscc/run_ace_prob089_recovery.pbs"],
];
l.getRange(`A5:N${4 + rows.length}`).values = rows; body(l, `A5:N${4 + rows.length}`);
l.getRange("A5:A12").format.numberFormat = "yyyy-mm-dd";
l.getRange("G5:G12").format.numberFormat = "0";
l.getRange("I5:K11").format.numberFormat = "#,##0";
l.getRange("M5:M11").format.fill = green; l.getRange("M12").format.fill = amber;

// 3. Calibration
const c = wb.worksheets.add("Calibration");
title(c, "Baseline Calibration", "Only the escalation threshold varied; all other settings were pinned.", "I");
c.getRange("A4:I4").values = [["Threshold", "Solved", "Solve rate", "Candidates", "Total tokens", "Tokens / solved", "Unsolved-token share", "Interpretation", "Decision"]]; header(c, "A4:I4");
c.getRange("A5:I7").values = [
  [1, "15/30", 0.5, 138, 355304, 23687, 0.91, "Fewer solves; not significant at n=30.", "Not selected"],
  [2, "17/30", 0.5667, 131, 358433, 21084, 0.86, "Ties 3 in solve set; 3's cost advantage is a Prob149 outlier.", "FROZEN"],
  [3, "17/30", 0.5667, 121, 299417, 17613, 0.83, "Same 17 solves as 2; median cost identical to 2.", "Not selected"],
]; body(c, "A5:I7");
c.getRange("C5:C7").format.numberFormat = "0.0%"; c.getRange("D5:F7").format.numberFormat = "#,##0"; c.getRange("G5:G7").format.numberFormat = "0%";
c.getRange("I6").format.fill = green; c.getRange("I5:I7").format.font = { name: "Aptos", size: 10, bold: true };
c.getRange("A10:I10").merge(); c.getRange("A10").values = [["Why this matters for the research"]]; c.getRange("A10").format = { fill: blue, font: { name: "Aptos", size: 12, bold: true, color: navy } };
c.getRange("A11:I14").merge(); c.getRange("A11").values = [["The baseline is the hand-written agent that the future learned process-value model must beat. Calibration did not find evidence that 1, 2, or 3 is dramatically better, so threshold 2 was retained as a measured, stable default. The important opportunity is not the threshold itself: 83–91% of tokens were spent on problems never solved. A good learned stopping policy should cut this wasted compute without reducing verified solves."]]; c.getRange("A11").format = { font: { name: "Aptos", size: 11 }, verticalAlignment: "center", wrapText: true }; c.getRange("A11").format.rowHeight = 60;

// 4. Reliability
const r = wb.worksheets.add("Reliability");
title(r, "Reliability Evidence and Evaluation Rule", "The system has a measured inference-variation floor; evaluation design was changed accordingly.", "H");
r.getRange("A4:H4").values = [["Condition", "Solved", "Candidates", "Tokens", "Tokens / solved", "First-candidate agreement", "Main observation", "Implication"]]; header(r, "A4:H4");
r.getRange("A5:H8").values = [
  ["Original threshold-2 calibration", "17/30", 131, 358433, 21084, "27/30 across all runs", "Reference baseline execution", "Do not treat a single execution as conclusive"],
  ["Repeat 1", "17/30", 144, 375884, 22111, "27/30 across all runs", "Same count, different solved set", "Variation is real"],
  ["Repeat 2", "16/30", 136, 347547, 21722, "27/30 across all runs", "5 problems flip across identical policy", "Noise floor can match policy-size effects"],
  ["Warm-start test", "16/30", 139, 357811, 22363, "27/30 across all runs", "Small warm-up did not fix instability", "Stop diagnosing infrastructure; use repeat protocol"],
]; body(r, "A5:H8"); r.getRange("C5:E8").format.numberFormat = "#,##0";
r.getRange("A11:H11").merge(); r.getRange("A11").values = [["Adopted evaluation protocol (D-43)"]]; r.getRange("A11").format = { fill: green, font: { name: "Aptos", size: 12, bold: true, color: "#385723" } };
r.getRange("A12:H15").merge(); r.getRange("A12").values = [["For every future comparison—frozen baseline versus learned controller—run each arm three times under matched tasks, seeds, model, verifier, budgets, and server-start procedure. Report pooled solve rate, total tokens divided by total solves, variation across repeats, and paired problem outcomes. Never claim that a model wins from one run alone."]]; r.getRange("A12").format = { font: { name: "Aptos", size: 11 }, verticalAlignment: "center", wrapText: true }; r.getRange("A12").format.rowHeight = 60;

// 5. Roadmap
const m = wb.worksheets.add("Roadmap");
title(m, "Next Research Steps", "This is the order that keeps the experimental evidence trustworthy.", "E");
m.getRange("A4:E4").values = [["Order", "Task", "What it produces", "Done when", "Status"]]; header(m, "A4:E4");
m.getRange("A5:E9").values = [
  [1, "Run Prob089 recovery", "Live evidence that the 2,048-token cap prevents the runaway response", "Prob089 reaches verifier under thresholds 1/2/3; ranking checked", "Next"],
  [2, "Tag baseline-v1", "Named, immutable baseline configuration", "Recovery does not overturn the threshold ranking", "Blocked by step 1"],
  [3, "Check CVDP compatibility", "Proof that CVDP exposes verifier feedback compatible with features", "Failure signals can be parsed or feature design is revised", "After baseline tag"],
  [4, "Collect training trajectories", "Frozen-baseline corpus with problem-level held-out split", "Trajectories include state, action, verifier result, cost, final outcome", "After step 3"],
  [5, "Train first value model", "Traditional ML action-value baseline (logistic regression / boosted trees)", "Evaluated against frozen baseline with k=3 repeats", "Research implementation"],
]; body(m, "A5:E9");
m.getRange("E5").format.fill = amber; m.getRange("E6").format.fill = red; m.getRange("E7:E9").format.fill = blue;

for (const sheet of [s, l, c, r, m]) {
  sheet.freezePanes.freezeRows(4);
  sheet.getRange("A1:Z50").format.font = { name: "Aptos", size: 10 };
}
s.getRange("A:H").format.columnWidth = 18; s.getRange("B:B").format.columnWidth = 34; s.getRange("C:C").format.columnWidth = 30; s.getRange("F:H").format.columnWidth = 20;
l.getRange("A:A").format.columnWidth = 13; l.getRange("B:B").format.columnWidth = 24; l.getRange("C:C").format.columnWidth = 17; l.getRange("D:D").format.columnWidth = 25; l.getRange("E:E").format.columnWidth = 28; l.getRange("F:F").format.columnWidth = 19; l.getRange("G:K").format.columnWidth = 13; l.getRange("L:L").format.columnWidth = 46; l.getRange("M:M").format.columnWidth = 18; l.getRange("N:N").format.columnWidth = 29;
c.getRange("A:I").format.columnWidth = 18; c.getRange("H:H").format.columnWidth = 44;
r.getRange("A:H").format.columnWidth = 22; r.getRange("G:H").format.columnWidth = 37;
m.getRange("A:A").format.columnWidth = 9; m.getRange("B:B").format.columnWidth = 26; m.getRange("C:D").format.columnWidth = 42; m.getRange("E:E").format.columnWidth = 20;

wb.recalculate();
await fs.mkdir(new URL(".", `file://${OUT}`).pathname, { recursive: true });
const out = await SpreadsheetFile.exportXlsx(wb);
await out.save(OUT);

for (const [sheetName, range, file] of [["Overview", "A1:H20", "overview.png"], ["Run Ledger", "A1:N12", "ledger.png"], ["Roadmap", "A1:E9", "roadmap.png"]]) {
  const image = await wb.render({ sheetName, range, scale: 1.2, format: "png" });
  await fs.writeFile(`/private/tmp/ureca-ledger/${file}`, new Uint8Array(await image.arrayBuffer()));
}

console.log(OUT);
