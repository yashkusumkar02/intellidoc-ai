from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import docx
import pandas as pd
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader


@dataclass
class ExtractedSection:
    text: str
    page_number: Optional[int] = None
    metadata: Optional[Dict[str, Any]] = None


def extract_sections(file_path: Path, file_type: str) -> Tuple[List[ExtractedSection], Optional[int]]:
    """
    Extract text sections from PDF, DOCX, TXT, or CSV while preserving page numbers
    and structural metadata where available.
    """
    normalized_type = file_type.lower().lstrip(".")
    sections: List[ExtractedSection] = []
    page_count: Optional[int] = None

    if normalized_type == "pdf":
        reader = PdfReader(str(file_path))
        page_count = len(reader.pages)
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append(
                    ExtractedSection(
                        text=text,
                        page_number=idx,
                        metadata={"source_type": "pdf", "page": idx},
                    )
                )

    elif normalized_type == "docx":
        document = docx.Document(str(file_path))
        blocks: List[str] = []
        for para in document.paragraphs:
            cleaned = para.text.strip()
            if cleaned:
                blocks.append(cleaned)
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    blocks.append(row_text)
        joined = "\n\n".join(blocks).strip()
        if joined:
            sections.append(
                ExtractedSection(
                    text=joined,
                    page_number=1,
                    metadata={"source_type": "docx"},
                )
            )
            page_count = 1

    elif normalized_type == "txt":
        try:
            raw = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = file_path.read_text(encoding="latin-1", errors="replace")
        cleaned = raw.strip()
        if cleaned:
            sections.append(
                ExtractedSection(
                    text=cleaned,
                    page_number=1,
                    metadata={"source_type": "txt"},
                )
            )
            page_count = 1

    elif normalized_type == "csv":
        df = pd.read_csv(str(file_path))
        if not df.empty:
            headers = ", ".join(str(col) for col in df.columns)
            # Group rows in batches of 20 so tabular context stays coherent across chunks
            batch_size = 20
            for start in range(0, len(df), batch_size):
                sub_df = df.iloc[start : start + batch_size]
                lines = [f"Columns: {headers}"]
                for row_idx, (_, row) in enumerate(sub_df.iterrows(), start=start + 1):
                    formatted = "; ".join(f"{col}: {row[col]}" for col in df.columns)
                    lines.append(f"Row {row_idx}: {formatted}")
                sections.append(
                    ExtractedSection(
                        text="\n".join(lines),
                        page_number=(start // batch_size) + 1,
                        metadata={
                            "source_type": "csv",
                            "row_start": start + 1,
                            "row_end": min(start + batch_size, len(df)),
                        },
                    )
                )
            page_count = max(1, len(sections))
    else:
        raise ValueError(f"Unsupported file type: {file_type}")

    return sections, page_count


def chunk_sections(
    sections: List[ExtractedSection],
    user_id: int,
    document_id: int,
    document_name: str,
    file_type: str,
    knowledge_base_id: Optional[int] = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> List[Dict[str, Any]]:
    """Split extracted sections into overlapping chunks with source metadata."""
    safe_overlap = min(chunk_overlap, max(0, chunk_size - 50))
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=safe_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    chunks: List[Dict[str, Any]] = []
    chunk_index = 0
    for section in sections:
        split_texts = splitter.split_text(section.text)
        for text_part in split_texts:
            cleaned = text_part.strip()
            if not cleaned:
                continue
            chunk_id = f"doc_{document_id}_chunk_{chunk_index}"
            meta: Dict[str, Any] = {
                "user_id": int(user_id),
                "document_id": int(document_id),
                "document_name": document_name,
                "file_type": file_type.lower().lstrip("."),
                "chunk_id": chunk_id,
                "chunk_index": chunk_index,
            }
            if knowledge_base_id is not None:
                meta["knowledge_base_id"] = int(knowledge_base_id)
            if section.page_number is not None:
                meta["page_number"] = int(section.page_number)
            if section.metadata:
                for k, v in section.metadata.items():
                    if v is not None and k not in meta:
                        meta[k] = v

            chunks.append(
                {
                    "id": chunk_id,
                    "text": cleaned,
                    "metadata": meta,
                }
            )
            chunk_index += 1

    return chunks
