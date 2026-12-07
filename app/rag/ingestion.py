"""Extract text from supported in-memory files and split it with LlamaIndex."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from llama_index.core.node_parser import SentenceSplitter
from pypdf import PdfReader


@dataclass(frozen=True)
class Page:
    text: str
    number: int | None


def extract_pages(filename: str, data: bytes) -> list[Page]:
    extension = Path(filename).suffix.lower()
    if extension in {".txt", ".md"}:
        pages = [Page(data.decode("utf-8-sig"), None)]
    elif extension == ".pdf":
        pages = [Page(page.extract_text() or "", number) for number, page in enumerate(PdfReader(BytesIO(data)).pages, 1)]
    elif extension == ".docx":
        document = DocxDocument(BytesIO(data))
        parts = []
        for block in document.iter_inner_content():
            if isinstance(block, Paragraph):
                parts.append(block.text)
            elif isinstance(block, Table):
                parts.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
        pages = [Page("\n".join(parts), None)]
    else:
        raise ValueError("Unsupported file type")
    pages = [Page(page.text.strip(), page.number) for page in pages if page.text.strip()]
    if not pages:
        raise ValueError("No extractable text")
    return pages


def split_pages(pages: list[Page], chunk_size: int, overlap: int) -> list[Page]:
    if not 0 <= overlap < chunk_size:
        raise ValueError("Overlap must be smaller than chunk size")
    # Supply a bilingual sentence boundary function so LlamaIndex does not load
    # NLTK corpora or download data at request time.
    splitter = SentenceSplitter(
        chunk_size=chunk_size,
        chunk_overlap=overlap,
        chunking_tokenizer_fn=lambda value: [part for part in re.split(r"(?<=[.!?…])(?=\s|$)", value) if part],
    )
    return [Page(chunk, page.number) for page in pages for chunk in splitter.split_text(page.text) if chunk.strip()]
