from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from .math_pdf_extractor import (
    extract_page_with_math_layout,
    extract_syllabus_section_from_page,
)
from .schemas import DocumentExtractionResult, ExtractedPage, SourceMetadata

MIN_TEXT_CHARS_FOR_NON_EMPTY = 12


def _default_metadata_for_pdf(
    pdf_path: Path,
    board: str = "CBSE",
    class_level: int = 10,
    chapter: str = "Quadratic Equations",
    overrides: Optional[dict[str, Any]] = None,
) -> SourceMetadata:
    info = overrides or {}
    stem_title = pdf_path.stem.replace("_", " ").replace("-", " ").strip().title()

    include_pages_raw = info.get("include_pages")
    include_pages = (
        [int(p) for p in include_pages_raw]
        if isinstance(include_pages_raw, list) and len(include_pages_raw) > 0
        else None
    )

    page_chapters_raw = info.get("page_chapters")
    page_chapters = (
        {int(k): str(v) for k, v in page_chapters_raw.items()}
        if isinstance(page_chapters_raw, dict) and len(page_chapters_raw) > 0
        else None
    )

    section_filter_raw = info.get("section_filter")
    section_filter = str(section_filter_raw).strip() if section_filter_raw else None

    return SourceMetadata(
        source_title=str(info.get("source_title") or stem_title or pdf_path.name),
        source_organisation=str(info.get("source_organisation") or "Unspecified Source"),
        board=str(info.get("board") or board),
        class_level=int(info.get("class_level") or class_level),
        chapter=str(info.get("chapter") or chapter),
        source_file=pdf_path.name,
        include_pages=include_pages,
        section_filter=section_filter,
        page_chapters=page_chapters,
    )


