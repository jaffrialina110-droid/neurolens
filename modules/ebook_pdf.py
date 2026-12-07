"""Isolated PDF generation helpers for the NeuroLens eBook Studio."""

from html import escape
from io import BytesIO


def build_ebook_pdf(title, chapters, display_name):
    """Build a PDF and return its bytes.

    User-provided text is escaped before it is passed to ReportLab's
    paragraph markup parser, preventing accidental or injected markup.
    """
    # Bound export work so unexpectedly large or malformed stored records
    # cannot consume unbounded memory while building an in-memory PDF.
    if type(title) is not str or len(title) > 500:
        raise ValueError("The eBook title is invalid or too long.")
    if type(display_name) is not str or len(display_name) > 200:
        raise ValueError("The display name is invalid or too long.")
    if type(chapters) not in (list, tuple) or len(chapters) > 200:
        raise ValueError("The eBook contains too many chapters to export at once.")

    total_characters = len(title) + len(display_name)
    for chapter in chapters:
        if type(chapter) is not dict:
            raise ValueError("The eBook contains an invalid chapter.")
        chapter_title = chapter.get("title")
        chapter_content = chapter.get("content")
        if (
            type(chapter_title) is not str
            or type(chapter_content) is not str
            or len(chapter_title) > 500
            or len(chapter_content) > 500_000
        ):
            raise ValueError("A chapter is invalid or too large to export.")
        total_characters += len(chapter_title) + len(chapter_content)
        if total_characters > 2_000_000:
            raise ValueError("The eBook is too large to export in one PDF.")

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
    # Set only intentional document metadata; never copy chapter text into
    # PDF metadata fields. These values are also visible in the document body.
    document.title = title
    document.author = display_name
    document.subject = "Personal eBook created in NeuroLens"
    document.creator = "NeuroLens"

    styles = getSampleStyleSheet()

    story = [
        Paragraph(escape(title), styles["Title"]),
        Spacer(1, 20),
        Paragraph(
            "Created in NeuroLens by " + escape(display_name),
            styles["Normal"],
        ),
        Spacer(1, 30),
    ]

    for chapter in chapters:
        chapter_title = escape(chapter["title"])
        chapter_content = escape(chapter["content"]).replace("\n", "<br/>")
        story.append(Paragraph(chapter_title, styles["Heading1"]))
        story.append(Spacer(1, 12))
        story.append(Paragraph(chapter_content, styles["BodyText"]))
        story.append(Spacer(1, 25))

    document.build(story)
    output.seek(0)
    return output.getvalue()
