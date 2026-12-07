"""The downloadable report: every round, the rubric scores and the grader's notes."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from simulation import services
from simulation.models import AgentMove

DSU_BLUE = colors.HexColor("#003DA5")


def text(value):
    """Student and agent text, safe to put inside a Paragraph."""
    return escape(str(value)).replace("\n", "<br/>")


def shown(score):
    return "-" if score is None else str(score)


def build(run):
    """Returns the PDF as bytes."""
    data = services.results(run)
    styles = getSampleStyleSheet()
    title = ParagraphStyle("Title", parent=styles["Title"], textColor=DSU_BLUE, alignment=0)
    heading = ParagraphStyle("Heading", parent=styles["Heading2"], textColor=DSU_BLUE)
    label = ParagraphStyle("Label", parent=styles["Heading4"], spaceAfter=2)
    body = styles["BodyText"]
    small = ParagraphStyle("Small", parent=body, fontSize=8, textColor=colors.grey)

    agents = run.agents
    names = ["You"] + [AgentMove.Agent(agent).label for agent in agents]
    keys = ["you"] + list(agents)

    story = [
        Paragraph("DSU Policy Lab simulation report", title),
        Paragraph(text(run.scenario.title), styles["Heading3"]),
        Paragraph(
            f"{text(run.user.email)} &middot; finished {run.finished_at:%B %d, %Y %H:%M} UTC", small),
        Spacer(1, 0.15 * inch),
        Paragraph(text(data["summary"]), body),
        Spacer(1, 0.1 * inch),
        Paragraph("Scores by round", heading),
    ]

    rows = [["Round"] + names]
    rows += [[f"Round {row['number']}"] + [shown(row[key]) for key in keys] for row in data["rounds"]]
    rows.append(["Average"] + [shown(data["averages"][key]) for key in keys])
    table = Table(rows, hAlign="LEFT", colWidths=[1.2 * inch] + [1.3 * inch] * len(names))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), DSU_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
    ]))
    story += [table, Paragraph("How you scored on the rubric", heading)]

    rubric = [["Criterion", "Score", ""]] + [[c["name"], shown(c["score"]), c["note"]] for c in data["criteria"]]
    rubric_table = Table(rubric, hAlign="LEFT", colWidths=[2.6 * inch, 0.8 * inch, 2 * inch])
    rubric_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.grey),
        ("TEXTCOLOR", (2, 1), (2, -1), colors.grey),
    ]))
    story += [rubric_table, Spacer(1, 0.1 * inch), Paragraph(text(data["grader_summary"]), body)]

    scenario_rounds = {r.number: r for r in run.scenario.rounds.all()}
    for play in run.plays.filter(submitted_at__isnull=False).prefetch_related("agent_moves"):
        scenario_round = scenario_rounds.get(play.number)
        story.append(Paragraph(f"Round {play.number}: {text(scenario_round.title if scenario_round else '')}", heading))
        if scenario_round:
            story.append(Paragraph(text(scenario_round.description), body))
        story += [Paragraph(f"Your move (score {shown(play.score)})", label), Paragraph(text(play.move_text), body)]
        story += [Paragraph("Grader's notes", label), Paragraph(text(play.feedback), body)]
        for move in play.agent_moves.all():
            story += [
                Paragraph(f"{move.get_agent_display()} (score {shown(move.score)})", label),
                Paragraph(text(move.text or "No move was returned."), body),
            ]

    story += [
        Spacer(1, 0.25 * inch),
        Paragraph(
            "Demo build: the agents' moves are prepared answers and the grader is a rule-based stand-in, "
            "not an AI model.", small),
    ]

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=letter, title="DSU Policy Lab simulation report",
                      leftMargin=0.9 * inch, rightMargin=0.9 * inch).build(story)
    return buffer.getvalue()