def load_pdf_document(
    pdf_path: Path | str,
    *,
    metadata: Optional[SourceMetadata] = None,
    board: str = "CBSE",
    class_level: int = 10,
    chapter: str = "Quadratic Equations",
) -> DocumentExtractionResult:
    """
    Extract text page-by-page from a PDF using PyMuPDF (pymupdf).
    - Preserves 1-based page numbers and unmodified raw_text for auditing.
    - Supports manifest page-level selection (include_pages, page_chapters, section_filter).
    - Normalizes Adobe Symbol PUA glyphs and reconstructs vector-drawn fractions/radicals.
    - Flags uncertain formula extractions, empty/boilerplate pages, and image-only pages explicitly.
    - Never silently discards file-open or page extraction failures.
    """
    path = Path(pdf_path)
    meta = metadata or _default_metadata_for_pdf(
        path,
        board=board,
        class_level=class_level,
        chapter=chapter,
    )

    if not path.exists():
        return DocumentExtractionResult(
            metadata=meta,
            total_pages=0,
            pages=[],
            errors=[f"PDF file not found: {path}"],
            succeeded=False,
        )

    try:
        import pymupdf
    except ImportError as exc:
        return DocumentExtractionResult(
            metadata=meta,
            total_pages=0,
            pages=[],
            errors=[f"PyMuPDF (pymupdf) is not installed: {exc}"],
            succeeded=False,
        )

    pages: list[ExtractedPage] = []
    empty_pages: list[int] = []
    image_only_pages: list[int] = []
    skipped_pages: list[int] = []
    uncertain_formula_pages: list[int] = []
    errors: list[str] = []
    total_formulas_reconstructed = 0

    try:
        doc = pymupdf.open(str(path))
    except Exception as exc:
        return DocumentExtractionResult(
            metadata=meta,
            total_pages=0,
            pages=[],
            errors=[f"Failed to open PDF '{path.name}': {type(exc).__name__}: {exc}"],
            succeeded=False,
        )

    try:
        total_pages = len(doc)
        if total_pages == 0:
            errors.append(f"PDF '{path.name}' contains zero pages.")
            return DocumentExtractionResult(
                metadata=meta,
                total_pages=0,
                pages=[],
                errors=errors,
                succeeded=False,
            )

        include_set = set(meta.include_pages) if meta.include_pages is not None else None

        for idx in range(total_pages):
            page_no = idx + 1
            page_chapter = (
                meta.page_chapters.get(page_no)
                if meta.page_chapters is not None
                else None
            )

            if include_set is not None and page_no not in include_set:
                skipped_pages.append(page_no)
                pages.append(
                    ExtractedPage(
                        page_number=page_no,
                        text="",
                        raw_text="",
                        char_count=0,
                        image_count=0,
                        status="skipped",
                        warning=f"Page {page_no} of '{path.name}' excluded by page-level selection.",
                        page_chapter=page_chapter,
                    )
                )
                continue

            try:
                page = doc.load_page(idx)
                raw_text = (page.get_text("text") or "").strip()
                images = page.get_images(full=False) or []
                img_count = len(images)

                if len(raw_text) < MIN_TEXT_CHARS_FOR_NON_EMPTY and img_count > 0:
                    image_only_pages.append(page_no)
                    pages.append(
                        ExtractedPage(
                            page_number=page_no,
                            text=raw_text,
                            raw_text=raw_text,
                            char_count=len(raw_text),
                            image_count=img_count,
                            status="image_only",
                            warning=(
                                f"Page {page_no} of '{path.name}' appears to be image-only "
                                f"({img_count} embedded image(s), {len(raw_text)} text chars). OCR required for scanned pages."
                            ),
                            page_chapter=page_chapter,
                        )
                    )
                    continue

                if len(raw_text) < MIN_TEXT_CHARS_FOR_NON_EMPTY:
                    empty_pages.append(page_no)
                    pages.append(
                        ExtractedPage(
                            page_number=page_no,
                            text=raw_text,
                            raw_text=raw_text,
                            char_count=len(raw_text),
                            image_count=img_count,
                            status="empty",
                            warning=f"Page {page_no} of '{path.name}' contains no extractable text.",
                            page_chapter=page_chapter,
                        )
                    )
                    continue

                if meta.section_filter:
                    sec_text, sec_warnings = extract_syllabus_section_from_page(
                        page, meta.section_filter
                    )
                    char_count = len(sec_text)
                    if char_count < MIN_TEXT_CHARS_FOR_NON_EMPTY:
                        empty_pages.append(page_no)
                        pages.append(
                            ExtractedPage(
                                page_number=page_no,
                                text="",
                                raw_text=raw_text,
                                char_count=0,
                                image_count=img_count,
                                status="empty",
                                warning=(
                                    sec_warnings[0]
                                    if sec_warnings
                                    else f"Section filter '{meta.section_filter}' yielded no text on page {page_no}."
                                ),
                                formula_warnings=sec_warnings,
                                has_uncertain_formula=len(sec_warnings) > 0,
                                page_chapter=page_chapter,
                            )
                        )
                    else:
                        if sec_warnings:
                            uncertain_formula_pages.append(page_no)
                        pages.append(
                            ExtractedPage(
                                page_number=page_no,
                                text=sec_text,
                                raw_text=raw_text,
                                char_count=char_count,
                                image_count=img_count,
                                status="text",
                                has_uncertain_formula=len(sec_warnings) > 0,
                                formula_warnings=sec_warnings,
                                page_chapter=page_chapter,
                            )
                        )
                    continue

                math_ext = extract_page_with_math_layout(page)
                total_formulas_reconstructed += math_ext.formulas_reconstructed
                if math_ext.has_uncertain_formula:
                    uncertain_formula_pages.append(page_no)

                if math_ext.is_boilerplate_only or len(math_ext.text) < MIN_TEXT_CHARS_FOR_NON_EMPTY:
                    empty_pages.append(page_no)
                    pages.append(
                        ExtractedPage(
                            page_number=page_no,
                            text="",
                            raw_text=math_ext.raw_text,
                            char_count=0,
                            image_count=img_count,
                            status="empty",
                            warning=(
                                f"Page {page_no} of '{path.name}' contains only running header/footer or NOTE boilerplate."
                            ),
                            formulas_reconstructed=math_ext.formulas_reconstructed,
                            has_uncertain_formula=math_ext.has_uncertain_formula,
                            formula_warnings=math_ext.formula_warnings,
                            page_chapter=page_chapter,
                        )
                    )
                else:
                    pages.append(
                        ExtractedPage(
                            page_number=page_no,
                            text=math_ext.text,
                            raw_text=math_ext.raw_text,
                            char_count=len(math_ext.text),
                            image_count=img_count,
                            status="text",
                            formulas_reconstructed=math_ext.formulas_reconstructed,
                            has_uncertain_formula=math_ext.has_uncertain_formula,
                            formula_warnings=math_ext.formula_warnings,
                            page_chapter=page_chapter,
                        )
                    )
            except Exception as exc:
                err_msg = f"Failed to extract page {page_no} of '{path.name}': {type(exc).__name__}: {exc}"
                errors.append(err_msg)
                pages.append(
                    ExtractedPage(
                        page_number=page_no,
                        text="",
                        raw_text="",
                        char_count=0,
                        image_count=0,
                        status="error",
                        warning=err_msg,
                        page_chapter=page_chapter,
                    )
                )
    finally:
        doc.close()

    return DocumentExtractionResult(
        metadata=meta,
        total_pages=len(pages),
        pages=pages,
        empty_pages=empty_pages,
        image_only_pages=image_only_pages,
        skipped_pages=skipped_pages,
        uncertain_formula_pages=uncertain_formula_pages,
        formulas_reconstructed=total_formulas_reconstructed,
        errors=errors,
        succeeded=len(errors) == 0,
    )


def _load_manifest_overrides(directory: Path) -> dict[str, dict[str, Any]]:
    manifest_path = directory / "manifest.json"
    if not manifest_path.exists():
        return {}
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): v for k, v in raw.items() if isinstance(v, dict)}
    except Exception:
        pass
    return {}


def load_curriculum_directory(
    directory: Path | str,
    *,
    board: str = "CBSE",
    class_level: int = 10,
    chapter: str = "Quadratic Equations",
) -> list[DocumentExtractionResult]:
    """
    Load all PDF files in a curriculum directory cleanly in sorted order.
    Optional manifest.json maps filename -> provenance & page-selection metadata:
      {source_title, source_organisation, board, class_level, chapter,
       include_pages, section_filter, page_chapters}.
    """
    dir_path = Path(directory)
    if not dir_path.exists():
        return []

    overrides_map = _load_manifest_overrides(dir_path)
    pdf_files = sorted(p for p in dir_path.glob("*.pdf") if p.is_file())
    results: list[DocumentExtractionResult] = []

    for pdf_path in pdf_files:
        override = overrides_map.get(pdf_path.name)
        meta = _default_metadata_for_pdf(
            pdf_path,
            board=board,
            class_level=class_level,
            chapter=chapter,
            overrides=override,
        )
        results.append(load_pdf_document(pdf_path, metadata=meta))
    return results
