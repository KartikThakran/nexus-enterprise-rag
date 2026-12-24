"""Page-local extraction and token-aware sentence packing."""
import re
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from pypdf import PdfReader


def extract(data: bytes, kind: str):
    stream = BytesIO(data)
    if kind == "pdf":
        pdf = PdfReader(stream)
        if pdf.is_encrypted or len(pdf.pages) > 200:
            raise ValueError("Encrypted or oversized PDF")
        for number, page in enumerate(pdf.pages, 1):
            yield number, page.extract_text()
    elif kind == "docx":
        with ZipFile(stream) as archive:
            if sum(f.file_size for f in archive.infolist()) > 40_000_000:
                raise ValueError("Expanded DOCX too large")
        blocks = []
        for item in Document(stream).iter_inner_content():
            if hasattr(item, "rows"):
                blocks.extend(" | ".join(c.text for c in row.cells) for row in item.rows)
            else:
                blocks.append(item.text)
        yield None, "\n".join(blocks)
    elif kind in {"txt", "md", "markdown"}:
        yield None, data.decode("utf-8-sig")
    else:
        raise ValueError("Unsupported format")


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def chunks(pages, tokenizer, budget=180):
    total = 0
    for page, text in pages:
        total += len(text)
        if total > 500_000 or "\0" in text:
            raise ValueError("Invalid or oversized text")
        group, size = [], 0
        for sentence in sentences(text):
            # Split exceptionally long lines at original character offsets.
            offsets = tokenizer(sentence, add_special_tokens=False,
                                return_offsets_mapping=True)["offset_mapping"]
            for i in range(0, len(offsets), budget):
                part = offsets[i:i + budget]
                if size + len(part) > budget:
                    yield page, "\n".join(group)
                    group, size = [], 0
                group.append(sentence[part[0][0]:part[-1][1]])
                size += len(part)
        if group:
            yield page, "\n".join(group)
