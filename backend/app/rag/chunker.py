from __future__ import annotations

import hashlib
import re

from .schemas import ChunkType, CurriculumChunk, DocumentExtractionResult, ExtractedPage, SourceMetadata

_FORMULA_LINE_RE = re.compile(
    r"(?:=|²|\^2|√|±|≠|!=|<=|>=|≥|≤|b\^?2\s*[-−]\s*4ac|ax\^?2|x\s*=|D\s*[=<>])",
    flags=re.IGNORECASE,
)

_CONTINUATION_START_RE = re.compile(
    r"^(?:where\b|provided\b|if\b|since\b|therefore\b|hence\b|thus\b|so\b|solution\s*:|step\s*\d|case\s*\d|i\.e\.,|\(\s*[ivx\d]+\s*\)|•)",
    flags=re.IGNORECASE,
)

_SECTION_BOUNDARY_RE = re.compile(
    r"^(?:(?:worked\s+)?example\s*\d*\s*:|exercise\s*[\d.]+|definition\s*:|theorem\s*:|property\s*:|rule\s*:|note\s*:|caution\s*:|common\s+(?:error|mistake|misconception)|summary\b|\d+\.\d+\s+[A-Z]|CBSE\s+Syllabus\s+Scope)",
    flags=re.IGNORECASE,
)

_HEADER_ONLY_RE = re.compile(
    r"^(?:(?:\d{1,3}\s+)?(?:MATHEMATICS|QUADRATIC\s+EQUATIONS)(?:\s+\d{1,3})?|NOTE|Reprint\s+\d{4}\s*[-–]\s*\d{2,4}|\d{1,3})$",
    flags=re.IGNORECASE,
)

_WORKED_EXAMPLE_HEADER_RE = re.compile(
    r"(?:^|\n)\s*(?:worked\s+)?example\s*\d*\s*:",
    flags=re.IGNORECASE,
)

_EXERCISE_HEADER_RE = re.compile(
    r"(?:^|\n)\s*exercise\s*[\d.]*",
    flags=re.IGNORECASE,
)


def classify_chunk_type(text: str) -> ChunkType:
    lower = text.lower().strip()

    if any(
        k in lower
        for k in (
            "misconception",
            "common mistake",
            "common error",
            "pitfall",
            "do not set",
            "cannot set each factor",
            "wrong to write",
            "caution:",
        )
    ):
        return "misconception_reference"

    # Explicit exercise sections MUST be checked before worked_example
    # (exercises often reference earlier examples, e.g. "Solve the problems given in Example 1.")
    if _EXERCISE_HEADER_RE.search(lower) or (
        lower.startswith(("solve ", "find the roots", "check whether"))
        and "solution" not in lower
    ):
        return "exercise"

    # Only classify as worked_example when there is an explicit Example header ("Example 3 :")
    # — never merely because prose says "For example, 2x^2 + x - 300 = 0".
    if _WORKED_EXAMPLE_HEADER_RE.search(lower) and ("solution" in lower or "=" in text):
        return "worked_example"

    # Explicit definitions take priority over generic theorem_or_property
    if any(
        k in lower
        for k in (
            "definition:",
            "is called the standard form",
            "is called a quadratic equation",
            "is an equation of the form ax^2 + bx + c = 0",
            "is of the form ax^2 + bx + c = 0, where a, b, c",
            "is called a root",
            "is said to be a root",
            "is called the discriminant",
            "is defined as",
            "polynomial of degree 2",
        )
    ):
        return "definition"

    if lower.startswith("cbse syllabus scope"):
        return "rule_condition"

    if any(
        k in lower
        for k in (
            "if and only if",
            "provided that",
            "provided b^2 - 4ac",
            "provided b2 - 4ac",
            "condition",
            "must equal 0",
            "must be zero",
            "nature of roots",
            "two distinct real roots",
            "two equal real roots",
            "two equal roots",
            "no real roots",
            "d > 0",
            "d = 0",
            "d < 0",
            "b² - 4ac >",
            "b^2 - 4ac >",
            "b^2 - 4ac =",
            "b^2 - 4ac <",
        )
    ):
        return "rule_condition"

    if any(
        k in lower
        for k in (
            "zero-product property",
            "zero product property",
            "equating each factor to zero",
            "quadratic formula",
            "theorem",
            "property",
            "factorisation",
            "factorization",
            "completing the square",
            "discriminant",
        )
    ):
        return "theorem_or_property"

    if any(
        k in lower
        for k in (
            "standard form",
            "roots of a quadratic equation",
        )
    ):
        return "definition"

    return "theorem_or_property"


