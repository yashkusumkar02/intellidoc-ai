import io
from pathlib import Path

import docx
from pypdf import PdfWriter

from app.rag.vector_store import vector_store_service
from tests.test_auth_and_isolation import register_and_login


def _make_sample_docx_bytes(text: str) -> bytes:
    d = docx.Document()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _make_sample_pdf_bytes() -> bytes:
    # Build a valid single-page PDF with standard Helvetica font so pypdf extracts real text
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 72 720 Td (Q4 Revenue grew by 35 percent in 2026.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_multiformat_ingestion_chunking_retrieval_and_deletion(isolated_env):
    client = isolated_env["client"]
    token, user = register_and_login(client, "Doc Engineer", "docs@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Create two knowledge bases to verify KB metadata filtering
    kb1 = client.post(
        "/api/knowledge-bases",
        json={"name": "Finance KB", "description": "Financial reports"},
        headers=headers,
    ).json()
    kb2 = client.post(
        "/api/knowledge-bases",
        json={"name": "Engineering KB", "description": "System specs"},
        headers=headers,
    ).json()

    # 1. TXT upload
    txt_resp = client.post(
        "/api/documents/upload",
        data={"knowledge_base_id": str(kb1["id"])},
        files={
            "files": (
                "financial_summary.txt",
                b"Q4 financial revenue reached 120 million dollars with strong enterprise margin.",
                "text/plain",
            )
        },
        headers=headers,
    )
    assert txt_resp.status_code == 201
    txt_doc_id = txt_resp.json()["documents"][0]["id"]
    txt_doc = client.get(f"/api/documents/{txt_doc_id}", headers=headers).json()
    assert txt_doc["status"] == "indexed"
    assert txt_doc["total_chunks"] >= 1

    # 2. DOCX upload
    docx_bytes = _make_sample_docx_bytes(
        "Python and FastAPI architecture powers our LangGraph multi-agent system."
    )
    docx_resp = client.post(
        "/api/documents/upload",
        data={"knowledge_base_id": str(kb2["id"])},
        files={
            "files": (
                "architecture.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers,
    )
    assert docx_resp.status_code == 201
    docx_doc_id = docx_resp.json()["documents"][0]["id"]
    docx_doc = client.get(f"/api/documents/{docx_doc_id}", headers=headers).json()
    assert docx_doc["status"] == "indexed"
    assert docx_doc["total_chunks"] >= 1

    # 3. CSV upload
    csv_bytes = b"employee,role,salary\nAlice,AI Engineer,180000\nBob,Architect,195000\n"
    csv_resp = client.post(
        "/api/documents/upload",
        data={"knowledge_base_id": str(kb2["id"])},
        files={"files": ("team.csv", csv_bytes, "text/csv")},
        headers=headers,
    )
    assert csv_resp.status_code == 201
    csv_doc_id = csv_resp.json()["documents"][0]["id"]
    csv_doc = client.get(f"/api/documents/{csv_doc_id}", headers=headers).json()
    assert csv_doc["status"] == "indexed"
    assert csv_doc["total_chunks"] >= 1

    # 4. PDF upload
    pdf_bytes = _make_sample_pdf_bytes()
    pdf_resp = client.post(
        "/api/documents/upload",
        data={"knowledge_base_id": str(kb1["id"])},
        files={"files": ("report.pdf", pdf_bytes, "application/pdf")},
        headers=headers,
    )
    assert pdf_resp.status_code == 201
    pdf_doc_id = pdf_resp.json()["documents"][0]["id"]
    pdf_doc = client.get(f"/api/documents/{pdf_doc_id}", headers=headers).json()
    assert pdf_doc["file_type"] == "pdf"
    assert pdf_doc["status"] == "indexed"
    assert pdf_doc["total_chunks"] >= 1

    # Verify ChromaDB retrieval & KB metadata filtering
    finance_hits = vector_store_service.query(
        query_text="What was the Q4 financial revenue?",
        user_id=user["id"],
        knowledge_base_id=kb1["id"],
        top_k=5,
    )
    assert len(finance_hits) >= 1
    assert all(hit["metadata"]["knowledge_base_id"] == kb1["id"] for hit in finance_hits)

    # Verify document_ids filtering
    csv_hits = vector_store_service.query(
        query_text="Alice salary",
        user_id=user["id"],
        document_ids=[csv_doc["id"]],
        top_k=3,
    )
    assert len(csv_hits) >= 1
    assert all(hit["metadata"]["document_id"] == csv_doc["id"] for hit in csv_hits)

    # Verify user isolation in vector store directly
    other_user_hits = vector_store_service.query(
        query_text="financial revenue",
        user_id=user["id"] + 999,
        top_k=5,
    )
    assert len(other_user_hits) == 0

    # Verify preview endpoint
    preview_resp = client.get(f"/api/documents/{txt_doc['id']}/preview", headers=headers)
    assert preview_resp.status_code == 200
    assert "120 million dollars" in preview_resp.json()["extracted_text"]
    assert len(preview_resp.json()["chunks"]) >= 1

    # Verify document deletion cleans SQL + ChromaDB chunks
    del_resp = client.delete(f"/api/documents/{txt_doc['id']}", headers=headers)
    assert del_resp.status_code == 200
    remaining_chunks = vector_store_service.get_document_chunks(
        user_id=user["id"],
        document_id=txt_doc["id"],
    )
    assert remaining_chunks == []


def test_invalid_file_uploads_rejected(isolated_env):
    client = isolated_env["client"]
    token, _ = register_and_login(client, "Validator", "validator@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Unsupported extension
    bad_ext = client.post(
        "/api/documents/upload",
        files={"files": ("script.exe", b"binary", "application/octet-stream")},
        headers=headers,
    )
    assert bad_ext.status_code == 400
    assert "Unsupported file type" in bad_ext.json()["detail"]

    # Empty file
    empty_file = client.post(
        "/api/documents/upload",
        files={"files": ("empty.txt", b"", "text/plain")},
        headers=headers,
    )
    assert empty_file.status_code == 400
    assert "empty" in empty_file.json()["detail"].lower()


def test_pdf_extraction_unit_with_real_pdf_pages(tmp_path: Path):
    """Ensure extract_sections preserves page numbers on multi-page PDF files."""
    from pypdf import PdfWriter
    from app.rag.document_processor import chunk_sections, extract_sections

    # Create a 2-page PDF and mock page text extraction to verify page metadata preservation
    pdf_path = tmp_path / "sample.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_blank_page(width=612, height=792)
    with open(pdf_path, "wb") as f:
        writer.write(f)

    from unittest.mock import MagicMock, patch

    page1 = MagicMock()
    page1.extract_text.return_value = "Page one discusses Q1 baseline metrics."
    page2 = MagicMock()
    page2.extract_text.return_value = "Page two explains Q2 expansion strategy."
    fake_reader = MagicMock()
    fake_reader.pages = [page1, page2]

    with patch("app.rag.document_processor.PdfReader", return_value=fake_reader):
        sections, page_count = extract_sections(pdf_path, "pdf")

    assert page_count == 2
    assert len(sections) == 2
    assert sections[0].page_number == 1
    assert sections[1].page_number == 2

    chunks = chunk_sections(
        sections=sections,
        user_id=1,
        document_id=10,
        document_name="sample.pdf",
        file_type="pdf",
        knowledge_base_id=3,
    )
    assert len(chunks) == 2
    assert chunks[0]["metadata"]["page_number"] == 1
    assert chunks[1]["metadata"]["page_number"] == 2
