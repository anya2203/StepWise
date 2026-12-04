# StepWise

**Beyond the Answer. Understand the Thinking.**

StepWise is an AI-powered mathematical reasoning diagnosis system. Rather than only grading a final answer as right or wrong, StepWise inspects a student's step-by-step working, locates the earliest mathematical break using symbolic verification, investigates *why* the error happened, and guides the student to repair and transfer their understanding.
---
### Walkthrough Video

[![StepWise Walkthrough](https://img.youtube.com/vi/uhQcMYUqJrw/maxresdefault.jpg)](https://youtu.be/uhQcMYUqJrw)
---

## The Problem

Two students can arrive at the same wrong answer—or even a partially correct answer—for completely different reasons:

- One student may hold a **conceptual misconception** (for example, applying the Zero-Product Property to `(x - 2)(x + 3) = 6` by writing `x - 2 = 6 OR x + 3 = 6`).
- Another may have made a **careless sign or arithmetic slip** despite knowing the rule.
- In photo-based workflows, a step may simply be an **OCR misread** of messy handwriting.

Conventional answer checkers only compare final outputs. They miss *where* reasoning broke down, overlook coincidental correctness (such as obtaining `x = 3` from an invalid split of `(x - 2)(x + 3) = 6`), and cannot distinguish a genuine misconception from a hurried slip.

---

## How StepWise Works

StepWise guides the learner through a structured **Detect → Investigate → Repair** loop:

1. **Detect**: Upload a photograph of the maths question and a photograph of the handwritten attempt (or launch a built-in sample exercise). Gemini Vision transcribes each handwritten line into an editable transcript, flagging low-confidence lines for confirmation. SymPy then verifies every transition independently to pinpoint the earliest reasoning break (`first_break`) and track consistent follow-through.
2. **Investigate**: Instead of jumping to a single label, StepWise ranks competing hypotheses (conceptual misconception, procedural error, careless slip, and OCR misread) and asks one targeted **diagnostic probe** to test the student's underlying reasoning.
3. **Repair**: Based on the probe response, StepWise delivers a targeted explanation (supported by cited NCERT/CBSE curriculum excerpts when relevant) and asks the student to rewrite the broken step. SymPy verifies the repair, then unlocks a **misconception-keyed twin transfer problem** to confirm that the concept transfers to a new equation.

---

## Key Features

- **Handwritten OCR & Editable Transcript**: Uses Gemini Vision (`google-genai`) to transcribe uploaded question and solution photos into SymPy-ready ASCII steps, normalizes EXIF orientation, persists session images on the backend, and flags low-confidence lines (`< 80%`) for confirmation before grading.
- **Deterministic Symbolic Step Verification**: Evaluates algebraic equivalence and solution completeness using SymPy through an extensible domain-verifier registry:
  - `LinearEquationVerifier`: One-step equations, two-step equations, variables on both sides, and distributive property.
  - `FactoredQuadraticVerifier`: Real-root single-variable factored-product quadratics (e.g., `(x - a)(x + b) = c`).
  - `UnsupportedDomainVerifier`: Explicitly marks out-of-scope domains (e.g., multi-variable equations, calculus, trigonometry, complex-root quadratics) as `unsupported` without fabricating misconceptions.
- **First-Break & Coincidental Correctness Detection**: Identifies the earliest invalid transition, distinguishes downstream `consistent_follow_through` from new errors, and flags when invalid reasoning accidentally yields a true root.
- **Competing Hypotheses & Diagnostic Probes**: Ranks conceptual, procedural, slip, and OCR hypotheses with confidence weights, then updates them from the student's probe choice or free-text response.
- **Guided Hints & SymPy-Verified Repair**: Offers collapsible progressive hints (L1–L3) with answer-leakage checks alongside independent SymPy verification of student-rewritten steps.
- **Topic- & Misconception-Keyed Transfer Checks**: After a verified repair, generates a distinct twin problem matched to both the topic and misconception category (including dedicated quadratic transfer problems) and checks for misconception recurrence.
- **Grounded NCERT/CBSE Curriculum RAG (Optional Local Index)**: A standalone hybrid retrieval pipeline (PyMuPDF + `all-MiniLM-L6-v2` + FAISS + BM25 + Reciprocal Rank Fusion) retrieves verbatim excerpts with source title, board, class, chapter, and PDF page number for CBSE Class 10 Quadratic Equations, keeping direct curriculum evidence strictly separate from StepWise's explanation and never overriding SymPy correctness. Official source PDFs are not redistributed in this repository; curriculum evidence becomes available once you download the official NCERT/CBSE PDFs and build the local index.
- **Learner Progress & Mastery Tracking**: Persists sessions, topic mastery, first-try accuracy, and deduplicated misconception counts in SQLite with session-level idempotency and isolated sample-exercise learners.

> **Current mathematical scope**: SymPy verification is scoped to single-variable linear equations and tested real-root factored-product quadratics. Out-of-scope problems are surfaced transparently rather than graded heuristically.

---

## System Architecture

```mermaid
flowchart TD
    UI["React + Vite Frontend<br/>(Photo Upload, Editable Transcript,<br/>Investigation & Mastery Views)"]

    API["FastAPI Backend<br/>(backend/app/main.py)"]

    IMG["Image Storage Service<br/>(Pillow EXIF Normalization &<br/>Session Image Serving)"]
    OCR["Gemini Vision OCR<br/>(vision_service.py)"]

    PIPE["Reasoning Pipeline<br/>(reasoning_pipeline.py)"]
    REG["Domain Verifier Registry<br/>(Linear, Factored Quadratic,<br/>Unsupported Guard + SymPy)"]

    INV["Investigation & Transfer Engine<br/>(investigation_service.py)"]
    HINT["Hints & Remediation<br/>(hint_engine.py, remediation_service.py)"]
    RAG["Curriculum RAG Adapter<br/>(FAISS + BM25 + RRF,<br/>all-MiniLM-L6-v2)"]

    DB[("SQLite Database<br/>(stepwise.db)")]
    FILES[("Session Uploads &<br/>RAG Index Files")]

    UI <-->|"REST JSON & Multipart Upload"| API
    API --> IMG
    IMG --> FILES
    API --> OCR
    API --> PIPE
    PIPE --> REG
    PIPE --> INV
    PIPE --> RAG
    RAG --> FILES
    API --> INV
    API --> HINT
    API --> DB
```

---

## Technology Stack

| Layer | Technology | Role |
|---|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons | Single-page reasoning workspace, transcript editor, investigation timeline, and mastery dashboard |
| **Backend API** | Python 3.12, FastAPI, Pydantic v2, Uvicorn | REST API, multipart photo upload, session orchestration, and image serving |
| **Symbolic Verification** | SymPy | Exact algebraic parsing, step equivalence, solution-set checks, and error classification |
| **Vision OCR & Hints** | Google GenAI SDK (`google-genai`), Pillow | Structured JSON handwriting transcription, EXIF normalization, and optional hint phrasing |
| **Curriculum RAG** | PyMuPDF, Sentence Transformers (`all-MiniLM-L6-v2`), FAISS, `rank-bm25` | PDF math extraction, dense + lexical hybrid retrieval with Reciprocal Rank Fusion |
| **Persistence** | SQLite | Sessions, investigations, topic mastery, misconception ledger, and transfer completions |
| **Testing** | Pytest, FastAPI `TestClient` | Backend unit, integration, RAG, mastery integrity, and API regression suites |

---

## Project Structure

```text
StepWiseSeekho/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI routes and lifecycle hooks
│   │   ├── config.py                   # Pydantic settings & environment variables
│   │   ├── database.py                 # SQLite schema and persistence helpers
│   │   ├── models.py                   # Shared Pydantic request/response schemas
│   │   ├── verifiers/                  # Domain verifier registry (Linear, Quadratic, Fallback)
│   │   ├── services/                   # OCR, SymPy verifier, investigation, hints, mastery, storage
│   │   └── rag/                        # Standalone PDF ingestion, FAISS + BM25 + RRF retrieval
│   ├── data/
│   │   ├── curriculum/                 # Manifest metadata & download instructions for official PDFs
│   │   └── rag_index/                  # Local FAISS index output directory (built via ingestion script)
│   ├── scripts/
│   │   └── ingest_curriculum.py        # CLI to build/rebuild the local curriculum RAG index
│   ├── tests/                          # Pytest suites across verification, RAG, mastery, and OCR
│   ├── .env.example                    # Environment variable template
│   └── requirements.txt
├── frontend/
│   ├── public/                         # StepWise SVG logo assets and favicon
│   ├── src/
│   │   ├── api/client.ts               # Typed backend API client
│   │   ├── components/                 # Workspace, investigation, timeline, evidence, mastery UI
│   │   ├── types/tutor.ts              # Frontend TypeScript interfaces
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts                  # Dev server on :5173 with /api proxy to :8000
└── README.md
```

---

## Getting Started

Instructions below are for **Windows PowerShell** using two terminals (one for the backend, one for the frontend).

### Prerequisites

- Python 3.12+
- Node.js 18+ and npm
- A Google AI Studio API key (`GEMINI_API_KEY`) for live handwritten photo OCR *(optional if you only want to run the built-in sample exercises)*

### 1. Backend Setup (Terminal 1)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` and set your key if using live photo OCR:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_VISION_MODEL=gemini-3.5-flash-lite
GEMINI_HINT_MODEL=gemini-3.5-flash-lite
STEPWISE_DB_PATH=data/stepwise.db
```

Start the FastAPI server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000 --http h11
```

### 2. Optional: Curriculum RAG Index Setup

StepWise runs without the curriculum RAG index (diagnosis continues normally, with curriculum evidence marked unavailable). Official NCERT and CBSE PDFs are not bundled in this repository. To enable cited CBSE Class 10 Quadratic Equations curriculum evidence:

1. Download the official NCERT Class 10 Chapter 4 PDF (`jemh104.pdf` from `ncert.nic.in`) and CBSE Class 10 Mathematics syllabus PDF (`Maths_SecP1X_2026-27.pdf` from `cbseacademic.nic.in`) into `backend/data/curriculum/cbse_10_quadratics/` (see [`backend/data/curriculum/cbse_10_quadratics/README.md`](backend/data/curriculum/cbse_10_quadratics/README.md) for details).
2. Build the local FAISS + BM25 index from `backend/`:

```powershell
python scripts/ingest_curriculum.py
```

### 3. Frontend Setup (Terminal 2)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

---

## Testing

### Backend Test Suite

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Verified result: **80 passed, 0 failed** across `test_api.py`, `test_audit_reliability.py`, `test_curriculum_evidence_integration.py`, `test_handwritten_upload_pipeline.py`, `test_hint_engine.py`, `test_investigation_engine.py`, `test_mastery_integrity.py`, `test_math_verifier.py`, `test_ocr_provenance.py`, `test_quadratic_transfer.py`, `test_rag_ingestion.py`, `test_rag_retrieval.py`, and `test_verifier_architecture.py`.

### Frontend Typecheck & Production Build

```powershell
cd frontend
npm run build
```

Verified result: `tsc && vite build` **passed with 0 errors**.

---

## Future Enhancements

Planned next steps (not yet implemented in the current release):

- **Frontend Visual Error Localization**: Render interactive SVG bounding-box overlays on uploaded handwritten photos using the backend OCR provenance metadata added in Phase A.
- **Multi-Page Handwritten Solution Support**: Allow uploading and linking multiple solution photos within a single reasoning session.
- **Broader Mathematical Topic Coverage**: Register additional domain verifiers and misconception models beyond linear equations and factored-product quadratics (such as general quadratics with irrational/complex roots and systems of equations).
- **Richer Interactive Explanations**: Add visual algebraic and graphical aids connected to diagnosed misconceptions.
---
## Open-Source Libraries & Attributions

StepWise is built using the following open-source technologies:

| Technology | Purpose | License |
|---|---|---|
| React | Frontend UI | MIT |
| TypeScript | Type-safe frontend development | Apache 2.0 |
| FastAPI | Backend API framework | MIT |
| SymPy | Symbolic mathematical verification | BSD |
| Sentence Transformers | Text embeddings | Apache 2.0 |
| FAISS | Vector similarity search | MIT |
| SQLite | Persistent data storage | Public Domain |

We acknowledge the developers and communities behind these open-source projects.

Additional dependencies are listed in `frontend/package.json` and `backend/requirements.txt`.
---