def infer_topic(text: str, default_chapter: str = "Quadratic Equations") -> str:
    lower = text.lower()
    if lower.startswith("cbse syllabus scope"):
        return "CBSE Syllabus Scope — Quadratic Equations"
    if any(
        k in lower
        for k in (
            "zero-product",
            "zero product",
            "equating each factor to zero",
            "factorisation",
            "factorization",
            "splitting the middle",
        )
    ):
        return "Factorisation and Zero-Product Property"
    if any(
        k in lower
        for k in (
            "quadratic formula",
            "−b ±",
            "-b ±",
            "- b ±",
            "-b +/-",
            "sridharacharya",
        )
    ):
        return "Quadratic Formula"
    if any(
        k in lower
        for k in (
            "nature of roots",
            "discriminant",
            "distinct real roots",
            "equal real roots",
            "equal roots",
            "no real roots",
            "b² - 4ac",
            "b^2 - 4ac",
            "b² − 4ac",
        )
    ):
        return "Discriminant and Nature of Roots"
    if any(k in lower for k in ("completing the square",)):
        return "Completing the Square"
    if any(
        k in lower
        for k in (
            "standard form",
            "ax² + bx + c",
            "ax^2 + bx + c",
            "degree 2",
            "a ≠ 0",
            "a != 0",
        )
    ):
        return "Standard Form and Definition"
    return default_chapter


def _normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _is_junk_unit(unit: str) -> bool:
    lines = [ln.strip() for ln in unit.splitlines() if ln.strip()]
    if not lines:
        return True
    meaningful = [ln for ln in lines if not _HEADER_ONLY_RE.match(ln)]
    joined = " ".join(meaningful).strip()
    return len(joined) < 20


def _expand_summary_block(block: str) -> list[str]:
    """
    If a block is a numbered chapter summary (e.g. '4.5 Summary\nIn this chapter...\n1. ...\n2. ...'),
    split each numbered summary point into its own self-contained chunk prefixed with the
    summary heading so individual rules (standard form, factorisation, quadratic formula,
    discriminant) retrieve cleanly without diluting one another.
    """
    lines = block.splitlines()
    if not lines or not re.match(r"^(?:\d+\.\d+\s+)?summary\b", lines[0], re.IGNORECASE):
        return [block]

    heading = lines[0].strip()
    body_lines = lines[1:]
    items: list[list[str]] = []
    current: list[str] = []

    for line in body_lines:
        if re.match(r"^\d+\.\s+", line):
            if current:
                items.append(current)
            current = [line]
        elif current:
            current.append(line)

    if current:
        items.append(current)

    if len(items) < 2:
        return [block]

    return [f"{heading} — " + "\n".join(item).strip() for item in items]


