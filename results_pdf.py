"""Build the ACO-LLM results preprint PDF from the reviewed manuscript source.

The PDF is generated during the site build so the website copy and the review
artifact use the same controlled source. Numerical results are transcribed
from the published manuscript and results.json; this script does not calculate
or alter experimental estimates.
"""
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from results import ABSTRACTS, DOI, TITLE

PROTOCOL_DOI = "10.5281/zenodo.24488951"
PROTOCOL_TITLE = (
    "Adaptive Cognitive Orchestration for Resource-Constrained Local Language "
    "Models (ACO-LLM): A Contract-Driven Research Protocol with Formal "
    "Guarantees and Reference Implementation"
)
ORCID = "https://orcid.org/0009-0004-7615-4978"


def _paragraph(text, style):
    return Paragraph(escape(str(text)), style)


def _table(rows, widths, styles, header=True, font_size=7.2):
    converted = []
    for row_index, row in enumerate(rows):
        cell_style = styles["TableHead"] if header and row_index == 0 else styles["TableCell"]
        converted.append([Paragraph(escape(str(value)), cell_style) for value in row])
    table = Table(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7DDE0")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor("#7C898D")),
    ]
    if header:
        commands.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF1F2")))
    table.setStyle(TableStyle(commands))
    return table


def generate(output_path):
    """Generate the revised manuscript PDF at output_path."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    base = getSampleStyleSheet()
    styles = {
        "Kicker": ParagraphStyle(
            "Kicker", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=8, leading=10, textColor=colors.HexColor("#46565B"),
            spaceAfter=7,
        ),
        "Title": ParagraphStyle(
            "PaperTitle", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=24, leading=28, alignment=TA_LEFT,
            textColor=colors.HexColor("#172326"), spaceAfter=10,
        ),
        "Author": ParagraphStyle(
            "Author", parent=base["Normal"], fontName="Helvetica",
            fontSize=16, leading=19, textColor=colors.HexColor("#172326"),
            spaceAfter=4,
        ),
        "Byline": ParagraphStyle(
            "Byline", parent=base["Normal"], fontName="Helvetica",
            fontSize=8.5, leading=11, textColor=colors.HexColor("#46565B"),
            spaceAfter=3,
        ),
        "Heading": ParagraphStyle(
            "SectionHeading", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=12, leading=15, textColor=colors.HexColor("#172326"),
            spaceBefore=11, spaceAfter=5, keepWithNext=True,
        ),
        "Subheading": ParagraphStyle(
            "Subheading", parent=base["Heading3"], fontName="Helvetica-Bold",
            fontSize=9.2, leading=12, textColor=colors.HexColor("#26383D"),
            spaceBefore=7, spaceAfter=3, keepWithNext=True,
        ),
        "Body": ParagraphStyle(
            "PaperBody", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8.7, leading=12.2, alignment=TA_LEFT,
            spaceAfter=5, textColor=colors.HexColor("#20282B"),
        ),
        "Abstract": ParagraphStyle(
            "AbstractBody", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8.7, leading=12.4, alignment=TA_LEFT,
            leftIndent=8, rightIndent=8, spaceAfter=7,
            textColor=colors.HexColor("#20282B"),
        ),
        "TableHead": ParagraphStyle(
            "TableHead", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=7, leading=8.5, textColor=colors.HexColor("#172326"),
        ),
        "TableCell": ParagraphStyle(
            "TableCell", parent=base["Normal"], fontName="Helvetica",
            fontSize=7, leading=8.7, textColor=colors.HexColor("#20282B"),
        ),
        "Small": ParagraphStyle(
            "Small", parent=base["Normal"], fontName="Helvetica",
            fontSize=7.6, leading=10, textColor=colors.HexColor("#46565B"),
            spaceAfter=4,
        ),
        "Reference": ParagraphStyle(
            "Reference", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8.4, leading=11.5, leftIndent=15, firstLineIndent=-15,
            spaceAfter=5,
        ),
    }

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=TITLE,
        author="Kasem Adra",
        subject="ACO-LLM held-out evaluation of structural verification and repair",
        keywords="ACO-LLM, local language models, structural verification, repair, preprint",
    )

    story = []
    story.append(_paragraph("ACO-LLM  /  HELD-OUT EVALUATION", styles["Kicker"]))
    story.append(_paragraph(TITLE.replace("\\u2011", "-"), styles["Title"]))
    story.append(_paragraph("Kasem Adra", styles["Author"]))
    story.append(_paragraph("Independent researcher, France", styles["Byline"]))
    story.append(_paragraph(
        f'ORCID: <link href="{ORCID}" color="#26383D">{ORCID}</link>  ·  '
        f'Preprint DOI: <link href="https://doi.org/{DOI}" color="#26383D">{DOI}</link>',
        styles["Byline"],
    ))
    story.append(_paragraph("29 November 2026", styles["Small"]))
    story.append(_paragraph("Preprint · not peer reviewed · revised manuscript draft", styles["Small"]))
    story.append(Spacer(1, 5))

    story.append(_paragraph("Abstract", styles["Heading"]))
    story.append(_paragraph(ABSTRACTS["en"], styles["Abstract"]))

    story.append(_paragraph("Introduction", styles["Heading"]))
    story.append(_paragraph(
        "A tool can acknowledge a write even when no state change occurs. An agent that "
        "relies on that acknowledgement may terminate before producing the required output. "
        "ACO-LLM uses a public task contract to route execution and permits selected policies "
        "to inspect the resulting structure and initiate bounded repair. The published protocol "
        "specifies how to distinguish the effect of routing from the combined effect of "
        "verification and repair (Version 1.7) [1].",
        styles["Body"],
    ))

    story.append(_paragraph("Methods", styles["Heading"]))
    story.append(_paragraph(
        "The held-out set contained 32 base tasks in each of three strata: deterministic "
        "reasoning, single-file data transformation, and multi-output workflows. Each task "
        "had Arabic and English variants and three repetitions. Reasoning tasks ran clean. "
        "Tool tasks additionally ran under explicit transient failure and silent no-op at the "
        "first eligible mutation. Episodes were matched across arms by base task, language, "
        "assigned fault and repetition. The held-out analysis excludes the 24 pilot base tasks "
        "and all pilot outcomes.",
        styles["Body"],
    ))

    arm_rows = [
        ("Arm", "Route", "Verification and repair"),
        ("A", "Direct", "None"),
        ("B", "Fixed tool-capable", "Ordinary tool feedback"),
        ("C", "Task contract", "Ordinary tool feedback"),
        ("D", "Task contract", "Mandatory structural gate and bounded repair for tool tasks"),
        ("E", "Task contract", "D plus within-episode structured failure memory"),
        ("F", "Fixed tool-capable", "Same gate and repair as D for tool tasks"),
    ]
    story.append(_paragraph("Six-arm design", styles["Subheading"]))
    story.append(_table(arm_rows, [17 * mm, 43 * mm, 111 * mm], styles))
    story.append(Spacer(1, 5))

    story.append(_paragraph(
        "The runner used local gemma4:12b-it-qat (model ID prefix 38044be4f923) and "
        "Ollama 0.40.18. It selected a structured action from currently permitted options "
        "and simulated tool interactions in memory. The episode limits were 4,096 controller "
        "token units, eight tool or verification calls, and a 180-second worker watchdog. "
        "The per-response generation cap was 512 tokens and the repair limit was two. "
        "Context length was 2,048 and temperature was zero.",
        styles["Body"],
    ))
    story.append(_paragraph(
        "After acknowledgements for all required writes, the same runner rule requested "
        "completion in every tool-capable arm. A silent no-op could acknowledge a write "
        "without modifying state. For gated tool episodes, the public check assessed the "
        "presence and integer format of the required files. The independent scorer assessed "
        "exact answers or final workspace state. A model-authored success claim used the "
        "structured final_success action. Automatic runner completion was attributed to "
        "the runner.",
        styles["Body"],
    ))
    story.append(_paragraph(
        "The primary contrast was D minus B on independent scorer success, with failures "
        "retained. We averaged matched differences within each base task, then weighted the "
        "96 tasks equally. Percentile intervals used 10,000 bootstrap resamples of complete "
        "base-task clusters within each stratum (seed 20261126, base-task IDs sorted before "
        "resampling). The secondary intervals are exploratory and unadjusted. H2 compares "
        "the median paired D-minus-B latency on reasoning tasks. H3 compares D with C in "
        "assigned fault conditions irrespective of actual trigger reach.",
        styles["Body"],
    ))

    story.append(_paragraph("Results", styles["Heading"]))
    story.append(_paragraph(
        "The table reports success counts by condition, total success, mean episode duration "
        "and mean model tokens. The held-out evaluation comprised 1,344 episodes per arm "
        "and 8,064 episodes across the six arms.",
        styles["Body"],
    ))
    results_rows = [
        ("Arm", "Clean", "Explicit error", "Silent no-op", "Total success", "Mean seconds", "Mean model tokens"),
        ("A", "111/576", "0/384", "0/384", "111/1,344", "1.547", "43.69"),
        ("B", "471/576", "363/384", "0/384", "834/1,344", "2.096", "44.57"),
        ("C", "476/576", "363/384", "0/384", "839/1,344", "2.055", "44.59"),
        ("D", "472/576", "357/384", "363/384", "1,192/1,344", "2.279", "49.83"),
        ("E", "474/576", "366/384", "363/384", "1,203/1,344", "2.286", "49.83"),
        ("F", "471/576", "357/384", "363/384", "1,191/1,344", "2.287", "49.81"),
    ]
    story.append(_table(
        results_rows,
        [12 * mm, 22 * mm, 25 * mm, 23 * mm, 28 * mm, 23 * mm, 28 * mm],
        styles,
    ))
    story.append(Spacer(1, 5))
    story.append(_paragraph(
        "D alone succeeded in 375 matched blocks, B alone in 17, both in 817, and neither "
        "in 135. The primary equal-task estimate was +20.83 percentage points "
        "[18.23, 23.44], above zero and the protocol's provisional five-point threshold [1].",
        styles["Body"],
    ))

    contrast_rows = [
        ("Contrast", "Difference (percentage points)", "95% bootstrap interval"),
        ("C - B", "+0.87", "[-1.04, 2.95]"),
        ("D - F", "+0.17", "[-2.08, 2.60]"),
        ("F - B", "+20.66", "[19.27, 21.88]"),
        ("D - C", "+19.97", "[18.23, 21.35]"),
        ("E - D", "+0.87", "[0.17, 1.91]"),
        ("(D - F) - (C - B)", "-0.69", "[-1.91, 0.35]"),
    ]
    story.append(_paragraph("Secondary contrasts", styles["Subheading"]))
    story.append(_table(contrast_rows, [42 * mm, 55 * mm, 58 * mm], styles))
    story.append(Spacer(1, 5))
    story.append(_paragraph(
        "Assigned-fault D - C success (H3) was +46.48 points [43.36, 48.83]. Faults were "
        "injected in every assigned tool-fault episode for B through F. The H2 median paired "
        "difference was -47 milliseconds [-78, -31]. On all episodes, D used more time and "
        "generated tokens on average than B. The sum of episode durations was 4 hours "
        "41 minutes 7 seconds. Eighteen A episodes reached the per-response generation cap "
        "and were counted as failures. No episode was recorded as a timeout.",
        styles["Body"],
    ))
    story.append(_paragraph(
        "The structural verifier accepted 69 independently failed episodes in D, 60 in E "
        "and 69 in F. The log recorded zero model-authored structured success claims, so "
        "the conditional false-claim rate has a zero denominator. Verification acceptance "
        "and model claims are reported separately.",
        styles["Body"],
    ))

    story.append(_paragraph("Discussion", styles["Heading"]))
    story.append(_paragraph(
        "The largest benefit appeared under the silent no-op. Explicit errors already "
        "provided actionable feedback to B and C, and D had a slightly lower raw success "
        "rate than B in that condition. The combined gate-and-repair contrasts show a larger "
        "benefit than the routing-specific contrasts in this design. None of the reasoning "
        "episodes used the optional read offered to the fixed-route arms, which limits what "
        "the routing comparisons reveal about environments where an agent actively uses "
        "tools in such tasks.",
        styles["Body"],
    ))
    story.append(_paragraph(
        "The benchmark uses generated, related task templates, simulated local tools and a "
        "single model configuration. The confidence interval quantifies uncertainty under "
        "this benchmark's resampling design. Generalization to other models, workloads and "
        "real-world tools requires further evaluation. A structurally valid file can contain "
        "an incorrect answer, as shown by the independent scorer failures among "
        "controller-accepted episodes. The structured success action was unused, which "
        "limits assessment of explicit completion claims. The automated completion rule "
        "and the shared resource accounting are part of the evaluated implementation.",
        styles["Body"],
    ))

    story.append(_paragraph("Reproducibility and availability", styles["Heading"]))
    story.append(_paragraph(
        "The companion archive contains the log, matched schedule, runner sources, analysis "
        "script and machine-readable results. The archive also includes the original "
        "machine-generated freeze manifest. The analysis validates each recorded episode "
        "against the schedule and verifies the manifest identifier, source hashes, task "
        "definitions and schedule. A complete hardware and operating-system inventory was "
        "unavailable for this draft. The original protocol remains the source for the "
        "prospective hypotheses and design [1].",
        styles["Body"],
    ))

    story.append(_paragraph("References", styles["Heading"]))
    story.append(Paragraph(
        '[1] Adra, K. (2026). <i>' + escape(PROTOCOL_TITLE) +
        '</i> (Version 1.7). Zenodo. '
        f'<link href="https://doi.org/{PROTOCOL_DOI}" color="#26383D">'
        f'https://doi.org/{PROTOCOL_DOI}</link>.',
        styles["Reference"],
    ))

    def draw_page(canvas, document):
        canvas.saveState()
        width, height = A4
        canvas.setStrokeColor(colors.HexColor("#D7DDE0"))
        canvas.setLineWidth(0.5)
        canvas.line(18 * mm, height - 14 * mm, width - 18 * mm, height - 14 * mm)
        canvas.setFont("Helvetica-Bold", 7)
        canvas.setFillColor(colors.HexColor("#46565B"))
        canvas.drawString(18 * mm, height - 11 * mm, "ACO-LLM  /  HELD-OUT EVALUATION")
        canvas.setFont("Helvetica", 7)
        canvas.drawRightString(width - 18 * mm, 10 * mm, f"Kasem Adra  ·  {document.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return output_path


if __name__ == "__main__":
    generate(Path("dist/files/aco-llm-results.pdf"))
