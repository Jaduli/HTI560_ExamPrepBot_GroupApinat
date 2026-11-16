from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PDF_SIZE = 10 * 1024 * 1024


def extract_pdf_text(file):
    content = file.read(MAX_PDF_SIZE + 1)

    if not content:
        raise ValueError("PDF file must not be empty.")
    if len(content) > MAX_PDF_SIZE:
        raise ValueError("PDF file must be 10 MB or smaller.")
    if not content.startswith(b"%PDF-"):
        raise ValueError("Uploaded file is not a valid PDF.")

    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF files are not supported.")
        text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    except PdfReadError as error:
        raise ValueError("Unable to read the uploaded PDF.") from error

    if not text:
        raise ValueError("This PDF has no extractable text. Scanned PDFs are not supported.")

    return text