def _split_into_math_units(page_text: str, max_chunk_chars: int = 1100) -> list[str]:
    """
    Split a page into cohesive mathematical units while keeping formulas bound to
    their explanations, conditions, and worked-example solutions, and filtering out
    running-header / boilerplate fragments.
    """
    normalized = _normalize_whitespace(page_text)
    if not normalized:
        return []

    raw_blocks = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
    if not raw_blocks:
        return []

    # Split on explicit mathematical section boundaries even when PyMuPDF emits single newlines
    raw_paragraphs: list[str] = []
    for block in raw_blocks:
        lines = block.splitlines()
        buf: list[str] = []
        for line in lines:
            if buf and _SECTION_BOUNDARY_RE.match(line):
                raw_paragraphs.append("\n".join(buf).strip())
                buf = [line]
            else:
                buf.append(line)
        if buf:
            raw_paragraphs.append("\n".join(buf).strip())

    # Step 1: Merge formulas and continuation lines with their neighbouring explanation
    merged: list[str] = []
    for para in raw_paragraphs:
        if _is_junk_unit(para):
            continue
        if not merged:
            merged.append(para)
            continue

        prev = merged[-1]
        starts_new_section = bool(_SECTION_BOUNDARY_RE.match(para))
        is_short_formula_only = len(para) < 180 and bool(_FORMULA_LINE_RE.search(para))
        is_continuation = bool(_CONTINUATION_START_RE.match(para))
        prev_is_header_or_prompt = (
            len(prev) < 140
            or prev.endswith(":")
            or bool(
                re.match(
                    r"^(?:(?:worked\s+)?example\s*\d*|definition|theorem|property|4\.\d+\s+|CBSE\s+Syllabus\s+Scope)\b",
                    prev,
                    re.IGNORECASE,
                )
            )
        )
        prev_ends_with_formula = bool(_FORMULA_LINE_RE.search(prev.splitlines()[-1]))

        should_attach = (
            not starts_new_section
            and (len(prev) + len(para) + 2 <= max_chunk_chars)
            and (
                is_short_formula_only
                or is_continuation
                or prev_is_header_or_prompt
                or (prev_ends_with_formula and len(para) < 260)
            )
        )

        if should_attach:
            merged[-1] = f"{prev}\n{para}"
        else:
            merged.append(para)

    # Step 2: Expand numbered chapter summaries into crisp rule chunks, and safeguard long blocks
    expanded: list[str] = []
    for block in merged:
        expanded.extend(_expand_summary_block(block))

    final_units: list[str] = []
    hard_limit = int(max_chunk_chars * 1.4)
    for block in expanded:
        if len(block) <= hard_limit:
            final_units.append(block)
            continue
        lines = block.splitlines()
        current: list[str] = []
        current_len = 0
        for line in lines:
            if current and current_len + len(line) + 1 > max_chunk_chars and not _FORMULA_LINE_RE.search(line):
                final_units.append("\n".join(current).strip())
                current = [line]
                current_len = len(line)
            else:
                current.append(line)
                current_len += len(line) + 1
        if current:
            final_units.append("\n".join(current).strip())

    return [u for u in final_units if not _is_junk_unit(u)]


def _make_chunk_id(metadata: SourceMetadata, chapter: str, page_number: int, idx: int, content: str) -> str:
    digest = hashlib.sha1(
        f"{metadata.board}|{metadata.class_level}|{chapter}|{metadata.source_file}|p{page_number}|{idx}|{content[:120]}".encode(
            "utf-8"
        )
    ).hexdigest()[:12]
    return f"chk-{digest}"


def chunk_extracted_page(
    page: ExtractedPage,
    metadata: SourceMetadata,
    *,
    max_chunk_chars: int = 1100,
) -> list[CurriculumChunk]:
    if page.status != "text" or not page.text.strip():
        return []

    effective_chapter = page.page_chapter or metadata.chapter
    units = _split_into_math_units(page.text, max_chunk_chars=max_chunk_chars)
    chunks: list[CurriculumChunk] = []
    for idx, unit in enumerate(units):
        chunks.append(
            CurriculumChunk(
                chunk_id=_make_chunk_id(metadata, effective_chapter, page.page_number, idx, unit),
                content=unit,
                source_title=metadata.source_title,
                source_organisation=metadata.source_organisation,
                board=metadata.board,
                class_level=metadata.class_level,
                chapter=effective_chapter,
                topic=infer_topic(unit, default_chapter=effective_chapter),
                chunk_type=classify_chunk_type(unit),
                page_number=page.page_number,
                source_file=metadata.source_file,
                has_uncertain_formula=page.has_uncertain_formula,
                formula_warnings=list(page.formula_warnings),
            )
        )
    return chunks


def chunk_document(
    extraction: DocumentExtractionResult,
    *,
    max_chunk_chars: int = 1100,
) -> list[CurriculumChunk]:
    chunks: list[CurriculumChunk] = []
    for page in extraction.pages:
        chunks.extend(chunk_extracted_page(page, extraction.metadata, max_chunk_chars=max_chunk_chars))
    return chunks
