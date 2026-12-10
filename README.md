# IntelliDoc AI – Intelligent Document Assistant

IntelliDoc AI is a full-stack, multi-user **Agentic RAG (Retrieval-Augmented Generation)** platform that transforms PDF, DOCX, TXT, and CSV documents into an intelligent, citation-grounded conversational assistant. It combines the clean workspace ergonomics of **ChatGPT + NotebookLM** with an **8-node LangGraph reasoning engine**, **local Hugging Face Sentence-Transformer embeddings**, **ChromaDB vector storage**, and **OpenRouter** multi-model LLM routing.

---

## Features

- **Authentication & Strict Isolation**: JWT authentication, bcrypt password hashing, and per-user isolation across SQLAlchemy tables and ChromaDB vector queries.
- **Multi-Format Document Ingestion**: Drag-and-drop upload for `PDF`, `DOCX`, `TXT`, and `CSV` files with background extraction, page-number preservation, overlap chunking, status polling, text/chunk preview, and re-indexing.
- **Knowledge Base Management**: Create, rename, search, and delete multiple knowledge bases; assign/remove documents with automatic vector metadata synchronization.
- **Dual RAG Modes**:
  - **Traditional RAG**: Fast single-pass vector retrieval + OpenRouter generation + inline citations.
  - **Agentic RAG (LangGraph)**: 8-node StateGraph with query intent analysis, conversational query rewriting, relevance grading, bounded retrieval retries (max 2), hallucination checking, bounded regeneration (max 1), and uncertainty fallback.
- **Real-Time Streaming & Citations**: Server-Sent Events (SSE) stream live LangGraph node status updates and tokens, paired with clickable source citation cards that open the document preview modal directly at the cited chunk/page.
- **Analytics & Settings**: Real-time Recharts visualizations computed from database records, plus OpenRouter model switching, temperature/Top-K/chunk-size tuning, light/dark/system themes, and live provider health checks.

---

## System Architecture

```mermaid
flowchart LR
    U[React + TypeScript UI] -->|JWT + REST / SSE| API[FastAPI Backend]
    API -->|Metadata & History| SQL[(SQLite / PostgreSQL)]
    API -->|Extract & Chunk| PROC[Document Processor\nPyPDF · python-docx · Pandas]
    PROC -->|Local Embeddings\nall-MiniLM-L6-v2| CHROMA[(ChromaDB Vector Store)]
    API -->|Traditional / Agentic RAG| ORCH[LangChain & LangGraph]
    ORCH -->|User-Isolated Search| CHROMA
    ORCH -->|Chat Completions & Grading| OR[OpenRouter API]
```

---

## LangGraph Agentic RAG Workflow

```mermaid
flowchart TD
    S([START]) --> QA[1. Query Analyzer]
    QA -->|needs_retrieval = true| QR[2. Query Rewriter]
    QA -->|general / clarification| AG[6. Answer Generator]
    QR --> RET[3. ChromaDB Retriever]
    RET --> RG[4. Relevance Grader]
    RG -->|relevant| AG
    RG -->|insufficient & retry < 2| RR[5. Retry Rewriter]
    RR --> RET
    RG -->|insufficient & retry >= 2| AG
    AG --> HC[7. Hallucination Checker]
    HC -->|grounded| FR[8. Final Response & Citations]
    HC -->|unsupported & regen < 1| REGEN[Regenerate Grounded Answer]
    REGEN --> HC
    HC -->|unsupported & regen >= 1| UNC[Uncertainty Notice]
    UNC --> FR
    FR --> E([END])
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide React, Recharts, React Router, TanStack Query |
| **Backend** | Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.0, SlowAPI, Pytest |
| **AI & RAG** | LangChain, LangGraph `StateGraph`, OpenRouter (`ChatOpenAI`), Hugging Face `sentence-transformers/all-MiniLM-L6-v2` |
| **Storage** | ChromaDB (persistent vector store), SQLite (dev) / PostgreSQL (production via Docker) |
| **Parsing** | `pypdf`, `python-docx`, `pandas`, `RecursiveCharacterTextSplitter` |

---

## Project Structure

```text
intellidoc-ai/
├── frontend/
│   ├── src/
│   │   ├── components/       # UI primitives, ProtectedRoute, DocumentPreviewModal
│   │   ├── context/          # AuthContext, ThemeContext
│   │   ├── layouts/          # DashboardLayout with responsive sidebar
│   │   ├── pages/            # Landing, Auth, Overview, Chat, Documents, KBs, Conversations, Analytics, Settings
│   │   ├── services/         # Typed REST & SSE API client
│   │   ├── types/            # TypeScript domain interfaces
│   │   ├── utils/            # Helpers
│   │   └── test/             # Vitest + React Testing Library tests
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/              # auth, documents, knowledge_bases, chat, analytics, settings, health
│   │   ├── agents/           # LangGraph Agentic RAG StateGraph
│   │   ├── rag/              # embeddings, vector_store, document_processor, citations, traditional_rag
│   │   ├── core/             # config, security, deps, logging, rate_limit
│   │   ├── database/         # SQLAlchemy engine & session management
│   │   ├── models/           # User, KnowledgeBase, Document, Conversation, Message, UserSettings, ActivityLog
│   │   ├── schemas/          # Pydantic request/response models
│   │   ├── services/         # OpenRouter LLMService, document ingestion, activity logger
│   │   └── main.py
│   ├── tests/                # Pytest suite (auth, isolation, ingestion, ChromaDB, RAG, LangGraph)
│   └── requirements.txt
├── .env.example
├── docker-compose.yml
└── README.md
```

---

## OpenRouter API & Environment Setup

1. Copy `.env.example` into `backend/.env`:

   ```bash
   cp .env.example backend/.env
   ```

2. Get an API key from [OpenRouter](https://openrouter.ai/) and set it in `backend/.env`:

   ```env
   OPENROUTER_API_KEY=sk-or-v1-your-actual-key
   OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
   OPENROUTER_MODEL=google/gemini-2.5-flash
   EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
   DATABASE_URL=sqlite:///./intellidoc.db
   SECRET_KEY=replace-with-a-strong-random-secret
   ACCESS_TOKEN_EXPIRE_MINUTES=60
   ```

> **Security Note:** `OPENROUTER_API_KEY` is strictly server-side in `backend/.env` and is never sent to the frontend. If the key is missing or invalid, the backend returns a clear diagnostic error and Settings displays the provider status.

---

## Running Locally

### 1. Backend Startup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

### 2. Frontend Startup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://localhost:8000`.

