<div align="center">

# ✨ IntelliDoc AI — Intelligent Document Assistant

### *Your Documents. One Intelligent Conversation.*

An end-to-end, multi-user **Agentic RAG (Retrieval-Augmented Generation)** platform built with **FastAPI**, **LangChain**, **LangGraph**, **ChromaDB**, **OpenRouter**, and **React + TypeScript**.

[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agentic%20RAG-6366F1?style=for-the-badge)](https://langchain-ai.github.io/langgraph/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Vector%20Store-8B5CF6?style=for-the-badge)](https://www.trychroma.com/)
[![OpenRouter](https://img.shields.io/badge/OpenRouter-Multi--LLM-4F46E5?style=for-the-badge)](https://openrouter.ai/)

[Features](#-key-features) • [Architecture](#-system-architecture) • [Agentic Workflow](#-langgraph-agentic-rag-workflow) • [Quick Start](#-quick-start) • [API Explorer](#-api-reference) • [Testing](#-automated-testing)

</div>

---

## 🌟 Overview

**IntelliDoc AI** transforms static `PDF`, `DOCX`, `TXT`, and `CSV` files into an intelligent, citation-grounded knowledge assistant—combining the ergonomics of **ChatGPT + NotebookLM** with an **8-node self-correcting LangGraph RAG pipeline**.

- 🔐 **Strict Multi-User Isolation**: JWT authentication + `bcrypt` password hashing + per-user metadata filtering on every SQL query and ChromaDB vector lookup.
- ⚡ **Dual Execution Modes**: Switch seamlessly between fast single-pass **Traditional RAG** and self-correcting **LangGraph Agentic RAG**.
- 🔍 **Verifiable Source Citations**: Every document-grounded answer links directly to exact source filenames, page numbers, snippets, and relevance scores—clicking a citation opens the document preview modal scrolled to the exact chunk.
- 🧠 **Local Embeddings + OpenRouter LLMs**: Indexes documents locally with `sentence-transformers/all-MiniLM-L6-v2` and routes reasoning, grading, and generation through OpenRouter.

---

## 🚀 Key Features

| Capability | Description |
| :--- | :--- |
| **Multi-Format Ingestion** | Drag-and-drop upload for `PDF`, `DOCX`, `TXT`, and `CSV` with background chunking, page tracking, status polling, text/chunk preview, and re-indexing. |
| **Knowledge Bases** | Create, rename, search, and delete isolated collections; attach or detach documents with automatic ChromaDB metadata sync. |
| **Streaming AI Assistant** | Real-time Server-Sent Events (SSE) stream LangGraph node progress + tokens with Markdown, syntax-highlighted code blocks, copy, stop, and regenerate. |
| **Citation Inspector** | Interactive citation cards jump straight to the matching chunk/page inside the Document Preview Modal. |
| **Analytics Dashboard** | Real-time Recharts visualizations for uploads, indexed chunks, file types, knowledge base usage, and activity logs. |
| **Configurable Settings** | Live OpenRouter model selector, RAG mode, temperature, max tokens, chunk size/overlap, Top-K, Light/Dark/System theme, and API status. |

---

## 🏗 System Architecture

```mermaid
flowchart LR
    UI["React + Vite + TypeScript UI"] -->|"JWT + REST / SSE"| API["FastAPI Backend"]
    API -->|"Users, Docs, KBs, Chats"| SQL["SQLite / PostgreSQL"]
    API -->|"Extract & Chunk"| PROC["Document Processor (PyPDF, python-docx, Pandas)"]
    PROC -->|"Local Embeddings (all-MiniLM-L6-v2)"| CHROMA["ChromaDB Vector Store"]
    API -->|"Traditional or Agentic Mode"| ORCH["LangChain + LangGraph Engine"]
    ORCH -->|"User-Isolated Similarity Search"| CHROMA
    ORCH -->|"Chat, Grading, Hallucination Check"| OR["OpenRouter API"]
```

### Document Ingestion Pipeline

```mermaid
flowchart LR
    A["Upload File (PDF / DOCX / TXT / CSV)"] --> B["Validate Type & Size"]
    B --> C["Extract Text & Page Metadata"]
    C --> D["RecursiveCharacterTextSplitter (1000 / 200)"]
    D --> E["SentenceTransformer Embeddings"]
    E --> F["ChromaDB Upsert + SQL Status Update"]
```

---

## 🤖 LangGraph Agentic RAG Workflow

The Agentic mode executes a typed `AgentRAGState` graph with bounded conditional loops to maximize accuracy and prevent hallucinations:

```mermaid
flowchart TD
    S(["START"]) --> QA["1. Query Analyzer"]
    QA -->|"requires_retrieval = true"| QR["2. Query Rewriter"]
    QA -->|"general / clarification"| AG["6. Answer Generator"]
    QR --> RET["3. ChromaDB Retriever"]
    RET --> RG["4. Relevance Grader"]
    RG -->|"relevant"| AG
    RG -->|"insufficient (retry < 2)"| RR["5. Retry Rewriter"]
    RR --> RET
    RG -->|"insufficient (retry >= 2)"| AG
    AG --> HC["7. Hallucination Checker"]
    HC -->|"grounded"| FR["8. Final Response & Citations"]
    HC -->|"unsupported (regen < 1)"| REGEN["Regenerate Grounded Answer"]
    REGEN --> HC
    HC -->|"unsupported (regen >= 1)"| UNC["Uncertainty Notice"]
    UNC --> FR
    FR --> E(["END"])
```

<details>
<summary><b>Click to compare Traditional RAG vs. Agentic RAG (LangGraph)</b></summary>

| Feature | Traditional RAG | Agentic RAG (LangGraph) |
| :--- | :--- | :--- |
| **Execution Path** | Single-pass Retrieval → Generation | 8-node conditional `StateGraph` |
| **Query Rewriting** | Uses raw query + chat history | Rewrites conversational queries for semantic retrieval |
| **Self-Correction** | None | Relevance Grader + up to 2 automatic query-rewrite retries |
| **Grounding Verification** | Prompt-level grounding | Dedicated Hallucination Checker + 1 regeneration / uncertainty fallback |
| **Latency** | Lowest | Slightly higher (with live node-status streaming in UI) |

</details>

---

## 🛠 Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Router, Framer Motion, Recharts, Lucide React |
| **Backend** | Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.0, SlowAPI, `python-jose`, `bcrypt`, Pytest |
| **AI & RAG** | LangChain, LangGraph `StateGraph`, OpenRouter (`ChatOpenAI`), Hugging Face `sentence-transformers/all-MiniLM-L6-v2` |
| **Storage** | ChromaDB (persistent vector DB), SQLite (dev) / PostgreSQL (production via Docker) |
| **Document Parsing** | `pypdf`, `python-docx`, `pandas`, `RecursiveCharacterTextSplitter` |

---

## ⚡ Quick Start

### 1️⃣ Configure Environment Variables

Copy `.env.example` to `backend/.env` and add your [OpenRouter API key](https://openrouter.ai/):

```powershell
copy .env.example backend\.env
```

<details>
<summary><b>View <code>backend/.env</code> configuration reference</b></summary>

```env
OPENROUTER_API_KEY=sk-or-v1-your-actual-key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=google/gemini-3.8-flash

EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
DATABASE_URL=sqlite:///./intellidoc.db

SECRET_KEY=replace-with-a-strong-random-secret
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
MAX_UPLOAD_SIZE_MB=25
```

> **Security Note:** `OPENROUTER_API_KEY` stays strictly on the backend and is never exposed to the browser.

</details>

### 2️⃣ Start the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Swagger / OpenAPI UI: `http://localhost:8000/docs`

### 3️⃣ Start the Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

- Application URL: `http://localhost:5173`

### 🐳 Run with Docker Compose

Ensure `backend/.env` is configured, then launch PostgreSQL, FastAPI, and Nginx/React together:

```bash
docker compose up --build
```

---

## 📡 API Reference

<details>
<summary><b>Click to expand all REST &amp; SSE endpoints</b></summary>

| Group | Method &amp; Path | Purpose |
| :--- | :--- | :--- |
| **Health** | `GET /api/health` | Database, embedding model &amp; OpenRouter config status |
| **Auth** | `POST /api/auth/register` | Register account + default KB &amp; settings |
| | `POST /api/auth/login` | Authenticate &amp; issue JWT bearer token |
| | `GET /api/auth/me` · `PUT /api/auth/me` | View or update current user profile |
| **Documents** | `POST /api/documents/upload` | Multi-file upload (`PDF`, `DOCX`, `TXT`, `CSV`) + background indexing |
| | `GET /api/documents` · `GET /api/documents/{id}` | List/filter or inspect document metadata |
| | `GET /api/documents/{id}/preview` | Extracted text &amp; indexed ChromaDB chunks |
| | `POST /api/documents/{id}/reindex` | Re-chunk &amp; re-embed with current settings |
| | `DELETE /api/documents/{id}` | Delete file, SQL metadata, and ChromaDB vectors |
| **Knowledge Bases** | `POST /api/knowledge-bases` · `GET /api/knowledge-bases` | Create or list knowledge bases |
| | `GET / PUT / DELETE /api/knowledge-bases/{id}` | Inspect, rename, or delete a knowledge base |
| | `POST /api/knowledge-bases/{id}/documents` | Assign documents &amp; sync vector metadata |
| | `DELETE /api/knowledge-bases/{id}/documents/{doc_id}` | Remove document from knowledge base |
| **Chat &amp; RAG** | `POST /api/chat` | Synchronous Traditional or Agentic RAG response |
| | `POST /api/chat/stream` | SSE stream (`init`, `status`, `citations`, `token`, `done`) |
| | `GET / POST /api/chat/conversations` | List or create conversations |
| | `GET / PUT / DELETE /api/chat/conversations/{id}` | Load history, rename, or delete conversation |
| **Analytics &amp; Settings** | `GET /api/analytics/overview` | Real-time counts, charts &amp; activity timeline |
| | `GET / PUT /api/settings` | AI model, RAG mode, chunking, Top-K, theme &amp; OpenRouter status |

</details>

---

## 🧪 Automated Testing

<details>
<summary><b>Backend (<code>pytest</code>) &amp; Frontend (<code>vitest</code>) test commands</b></summary>

```powershell
# Backend test suite (11 tests covering auth, isolation, ingestion, ChromaDB, RAG & LangGraph)
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend TypeScript check, production build & Vitest suite (4 tests)
cd frontend
npm run build
npm test
```

</details>

---

## 📁 Project Structure

<details>
<summary><b>Click to view repository layout</b></summary>

```text
intellidoc-ai/
├── frontend/
│   ├── src/
│   │   ├── components/       # UI primitives, ProtectedRoute, DocumentPreviewModal
│   │   ├── context/          # AuthContext, ThemeContext
│   │   ├── layouts/          # DashboardLayout
│   │   ├── pages/            # Landing, Auth, Overview, Chat, Documents, KBs, Conversations, Analytics, Settings
│   │   ├── services/         # Typed REST & SSE client
│   │   ├── types/            # TypeScript interfaces
│   │   └── test/             # Vitest + React Testing Library tests
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/              # FastAPI routers (auth, documents, knowledge_bases, chat, analytics, settings, health)
│   │   ├── agents/           # LangGraph 8-node Agentic RAG workflow
│   │   ├── rag/              # Embeddings, ChromaDB vector store, document processor, citations, Traditional RAG
│   │   ├── core/             # Config, JWT/bcrypt security, dependencies, logging, rate limiting
│   │   ├── database/         # SQLAlchemy engine & session management
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   └── services/         # OpenRouter LLM service, background indexing, activity logging
│   ├── tests/                # Pytest suite
│   └── requirements.txt
├── .env.example
├── docker-compose.yml
└── README.md
```

</details>

---

## 🔧 Troubleshooting

<details>
<summary><b>Common setup questions</b></summary>

- **"OpenRouter API key is missing"**: Ensure `backend/.env` contains a real `OPENROUTER_API_KEY` (not the placeholder `your_openrouter_api_key`) and restart `uvicorn`.
- **First document indexing takes longer**: On first use, `sentence-transformers/all-MiniLM-L6-v2` downloads and caches locally; subsequent uploads index rapidly from local cache.
- **Scanned image-only PDFs**: `pypdf` extracts embedded text layers; image-only PDFs require OCR before upload.

</details>

---

<div align="center">

**Powered by SuyashXAI**

</div>
