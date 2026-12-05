import re
from collections import Counter

# ~2,000 tokens per chunk leaves plenty of headroom under Groq's 8K TPM limit
# for system instructions, previous question stems, reasoning, and output JSON.
DEFAULT_MAX_CHUNK_CHARS = 8_000
DEFAULT_OVERLAP_CHARS = 250
DEFAULT_MAX_CHUNKS_PER_RUN = 3

_PAGE_NUMBER_RE = re.compile(
    r"^\s*(?:page\s*)?\d+(?:\s*(?:of|/)\s*\d+)?\s*$|^\s*[-–—]\s*\d+\s*[-–—]\s*$",
    re.IGNORECASE,
)
_REFERENCES_HEADING_RE = re.compile(
    r"^\s*(?:references|bibliography|works\s+cited|sources)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def clean_study_text(raw_text: str) -> str:
    """Remove low-value PDF/PPTX noise before sending text to the AI."""
    if not raw_text:
        return ""

    # Normalize line endings and strip non-printable control characters
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]

    # Detect repeated short lines (running headers, footers, slide deck titles)
    short_line_counts = Counter(
        line for line in lines if 2 <= len(line) <= 80 and not line.endswith(".")
    )
    repeated_boilerplate = {
        line for line, count in short_line_counts.items() if count >= 3
    }

    cleaned_lines: list[str] = []
    for line in lines:
        if not line:
            cleaned_lines.append("")
            continue
        if _PAGE_NUMBER_RE.match(line):
            continue
        if line in repeated_boilerplate:
            continue
        cleaned_lines.append(line)

    text = "\n".join(cleaned_lines)

    # Collapse 3+ consecutive newlines into a single paragraph break
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    # Drop trailing References / Bibliography if it appears in the final 35% of the doc
    cutoff_start = int(len(text) * 0.65)
    match = _REFERENCES_HEADING_RE.search(text, pos=cutoff_start)
    if match:
        text = text[: match.start()].rstrip()

    return text


def _split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split an oversized paragraph on sentence boundaries, then hard-split if needed."""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    parts: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                parts.append(current)
                current = ""
            for i in range(0, len(sentence), max_chars):
                parts.append(sentence[i : i + max_chars])
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                parts.append(current)
            current = sentence

    if current:
        parts.append(current)

    return parts


def chunk_text(
    text: str,
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[str]:
    """Split cleaned text into paragraph-aware chunks with small trailing overlap."""
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    units: list[str] = []
    for paragraph in paragraphs:
        if len(paragraph) <= max_chars:
            units.append(paragraph)
        else:
            units.extend(_split_long_paragraph(paragraph, max_chars))

    chunks: list[str] = []
    current = ""

    for unit in units:
        candidate = f"{current}\n\n{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
                tail = current[-overlap_chars:].lstrip() if overlap_chars > 0 else ""
                combined = f"{tail}\n\n{unit}" if tail else unit
                current = combined if len(combined) <= max_chars else unit
            else:
                current = unit

    if current:
        chunks.append(current)

    return chunks


def select_representative_chunks(
    chunks: list[str],
    max_chunks: int = DEFAULT_MAX_CHUNKS_PER_RUN,
) -> list[str]:
    """Pick evenly spaced chunks across the document when a file is very large."""
    if len(chunks) <= max_chunks:
        return chunks
    if max_chunks == 1:
        return [chunks[0]]

    step = (len(chunks) - 1) / (max_chunks - 1)
    indices = [round(i * step) for i in range(max_chunks)]
    return [chunks[i] for i in indices]
