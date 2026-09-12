from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


OUT = "/Users/vedavitdaveicloud.com/Documents/URECA/verifiable-stopping/docs/URECA_project_update_2026-09-08.docx"


def shade(cell, colour):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), colour)
    tc_pr.append(shd)


def cell_text(cell, text, bold=False, colour=None, size=9):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(text)
    r.bold = bold
    r.font.name = "Aptos"
    r._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
    r.font.size = Pt(size)
    if colour:
        r.font.color.rgb = RGBColor(*colour)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.03
    r = p.add_run(text)
    r.font.name = "Aptos"
    r._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
    r.font.size = Pt(9.3)


def heading(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(text)
    r.bold = True
    r.font.name = "Aptos Display"
    r._element.rPr.rFonts.set(qn("w:ascii"), "Aptos Display")
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor(30, 64, 107)


doc = Document()
sec = doc.sections[0]
sec.top_margin = Inches(0.48)
sec.bottom_margin = Inches(0.48)
sec.left_margin = Inches(0.62)
sec.right_margin = Inches(0.62)

normal = doc.styles["Normal"]
normal.font.name = "Aptos"
normal._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
normal.font.size = Pt(9.3)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(1)
r = p.add_run("URECA Project Update")
r.bold = True
r.font.name = "Aptos Display"
r._element.rPr.rFonts.set(qn("w:ascii"), "Aptos Display")
r.font.size = Pt(18)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(7)
r = p.add_run("Verifier-Calibrated Process-Value Stopping for LLM Agents | Vedavit Dave | 8 September 2026")
r.italic = True
r.font.size = Pt(8.7)
r.font.color.rgb = RGBColor(80, 80, 80)

heading(doc, "Goal")
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(3)
p.paragraph_format.line_spacing = 1.03
p.add_run("Build an LLM coding agent that knows when another repair attempt is worth making. ").bold = True
p.add_run("The long-term research question is whether an explicit estimate of the value of one more step, checked by an independent verifier, can reduce wasted computation without lowering the chance of solving a task.")

heading(doc, "What is implemented now")
table = doc.add_table(rows=1, cols=5)
table.alignment = WD_TABLE_ALIGNMENT.CENTER
table.autofit = False
widths = [1.22, 1.30, 1.30, 1.28, 1.30]
labels = ["Task\nspecification", "LLM creates or\nrepairs Verilog", "Independent\nverifier", "Reflection on\nthe failure", "Controller chooses\nnext step or stop"]
for i, (w, label) in enumerate(zip(widths, labels)):
    table.columns[i].width = Inches(w)
    cell = table.cell(0, i)
    shade(cell, "1E406B")
    cell_text(cell, label, bold=True, colour=(255, 255, 255), size=8.4)
    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(2)
p.paragraph_format.space_after = Pt(2)
r = p.add_run("The loop repeats only while a different next action may be useful. Every candidate and result is recorded as a reproducible trajectory.")
r.italic = True
r.font.size = Pt(8.7)

bullet(doc, "Real task domain: VerilogEval hardware-design problems. Qwen2.5-Coder-7B produces RTL code; Icarus Verilog runs the benchmark's official testbench and reference design.")
bullet(doc, "Correctness is objective: the verifier reports pass, compile failure, or functional mismatch. The benchmark files are protected by integrity tests.")
bullet(doc, "The controller can: generate an initial solution, repair it, restart from the specification, or reason before generating. It stops on verified success, repeated lack of progress, no remaining useful action, or a fixed safety cap.")
bullet(doc, "The current controller is deliberately hand-written: it is the baseline that later learned stopping methods must beat, not the proposed learned method itself.")

heading(doc, "Evidence so far")
bullet(doc, "End-to-end loop validated with the real local model, verifier and benchmark. 214 automated tests pass.")
bullet(doc, "Reproducibility design completed: each model call receives a stable action-specific seed, so changing the controller does not accidentally change the earlier samples. Duplicate code is detected and not re-evaluated.")
bullet(doc, "A two-problem paired check confirmed that a controller change affected only the intended later decision; it rescued one case. This validates the harness behaviour only, not an improvement claim.")

heading(doc, "Immediate experiment")
bullet(doc, "Run the frozen harness on a stratified 30-problem VerilogEval subset, three times with one setting changed: escalate to a more diverse repair strategy after 1, 2 or 3 non-improving verified attempts.")
bullet(doc, "Hold the model, benchmark subset, verifier, seed scheme, temperature, stopping rule and safety cap fixed. The NSCC job is prepared but has not yet been submitted.")
bullet(doc, "Measure: solve count, tokens used per solved problem, total verified attempts, and why each run stopped. This chooses and freezes a fair deterministic baseline before collecting training trajectories.")

heading(doc, "Next research steps")
bullet(doc, "Collect trajectories under the frozen baseline: state, action chosen, verifier outcome, improvement and eventual result.")
bullet(doc, "Use these trajectories to train an explicit process-value model: given the current state, estimate whether one more action is likely to help.")
bullet(doc, "Compare learned stopping with fixed/trajectory-based baselines; then add verifier-calibrated termination to reduce confident but incorrect stops.")

doc.save(OUT)
print(OUT)
