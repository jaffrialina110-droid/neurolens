"""Isolated PDF generation helpers for the NeuroLens eBook Studio."""

from html import escape
from io import BytesIO


def build_ebook_pdf(title, chapters, display_name):
    """Build a PDF and return its bytes.

    User-provided text is escaped before it is passed to ReportLab's
    paragraph markup parser, preventing accidental or injected markup.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=0.7 * inch,
        leftMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
    )
    styles = getSampleStyleSheet()

    story = [
        Paragraph(escape(str(title)), styles["Title"]),
        Spacer(1, 20),
        Paragraph(
            "Created in NeuroLens by " + escape(str(display_name)),
            styles["Normal"],
        ),
        Spacer(1, 30),
    ]

    for chapter in chapters:
        chapter_title = escape(str(chapter["title"]))
        chapter_content = escape(str(chapter["content"])).replace("\n", "<br/>")
        story.append(Paragraph(chapter_title, styles["Heading1"]))
        story.append(Spacer(1, 12))
        story.append(Paragraph(chapter_content, styles["BodyText"]))
        story.append(Spacer(1, 25))

    document.build(story)
    output.seek(0)
    return output.getvalue()
