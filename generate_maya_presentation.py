# -*- coding: utf-8 -*-
"""Generate AI Medicaid Assist presentation (under 10 slides, detailed)."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

NAVY = RGBColor(0x0B, 0x3A, 0x6E)
NAVY_DEEP = RGBColor(0x07, 0x2A, 0x52)
BLUE = RGBColor(0x1A, 0x5F, 0xAD)
CYAN = RGBColor(0x0E, 0x74, 0x9A)
SOFT = RGBColor(0xE8, 0xF1, 0xFB)
INK = RGBColor(0x1C, 0x24, 0x30)
MUTED = RGBColor(0x5B, 0x67, 0x77)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
OK = RGBColor(0x0F, 0x76, 0x6E)
LINE = RGBColor(0xD0, 0xDB, 0xE7)
WARM = RGBColor(0xF7, 0xFA, 0xFC)

OUT = Path(__file__).resolve().parent / "AI_Medicaid_Assist_Presentation.pptx"
TOTAL = 9


def _run(p, text, size=16, bold=False, color=INK):
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = "Calibri"
    return run


def _fill(shape, color):
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()


def _stroke(shape, color=LINE, width=1):
    shape.line.color.rgb = color
    shape.line.width = Pt(width)


def _rect(slide, l, t, w, h, fill, stroke=None):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, l, t, w, h)
    _fill(s, fill)
    if stroke:
        _stroke(s, stroke)
    return s


def _round(slide, l, t, w, h, fill, stroke=LINE, adj=0.1):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, l, t, w, h)
    _fill(s, fill)
    if stroke:
        _stroke(s, stroke)
    try:
        s.adjustments[0] = adj
    except Exception:
        pass
    return s


def _tb(slide, l, t, w, h):
    box = slide.shapes.add_textbox(l, t, w, h)
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    return tf


def _header(slide, title, subtitle=""):
    _rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(1.05), NAVY)
    _rect(slide, Inches(0), Inches(1.05), Inches(13.333), Inches(0.07), CYAN)
    tf = _tb(slide, Inches(0.55), Inches(0.18), Inches(10.2), Inches(0.8))
    p = tf.paragraphs[0]
    _run(p, title, size=24, bold=True, color=WHITE)
    if subtitle:
        p2 = tf.add_paragraph()
        _run(p2, subtitle, size=11, color=SOFT)
    brand = _tb(slide, Inches(9.7), Inches(0.32), Inches(3.2), Inches(0.5))
    p = brand.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    _run(p, "AI Medicaid Assist", size=12, bold=True, color=SOFT)


def _footer(slide, page):
    _rect(slide, Inches(0), Inches(7.15), Inches(13.333), Inches(0.35), WARM)
    tf = _tb(slide, Inches(0.55), Inches(7.2), Inches(10), Inches(0.28))
    p = tf.paragraphs[0]
    _run(
        p,
        "AI Medicaid Assist  ·  Washington Apple Health / Medicare Savings Program",
        size=10,
        color=MUTED,
    )
    n = _tb(slide, Inches(11.5), Inches(7.2), Inches(1.3), Inches(0.28))
    p = n.paragraphs[0]
    p.alignment = PP_ALIGN.RIGHT
    _run(p, f"{page}  |  {TOTAL}", size=10, color=MUTED)


def _bg(slide):
    _rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(7.5), WARM)


def _bullets(tf, items, size=13, gap=8, color=INK, bullet="•"):
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        _run(p, f"{bullet}  {item}", size=size, color=color)


def slide_title(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(7.5), NAVY_DEEP)
    _rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(7.5), CYAN)
    _rect(slide, Inches(0), Inches(5.55), Inches(13.333), Inches(1.95), NAVY)

    tf = _tb(slide, Inches(0.75), Inches(1.55), Inches(11.8), Inches(3.5))
    p = tf.paragraphs[0]
    _run(p, "AI Medicaid Assist", size=42, bold=True, color=WHITE)
    p2 = tf.add_paragraph()
    p2.space_before = Pt(10)
    _run(
        p2,
        "Outbound voice AI for Washington Apple Health renewal outreach",
        size=20,
        color=SOFT,
    )
    p3 = tf.add_paragraph()
    p3.space_before = Pt(14)
    _run(
        p3,
        "Helps members complete Medicare Savings / Apple Health renewals on Washington Connection\n"
        "with consent-first AI, three completion paths, live-agent escalation, and SMS callbacks.",
        size=14,
        color=WHITE,
    )

    chips = [
        "AI consent gate",
        "Renewal triage",
        "Live agent transfer",
        "AI guide",
        "AI form filler",
        "SMS + reports",
    ]
    for i, chip in enumerate(chips):
        left = Inches(0.75 + (i % 3) * 4.0)
        top = Inches(5.8 + (i // 3) * 0.55)
        _round(slide, left, top, Inches(3.7), Inches(0.42), NAVY_DEEP, stroke=CYAN, adj=0.2)
        tf = _tb(slide, left + Inches(0.12), top + Inches(0.05), Inches(3.45), Inches(0.32))
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        _run(p, chip, size=12, bold=True, color=WHITE)


def slide_problem_solution(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "Why AI Medicaid Assist",
        "Coverage risk is high when renewal outreach cannot scale with care",
    )

    _round(slide, Inches(0.45), Inches(1.3), Inches(6.1), Inches(5.5), WHITE)
    _rect(slide, Inches(0.45), Inches(1.3), Inches(6.1), Inches(0.5), BLUE)
    tf = _tb(slide, Inches(0.7), Inches(1.38), Inches(5.6), Inches(0.35))
    _run(tf.paragraphs[0], "What breaks without it", size=15, bold=True, color=WHITE)
    tf = _tb(slide, Inches(0.7), Inches(2.0), Inches(5.6), Inches(4.5))
    _bullets(
        tf,
        [
            "Washington Connection renewals are long multi-page applications",
            "Members miss calls, hang up mid-help, or get stuck on complex screens",
            "Live agents cannot personally dial and walk every member through",
            "“Already renewed” members still consume agent time if not triaged",
            "Missed outreach often ends with no callback preference captured",
            "Leaders lack a single view of transfers, drop-offs, SMS, and callbacks",
        ],
        size=12,
        gap=9,
    )

    _round(slide, Inches(6.8), Inches(1.3), Inches(6.1), Inches(5.5), WHITE)
    _rect(slide, Inches(6.8), Inches(1.3), Inches(6.1), Inches(0.5), OK)
    tf = _tb(slide, Inches(7.05), Inches(1.38), Inches(5.6), Inches(0.35))
    _run(tf.paragraphs[0], "What AI Medicaid Assist adds", size=15, bold=True, color=WHITE)
    tf = _tb(slide, Inches(7.05), Inches(2.0), Inches(5.6), Inches(4.5))
    _bullets(
        tf,
        [
            "Places outbound renewal calls with clear AI + recording disclosure",
            "Confirms identity, then asks AI consent before any form help",
            "Triages already-renewed members and ends those calls politely",
            "Offers live agent, AI guide, or AI form filler based on preference",
            "Texts Washington Connection link and reconnect SMS when needed",
            "Captures callback windows and shows outcomes in reporting",
        ],
        size=12,
        gap=9,
    )
    _footer(slide, page)


def slide_workflow(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "End-to-End Workflow",
        "Every call follows the same disciplined sequence before help begins",
    )

    steps = [
        (
            "01",
            "Place outreach",
            "Staff starts the call with member name and live-agent phone for safe handoff routing.",
        ),
        (
            "02",
            "Greet & identify",
            "Introduce AI Medicaid Assist, disclose recording, confirm the right person is on the line.",
        ),
        (
            "03",
            "AI consent",
            "Ask if they are comfortable continuing with AI. No → immediate live-agent transfer.",
        ),
        (
            "04",
            "Renewal check",
            "Ask whether Apple Health renewal is already done on Washington Connection.",
        ),
        (
            "05",
            "Choose help path",
            "If not renewed: live agent, AI step-by-step guide, or AI form filler with review.",
        ),
        (
            "06",
            "Complete or reconnect",
            "Finish on the chosen path — or send SMS follow-up and capture a callback window.",
        ),
    ]
    for i, (num, title, desc) in enumerate(steps):
        col = i % 3
        row = i // 3
        left = Inches(0.45 + col * 4.2)
        top = Inches(1.3 + row * 2.75)
        _round(slide, left, top, Inches(4.0), Inches(2.5), WHITE)
        _rect(slide, left, top, Inches(0.12), Inches(2.5), CYAN if row == 0 else OK)
        tf = _tb(slide, left + Inches(0.3), top + Inches(0.25), Inches(3.5), Inches(2.05))
        p = tf.paragraphs[0]
        _run(p, num, size=18, bold=True, color=BLUE)
        p2 = tf.add_paragraph()
        p2.space_before = Pt(4)
        _run(p2, title, size=16, bold=True, color=NAVY)
        p3 = tf.add_paragraph()
        p3.space_before = Pt(8)
        _run(p3, desc, size=12, color=MUTED)
    _footer(slide, page)


def slide_gates(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "Consent, Renewal & Safe Transfer",
        "Protect trust — then route only when intent is clear",
    )

    cards = [
        (
            "AI consent gate",
            BLUE,
            [
                "Asked immediately after identity",
                "Yes → continue into renewal triage",
                "No / prefer a person → live transfer now",
                "Unclear answers get one clean re-ask",
                "Never force AI on uncomfortable members",
            ],
        ),
        (
            "Renewal triage",
            OK,
            [
                "Only after AI consent yes",
                "Already renewed → thank + end call",
                "Not renewed → present three help options",
                "Stops wasted coaching for completed cases",
                "Feeds “already renewed” reporting",
            ],
        ),
        (
            "Live-agent safety",
            CYAN,
            [
                "Spoken line before connect:",
                "“I'm transferring you to a live agent who will help you. Please stay on the line.”",
                "Server checks live transcript before unlock",
                "Consent “yes” never triggers transfer",
                "Mid-guide requests confirm once, then transfer",
            ],
        ),
    ]
    for i, (title, color, bullets) in enumerate(cards):
        left = Inches(0.45 + i * 4.2)
        _round(slide, left, Inches(1.3), Inches(4.0), Inches(5.5), WHITE)
        _rect(slide, left, Inches(1.3), Inches(4.0), Inches(0.55), color)
        tf = _tb(slide, left + Inches(0.2), Inches(1.4), Inches(3.6), Inches(0.4))
        _run(tf.paragraphs[0], title, size=14, bold=True, color=WHITE)
        tf = _tb(slide, left + Inches(0.25), Inches(2.05), Inches(3.5), Inches(4.5))
        _bullets(tf, bullets, size=12, gap=10)
    _footer(slide, page)


def slide_three_paths(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "Three Help Paths in Detail",
        "One conversation — three ways to finish the Washington Connection application",
    )

    paths = [
        (
            "01  Live agent",
            BLUE,
            [
                "Best for AI decline or complex cases",
                "Immediate warm handoff after acknowledgment",
                "Uses the live-agent number set for that call",
                "Can also escalate mid-guide if member asks",
                "Keeps human support one step away",
            ],
        ),
        (
            "02  AI guide",
            CYAN,
            [
                "Assistant coaches; member types",
                "Can text the Washington Connection link",
                "One field / action per turn for clarity",
                "Aware of MSP / Apple Health page flow",
                "Handles key screens: Apply → ZIP → Your Needs → household → income → review → submit",
            ],
        ),
        (
            "03  AI form filler",
            OK,
            [
                "AI enters answers into the application",
                "Member reviews filled information",
                "Cuts typing burden on long forms",
                "Faster path when members want speed",
                "Still supports live-agent escape if needed",
            ],
        ),
    ]
    for i, (title, color, bullets) in enumerate(paths):
        left = Inches(0.45 + i * 4.2)
        _round(slide, left, Inches(1.3), Inches(4.0), Inches(5.5), WHITE)
        _rect(slide, left, Inches(1.3), Inches(4.0), Inches(0.7), color)
        tf = _tb(slide, left + Inches(0.2), Inches(1.42), Inches(3.6), Inches(0.5))
        _run(tf.paragraphs[0], title, size=15, bold=True, color=WHITE)
        tf = _tb(slide, left + Inches(0.25), Inches(2.2), Inches(3.5), Inches(4.3))
        _bullets(tf, bullets, size=12, gap=11)
    _footer(slide, page)


def slide_form_filler_and_guide(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "AI Guide & AI Form Filler — How Completion Works",
        "Both paths keep the member involved; they differ in who types",
    )

    # Left: AI guide detail
    _round(slide, Inches(0.45), Inches(1.3), Inches(6.1), Inches(5.5), WHITE)
    _rect(slide, Inches(0.45), Inches(1.3), Inches(6.1), Inches(0.5), CYAN)
    tf = _tb(slide, Inches(0.7), Inches(1.38), Inches(5.6), Inches(0.35))
    _run(tf.paragraphs[0], "AI guide — coach while they type", size=14, bold=True, color=WHITE)
    tf = _tb(slide, Inches(0.7), Inches(2.0), Inches(5.6), Inches(4.5))
    _bullets(
        tf,
        [
            "Ask if they already have the Washington Connection link",
            "Text the link only when they ask / do not have it",
            "Guide Apply Now, account popups, introduction, ZIP, and Your Needs",
            "On Your Needs: Medicare Savings Program checkbox + Attention eligibility",
            "Continue household, contact, income, deductions, review, e-sign, submit",
            "Wait for “done / next / finished” before advancing — no rushing",
            "If they ask for a person mid-way, confirm once, then transfer",
        ],
        size=12,
        gap=8,
    )

    # Right: form filler stages
    _round(slide, Inches(6.8), Inches(1.3), Inches(6.1), Inches(5.5), WHITE)
    _rect(slide, Inches(6.8), Inches(1.3), Inches(6.1), Inches(0.5), OK)
    tf = _tb(slide, Inches(7.05), Inches(1.38), Inches(5.6), Inches(0.35))
    _run(tf.paragraphs[0], "AI form filler — enter + review", size=14, bold=True, color=WHITE)
    stages = [
        ("1. Collect", "Gather answers conversationally on the call"),
        ("2. Fill", "Enter information into application screens"),
        ("3. Review", "Member reviews entries before continuing"),
        ("4. Submit", "Guide review, signature, tracking confirmation"),
    ]
    tf = _tb(slide, Inches(7.05), Inches(2.0), Inches(5.6), Inches(3.2))
    for i, (t, b) in enumerate(stages):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(6 if i else 0)
        _run(p, t, size=13, bold=True, color=NAVY)
        p2 = tf.add_paragraph()
        p2.space_after = Pt(6)
        _run(p2, b, size=12, color=MUTED)
    tf = _tb(slide, Inches(7.05), Inches(5.5), Inches(5.6), Inches(1.0))
    p = tf.paragraphs[0]
    _run(
        p,
        "Result: faster completion for members who struggle with typing, without removing oversight.",
        size=12,
        bold=True,
        color=INK,
    )
    _footer(slide, page)


def slide_ops(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "SMS Reconnect, Callbacks & Reporting",
        "Operational continuity when the call does not finish on the first try",
    )

    _round(slide, Inches(0.45), Inches(1.3), Inches(4.1), Inches(5.5), WHITE)
    _rect(slide, Inches(0.45), Inches(1.3), Inches(4.1), Inches(0.5), CYAN)
    tf = _tb(slide, Inches(0.65), Inches(1.38), Inches(3.7), Inches(0.35))
    _run(tf.paragraphs[0], "When SMS fires", size=14, bold=True, color=WHITE)
    tf = _tb(slide, Inches(0.65), Inches(2.0), Inches(3.7), Inches(4.5))
    _bullets(
        tf,
        [
            "Missed / no answer / busy",
            "Call declined or voicemail",
            "Connected then dropped mid-help",
            "Includes how-to / reconnect context",
            "One follow-up per call (deduped)",
        ],
        size=12,
        gap=10,
    )

    _round(slide, Inches(4.75), Inches(1.3), Inches(4.1), Inches(5.5), WHITE)
    _rect(slide, Inches(4.75), Inches(1.3), Inches(4.1), Inches(0.5), BLUE)
    tf = _tb(slide, Inches(4.95), Inches(1.38), Inches(3.7), Inches(0.35))
    _run(tf.paragraphs[0], "Callback capture", size=14, bold=True, color=WHITE)
    tf = _tb(slide, Inches(4.95), Inches(2.0), Inches(3.7), Inches(4.5))
    _bullets(
        tf,
        [
            "Reply 1 → Morning (9am–12pm)",
            "Reply 2 → Afternoon (12pm–5pm)",
            "Reply 3 → Evening (5pm–8pm)",
            "Reply CALL → Anytime",
            "Stored on the call record + confirmation text",
        ],
        size=12,
        gap=10,
    )

    _round(slide, Inches(9.05), Inches(1.3), Inches(3.8), Inches(5.5), WHITE)
    _rect(slide, Inches(9.05), Inches(1.3), Inches(3.8), Inches(0.5), NAVY)
    tf = _tb(slide, Inches(9.25), Inches(1.38), Inches(3.4), Inches(0.35))
    _run(tf.paragraphs[0], "What reports show", size=14, bold=True, color=WHITE)
    tf = _tb(slide, Inches(9.25), Inches(2.0), Inches(3.4), Inches(4.5))
    _bullets(
        tf,
        [
            "Total calls & connect rate",
            "Transfers & mid-call drops",
            "Already renewed count",
            "Follow-up SMS volume",
            "Callbacks by time window",
            "Per-call outcome + transcript preview",
        ],
        size=12,
        gap=9,
    )
    _footer(slide, page)


def slide_impact(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _bg(slide)
    _header(
        slide,
        "Positive Impact",
        "Member experience, agent capacity, and operational visibility",
    )

    impacts = [
        (
            "Members",
            OK,
            [
                "Choose human help, guided typing, or AI form filler",
                "Never forced into AI — live path always available",
                "Less abandonment on a complex benefits website",
                "Missed calls still get a reconnect + preferred callback time",
            ],
        ),
        (
            "Agents & staff",
            BLUE,
            [
                "AI handles greeting, consent, and renewal triage",
                "Agents focus on transfers and harder cases",
                "Fewer wasted conversations with already-renewed members",
                "Clear destination routing for each outreach call",
            ],
        ),
        (
            "Program leaders",
            CYAN,
            [
                "See funnel health in one report view",
                "Track SMS recovery and callback demand",
                "Consistent scripts and disclosure every call",
                "Scale renewal outreach without linear headcount growth",
            ],
        ),
    ]
    for i, (title, color, bullets) in enumerate(impacts):
        left = Inches(0.45 + i * 4.2)
        _round(slide, left, Inches(1.3), Inches(4.0), Inches(5.5), WHITE)
        _rect(slide, left, Inches(1.3), Inches(4.0), Inches(0.55), color)
        tf = _tb(slide, left + Inches(0.2), Inches(1.4), Inches(3.6), Inches(0.4))
        _run(tf.paragraphs[0], title, size=15, bold=True, color=WHITE)
        tf = _tb(slide, left + Inches(0.25), Inches(2.1), Inches(3.5), Inches(4.4))
        _bullets(tf, bullets, size=12, gap=11)
    _footer(slide, page)


def slide_close(prs, page):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(7.5), NAVY_DEEP)
    _rect(slide, Inches(0), Inches(0), Inches(0.18), Inches(7.5), CYAN)

    tf = _tb(slide, Inches(0.8), Inches(1.4), Inches(11.6), Inches(2.2))
    p = tf.paragraphs[0]
    _run(p, "AI Medicaid Assist", size=34, bold=True, color=WHITE)
    p2 = tf.add_paragraph()
    p2.space_before = Pt(12)
    _run(
        p2,
        "Consent-first outreach that triages renewals, offers three ways to complete,\nand closes the loop with live-agent transfer, SMS callbacks, and clear reporting.",
        size=16,
        color=SOFT,
    )

    checklist = [
        "AI consent + recording disclosure",
        "Already-renewed triage",
        "Live agent handoff with stay-on-the-line acknowledgment",
        "AI guide across Washington Connection screens",
        "AI form filler with member review",
        "Missed / mid-call SMS + 1/2/3/CALL callbacks",
        "Supervisor reports for outcomes and outreach",
    ]
    for i, item in enumerate(checklist):
        col = i % 2
        row = i // 2
        left = Inches(0.8 + col * 6.1)
        top = Inches(3.9 + row * 0.55)
        tf = _tb(slide, left, top, Inches(5.8), Inches(0.45))
        p = tf.paragraphs[0]
        _run(p, f"✓  {item}", size=13, color=WHITE)

    tf = _tb(slide, Inches(0.8), Inches(6.7), Inches(11.5), Inches(0.4))
    p = tf.paragraphs[0]
    _run(
        p,
        f"{page}  |  {TOTAL}     Washington Apple Health / Medicare Savings Program renewal outreach",
        size=11,
        color=SOFT,
    )


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    slide_title(prs)
    slide_problem_solution(prs, 2)
    slide_workflow(prs, 3)
    slide_gates(prs, 4)
    slide_three_paths(prs, 5)
    slide_form_filler_and_guide(prs, 6)
    slide_ops(prs, 7)
    slide_impact(prs, 8)
    slide_close(prs, 9)

    prs.save(OUT)
    return OUT


if __name__ == "__main__":
    path = build()
    print(f"Wrote {path}")
