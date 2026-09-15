from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

OUT = "/Users/vedavitdaveicloud.com/Documents/URECA/verifiable-stopping/outputs/learned-model-options/Learned_Model_Options_for_Verifier_Calibrated_Stopping.docx"
NAVY = "17365D"
LIGHT_BLUE = "D9EAF7"
LIGHT_GREY = "F2F2F2"
GREEN = "E2F0D9"
WHITE = "FFFFFF"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def set_cell_border(cell, color="D9D9D9"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = "w:" + edge
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:color"), color)


def set_margins(cell, top=100, start=120, bottom=100, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn("w:" + side))
        if node is None:
            node = OxmlElement("w:" + side)
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def font(run, size=10.5, bold=False, color="000000", italic=False):
    run.font.name = "Aptos"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Aptos")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def add_para(doc, text="", style=None, space_after=6, bold_lead=None):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.1
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        font(r, bold=True)
        r = p.add_run(text[len(bold_lead):])
        font(r)
    else:
        r = p.add_run(text)
        font(r)
    return p


def heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.space_before = Pt(12 if level == 1 else 7)
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run(text)
    font(r, size=13 if level == 1 else 11, bold=True)
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.05
        r = p.add_run(item)
        font(r)


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    for i, text in enumerate(headers):
        cell = hdr.cells[i]
        cell.width = Inches(widths[i])
        set_cell_shading(cell, NAVY)
        set_cell_border(cell)
        set_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        font(r, size=9.5, bold=True, color=WHITE)
    for row_idx, row_data in enumerate(rows):
        cells = table.add_row().cells
        for i, text in enumerate(row_data):
            cell = cells[i]
            cell.width = Inches(widths[i])
            set_cell_shading(cell, LIGHT_GREY if row_idx % 2 else WHITE)
            set_cell_border(cell)
            set_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.02
            r = p.add_run(text)
            font(r, size=9.2)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


doc = Document()
section = doc.sections[0]
section.top_margin = Inches(0.65)
section.bottom_margin = Inches(0.65)
section.left_margin = Inches(0.72)
section.right_margin = Inches(0.72)

styles = doc.styles
styles["Normal"].font.name = "Aptos"
styles["Normal"]._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
styles["Normal"]._element.rPr.rFonts.set(qn("w:hAnsi"), "Aptos")
styles["Title"].font.name = "Aptos"
styles["Title"]._element.rPr.rFonts.set(qn("w:ascii"), "Aptos")
styles["Title"]._element.rPr.rFonts.set(qn("w:hAnsi"), "Aptos")

p = doc.add_paragraph(style="Title")
p.paragraph_format.space_after = Pt(3)
r = p.add_run("Learned Model Options for Verifier Calibrated Stopping")
font(r, size=20, bold=True)

p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(14)
r = p.add_run("URECA research discussion note | 15 September 2026")
font(r, size=10.5, italic=True, color="555555")

add_para(doc, "This note proposes a staged set of learned-model options for the next phase of the project. The immediate goal is not to let a model decide whether Verilog code is correct. The external verifier remains the authority for correctness. The learned model estimates whether spending on one more repair attempt is likely to be worthwhile.", space_after=9)

heading(doc, "The decision the learned model should support")
add_para(doc, "At each point in a repair trajectory, the agent must choose between continuing with a meaningful repair action and stopping because further attempts are unlikely to pay off. The fixed baseline currently makes this choice using hand-written rules. The learned model should estimate continuation value from the evidence already available to the agent.")

add_table(doc,
          ["Component", "Role"],
          [
              ["External verifier", "Checks the generated Verilog using Icarus Verilog and official VerilogEval testbenches. A real PASS is the only proof of correctness."],
              ["Learned process-value model", "Estimates whether a future repair attempt is likely to reach verified PASS within the remaining budget."],
              ["Stopping policy", "Uses that estimate and the expected token cost to choose continue, escalate to a different action, or stop."],
          ], [1.75, 5.65])

heading(doc, "Shared model input and output")
add_para(doc, "All four options below can use the same structured state. This makes the comparison fair: the research question becomes which model family best uses the same evidence.")
add_bullets(doc, [
    "Verifier evidence: compile failure, mismatch count or fraction, timeout, and failure signature.",
    "Progress evidence: whether the latest candidate improved over the best candidate so far and the current non-improvement streak.",
    "Trajectory evidence: action used, current rung, number of candidates tried, duplicate attempts, and remaining candidate budget.",
    "Cost evidence: input/output tokens spent so far and estimated cost of another action.",
    "Optional reflector evidence: a structured debugging hypothesis, treated as evidence rather than ground truth.",
])
add_para(doc, "Initial output: P(eventual verified PASS if the agent continues from this state). The stopping controller can compare this expected value against the cost of another action. A later version can predict a separate value for each possible action, such as repair in place, reset and resample, or reason then generate.", bold_lead="Initial output: ")

heading(doc, "Four model options")
add_table(doc,
          ["Option", "What it learns", "Strength", "Risk or limitation", "Recommended role"],
          [
              ["1 Logistic regression", "A simple probability that continuing from the current state will eventually produce verified PASS.", "Highly interpretable. It is the cleanest test of whether the features carry useful stopping signal.", "Can only express simple additive relationships unless features are engineered.", "Required sanity baseline."],
              ["2 Gradient boosted trees", "The same continuation-value prediction, but with decision-tree interactions between state features.", "Strong on small structured datasets. Can represent rules such as high mismatch plus repeated non-improvement plus high cost implies stop.", "Less transparent than logistic regression; must protect against overfitting on a small corpus.", "Recommended first serious model."],
              ["3 Small neural network MLP", "Nonlinear continuation value from the same structured features.", "Tests whether a neural model improves on traditional ML once enough trajectories exist.", "Needs more data and careful regularisation; otherwise may simply memorise problem patterns.", "Second-stage comparison."],
              ["4 Sequence model GRU or small Transformer", "Value from the ordered history of actions, verifier feedback, and improvements rather than a hand-written summary only.", "Best matches the intuition that stopping depends on the trajectory pattern, not merely the latest step.", "Highest data and engineering cost. Harder to interpret and validate fairly.", "Research extension, not the starting point."],
          ], [1.25, 1.75, 1.65, 1.8, 1.2])

heading(doc, "Recommended research order")
add_para(doc, "The project should not jump directly to a Transformer. Start with models that make the learning signal and evaluation easy to inspect, then add complexity only if it earns its place.")
add_table(doc,
          ["Stage", "Model", "Question answered", "Decision rule"],
          [
              ["1", "Logistic regression", "Do our trajectory and verifier features predict whether continuation is worthwhile at all?", "If no, improve labels or features before using larger models."],
              ["2", "Gradient boosted trees", "Do nonlinear feature interactions improve stopping decisions over the simple baseline?", "Use this as the first main learned process-value controller."],
              ["3", "Small MLP", "Does neural representation learning add value beyond a strong tree model?", "Keep only if it beats the tree model under the repeat protocol."],
              ["4", "Sequence model", "Does the full history contain information lost by summary features?", "Attempt only after the corpus is large enough and earlier models are well understood."],
          ], [0.55, 1.6, 3.55, 2.0])

heading(doc, "The central label design question")
add_para(doc, "Choosing a model family is easier than choosing what the model should learn from. The first label can be simple: for each trajectory state, did the problem eventually reach verifier PASS within the remaining budget? This trains a state-value estimate. It answers whether continuation under the baseline policy tended to pay off.")
add_para(doc, "For action selection, the stronger long-term target is an action value: if the agent takes action a now, how likely is verified PASS before the budget ends, and at what cost? This requires data that contains meaningful examples of different actions from comparable states. Otherwise, the model may confuse an action with the difficult situations in which the baseline happened to use it. That is an important future experimental-design problem, not something to hide with a larger neural network.")

heading(doc, "Evaluation and safety")
add_bullets(doc, [
    "Hold out entire problems, not individual rows of the same problem trajectory. Row-level splitting leaks the answer pattern into evaluation.",
    "Compare the learned controller with the frozen hand-written baseline using the adopted k=3 matched-repeat protocol.",
    "Report verified solve rate, pooled total tokens divided by total solves, variation across repeats, and paired problem outcomes.",
    "The learned model can recommend stopping; it cannot override the verifier or call incorrect code correct.",
])

heading(doc, "Recommendation for todays discussion")
add_para(doc, "Propose a model ladder rather than committing prematurely to one architecture. The practical first implementation is gradient-boosted trees over structured verifier and trajectory features, compared against logistic regression. A small MLP is the neural comparison. A sequence model is the higher-risk research extension if the collected corpus shows that history matters beyond the summary features.")
add_para(doc, "Meeting summary: We have frozen a verified baseline. Next, we close the Prob089 recovery check, verify CVDP feature compatibility, collect a problem-level split trajectory corpus, and train the interpretable and tree-based value models before attempting a sequence model.", bold_lead="Meeting summary: ")

footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
fr = footer.add_run("URECA | Learned model options")
font(fr, size=8.5, color="777777")

doc.save(OUT)
print(OUT)
