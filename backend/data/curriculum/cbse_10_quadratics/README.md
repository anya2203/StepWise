# CBSE Class 10 Mathematics — Chapter 4: Quadratic Equations (Curriculum Source Folder)

Official NCERT and CBSE curriculum PDFs are **not redistributed** in this public repository. To enable grounded curriculum evidence in StepWise's RAG pipeline, download the official source PDFs from their issuing portals into this directory and build the local index.

> **Important:** Do not add fabricated or unverified notes here. Only official NCERT / CBSE curriculum PDFs should be indexed for StepWise's misconception diagnosis and evidence retrieval.

## Required Official PDFs

Download the following official documents and save them in `backend/data/curriculum/cbse_10_quadratics/`:

1. **NCERT Class 10 Mathematics Textbook — Chapter 4: Quadratic Equations**
   - Source: Official NCERT website (`https://ncert.nic.in/textbook.php`)
   - Expected filename (configured in `manifest.json`): `jemh104.pdf`
2. **CBSE Class 10 Mathematics Official Syllabus (Subject Code 041 & 241, 2026–27)**
   - Source: Official CBSE Academic website (`https://cbseacademic.nic.in/`)
   - Expected filename (configured in `manifest.json`): `Maths_SecP1X_2026-27.pdf`

## Source Metadata (`manifest.json`)

This directory includes `manifest.json` (pre-configured for the two official filenames above, including page/section filtering for the CBSE syllabus) and `manifest.example.json` as a template. If your downloaded filenames differ, update `manifest.json` to match them before running ingestion.

## Building the Local RAG Index

From the `backend/` directory (with your virtual environment activated):

```powershell
python scripts/ingest_curriculum.py
```

Or using the virtual environment interpreter directly on Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/ingest_curriculum.py
```

The script extracts text page-by-page with PyMuPDF, flags any empty or image-only (scanned) pages, chunks mathematical content without splitting formulas from explanations, computes Sentence Transformer embeddings (`all-MiniLM-L6-v2`), and writes the local FAISS index and chunk store to `backend/data/rag_index/`.
