from io import BytesIO

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pypdf import PdfReader
from pypdf.errors import PdfReadError

"""
File handling functions.
Raises ValueError in case of invalid data.

- extract_study_material_text: picks the right extractor based on the file extension.
- extract_pdf_text: extracts available text out of a PDF file.
- extract_pptx_text: extracts slide text and speaker notes out of a PowerPoint (.pptx) file.
"""

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_PDF_SIZE = MAX_FILE_SIZE


def extract_study_material_text(file):
    """
    Extracts text from an uploaded study material file (PDF or PowerPoint).
    """
    filename = (file.filename or "").lower()

    if filename.endswith(".pdf"):
        return extract_pdf_text(file)
    if filename.endswith(".pptx"):
        return extract_pptx_text(file)
    if filename.endswith(".ppt"):
        raise ValueError(
            "Old PowerPoint files (.ppt) are not supported. Save the file as .pptx and try again."
        )
    raise ValueError("Unsupported file type. Upload a PDF (.pdf) or PowerPoint (.pptx) file.")


def _read_upload(file, file_label):
    """
    Reads the uploaded file into memory, checking that it is not empty or too large.
    """
    # Read first limit+1 bytes
    content = file.read(MAX_FILE_SIZE + 1)

    if not content:
        raise ValueError(f"{file_label} file must not be empty.")
    if len(content) > MAX_FILE_SIZE:
        raise ValueError(f"{file_label} file must be 10 MB or smaller.")

    return content


def extract_pdf_text(file):
    """
    Reads PDF file and extracts available text. Does not handle images, encrypted files,
    or files exceeding set maximum size.
    """
    content = _read_upload(file, "PDF")

    if not content.startswith(b"%PDF-"):
        raise ValueError("Uploaded file is not a valid PDF.")

    try:
        reader = PdfReader(BytesIO(content), strict=False) # Allow formatting issues
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF files are not supported.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except PdfReadError as error:
        raise ValueError("Unable to read the uploaded PDF.") from error

    if not text:
        raise ValueError("This PDF has no extractable text. Scanned PDFs are not supported.")

    return text


def _shape_text(shape):
    """
    Returns the text lines of a slide shape: text boxes, tables and grouped shapes.
    Pictures and charts are skipped.
    """
    if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
        lines = []
        for child in shape.shapes:
            lines.extend(_shape_text(child))
        return lines

    if shape.has_text_frame:
        text = shape.text_frame.text.strip()
        return [text] if text else []

    if shape.has_table:
        lines = []
        for row in shape.table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
        return lines

    return []


def extract_pptx_text(file):
    """
    Reads PowerPoint (.pptx) file and extracts the text of each slide and its speaker notes.
    Does not handle images, charts, password-protected files, old .ppt files,
    or files exceeding set maximum size.
    """
    content = _read_upload(file, "PowerPoint")

    # .pptx files are ZIP packages. Old .ppt and password-protected files are not.
    if not content.startswith(b"PK"):
        raise ValueError(
            "Uploaded file is not a valid PowerPoint (.pptx) file. "
            "Password-protected files are not supported."
        )

    try:
        presentation = Presentation(BytesIO(content))
    except Exception as error:
        raise ValueError("Unable to read the uploaded PowerPoint file.") from error

    slides = []
    for number, slide in enumerate(presentation.slides, start=1):
        lines = []
        for shape in slide.shapes:
            lines.extend(_shape_text(shape))

        if slide.has_notes_slide:
            notes_frame = slide.notes_slide.notes_text_frame
            notes = notes_frame.text.strip() if notes_frame else ""
            if notes:
                lines.append(f"Speaker notes: {notes}")

        if lines:
            slides.append(f"Slide {number}:\n" + "\n".join(lines))

    text = "\n\n".join(slides).strip()

    if not text:
        raise ValueError(
            "This PowerPoint has no extractable text. Slides with only images are not supported."
        )

    return text