---

## Running with Docker

Ensure `backend/.env` exists with your `OPENROUTER_API_KEY`, then run:

```bash
docker compose up --build
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- PostgreSQL: `localhost:5432`

---

## API Reference Summary

- **Auth**: `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `PUT /api/auth/me`
- **Documents**: `POST /api/documents/upload`, `GET /api/documents`, `GET /api/documents/{id}`, `GET /api/documents/{id}/preview`, `POST /api/documents/{id}/reindex`, `DELETE /api/documents/{id}`
- **Knowledge Bases**: `POST /api/knowledge-bases`, `GET /api/knowledge-bases`, `GET /api/knowledge-bases/{id}`, `PUT /api/knowledge-bases/{id}`, `DELETE /api/knowledge-bases/{id}`, `POST /api/knowledge-bases/{id}/documents`, `DELETE /api/knowledge-bases/{id}/documents/{doc_id}`
- **Chat & Conversations**: `POST /api/chat`, `POST /api/chat/stream` (SSE), `GET /api/chat/conversations`, `POST /api/chat/conversations`, `GET /api/chat/conversations/{id}`, `PUT /api/chat/conversations/{id}`, `DELETE /api/chat/conversations/{id}`
- **Analytics & Settings**: `GET /api/analytics/overview`, `GET /api/settings`, `PUT /api/settings`, `GET /api/health`

---

## Automated Testing

### Backend Tests (`pytest`)

```bash
cd backend
.\.venv\Scripts\pytest.exe -v
```

Tests cover authentication, strict multi-user data isolation, PDF/DOCX/TXT/CSV ingestion, chunking with page metadata, ChromaDB insertion and filtering, document deletion, invalid upload rejection, missing API key handling, Traditional RAG citations, and LangGraph Agentic RAG conditional routing, retry loops, and hallucination regeneration.

### Frontend Build & Tests (`vitest`)

```bash
cd frontend
npm run build
npm test
```

---

## Troubleshooting

- **"OpenRouter API key is missing"**: Verify `backend/.env` contains a valid `OPENROUTER_API_KEY` (not the placeholder `your_openrouter_api_key`) and restart `uvicorn`.
- **First document upload takes a few seconds**: On the very first indexing job, `sentence-transformers/all-MiniLM-L6-v2` (~90 MB) is downloaded and cached locally by Hugging Face. Subsequent indexing runs use the local cache immediately.
- **Scanned PDFs produce 0 chunks**: `pypdf` extracts embedded text layers; image-only PDFs require OCR preprocessing before upload.

---

## Future Enhancements

- OCR fallback (Tesseract / Vision LLM) for scanned image-only PDFs
- Hybrid BM25 + dense vector reranking with cross-encoders
- Collaborative team workspaces with role-based permissions
- Exportable research briefs (Markdown / PDF) with formatted bibliography
