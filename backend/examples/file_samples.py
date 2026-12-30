"""Original, reproducible coaching documents. The PDF generator is dev-only."""

from io import BytesIO

from reportlab.pdfgen.canvas import Canvas

CALL = "Call early and run the first one hard."
DRILL = (
    ("First run", "Start at the striker's crease.", CALL, "Slide the bat behind the line."),
    None,
    ("Turn for two", "Watch the deep fielder before turning.", CALL, "Check your partner's call."),
)
NOTE = "Pick a gap, play softly and listen for the call."
MARKDOWN = "# Calling\n\n- Face your partner.\n- Listen.\n\n```\nYES / NO\n```\n"


def coaching_pdf(
    pages: tuple[tuple[str, ...] | None, ...] = DRILL, *, title: str = "Running between wickets"
) -> bytes:
    """None draws a field with no text. An empty tuple makes a completely blank page."""
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=(440, 540), invariant=1, pageCompression=1)
    canvas.setTitle(title)
    canvas.setAuthor("VectorSeek")
    for lines in pages:
        if lines is None:
            _field(canvas)
        elif lines:
            canvas.setFillColorRGB(0.07, 0.36, 0.27)
            canvas.rect(38, 460, 42, 5, fill=1, stroke=0)
            canvas.setFont("Helvetica-Bold", 24)
            canvas.drawString(38, 412, lines[0])
            canvas.setFillColorRGB(0.09, 0.16, 0.23)
            canvas.setFont("Helvetica", 13)
            for i, line in enumerate(lines[1:]):
                canvas.drawString(38, 366 - i * 22, line)
        canvas.showPage()
    canvas.save()
    return buffer.getvalue()


def _field(canvas: Canvas) -> None:
    canvas.setFillColorRGB(0.89, 0.96, 0.91)
    canvas.setStrokeColorRGB(0.07, 0.36, 0.27)
    canvas.ellipse(30, 50, 410, 490, fill=1)
    canvas.setDash(4, 3)
    canvas.ellipse(114, 128, 326, 412)
    canvas.setDash()
    canvas.setFillColorRGB(0.94, 0.83, 0.60)
    canvas.rect(202, 212, 36, 116, fill=1)
    for y in (222, 318):
        canvas.line(194, y, 246, y)
    canvas.setFillColorRGB(0.07, 0.36, 0.27)
    for x, y in (
        (220, 367),
        (220, 200),
        (170, 351),
        (108, 285),
        (320, 252),
        (270, 420),
        (125, 179),
        (298, 319),
        (221, 95),
        (79, 208),
        (335, 162),
    ):
        canvas.circle(x, y, 5, fill=1, stroke=0)
    canvas.setFillColorRGB(0.78, 0.25, 0.11)
    for x, y in ((192, 316), (248, 224)):
        canvas.circle(x, y, 6, fill=1, stroke=0)
