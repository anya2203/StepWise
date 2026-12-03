from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Optional

# Verified Adobe Symbol Private-Use-Area (0xF000..0xF0FF) glyph mappings used in
# legacy PageMaker / MathType NCERT PDFs and Word-exported CBSE syllabus PDFs.
ADOBE_SYMBOL_PUA_MAP: dict[str, str] = {
    "\uf028": "(",
    "\uf029": ")",
    "\uf02b": "+",
    "\uf02d": "-",
    "\uf03d": "=",
    "\uf061": "α",
    "\uf062": "β",
    "\uf067": "γ",
    "\uf0a3": "≤",
    "\uf0b1": "±",
    "\uf0b3": "≥",
    "\uf0b4": "×",
    "\uf0b7": "•",
    "\uf0b8": "÷",
    "\uf0b9": "≠",
    "\uf0d0": "∠",
    "\uf0d6": "√",
    "\uf0d7": "·",
}

_BOILERPLATE_LINE_RE = re.compile(
    r"^(?:Reprint\s+\d{4}\s*[-–]\s*\d{2,4}|(?:\d{1,3}\s+)?(?:MATHEMATICS|QUADRATIC\s+EQUATIONS)(?:\s+\d{1,3})?|NOTE|\d{1,3})$",
    flags=re.IGNORECASE,
)


def normalize_math_char(ch: str) -> tuple[str, Optional[str]]:
    """
    Normalize a single extracted PDF character without guessing missing symbols.
    Returns (normalized_char, unmapped_pua_code_or_None).
    """
    if ch in ADOBE_SYMBOL_PUA_MAP:
        return ADOBE_SYMBOL_PUA_MAP[ch], None
    code = ord(ch)
    if 0xE000 <= code <= 0xF8FF:
        return ch, f"U+{code:04X}"
    # Mathematical Alphanumeric Symbols (e.g. italic 𝑎, 𝑏, 𝑐, 𝑥 in CBSE syllabus PDF)
    if 0x1D400 <= code <= 0x1D7FF:
        return unicodedata.normalize("NFKC", ch), None
    if ch in ("–", "−"):
        return "-", None
    return ch, None


def normalize_math_text(text: str) -> tuple[str, list[str]]:
    """
    Normalize Adobe Symbol PUA glyphs and Unicode math italic characters in plain text.
    Returns (normalized_text, list_of_unmapped_pua_warnings).
    """
    out: list[str] = []
    unmapped: set[str] = set()
    for ch in text:
        norm, bad = normalize_math_char(ch)
        out.append(norm)
        if bad is not None:
            unmapped.add(bad)
    warnings = [
        f"Unmapped Private-Use-Area glyph {code} encountered during normalization."
        for code in sorted(unmapped)
    ]
    return "".join(out), warnings


@dataclass
class _MathToken:
    x0: float
    y0: float
    x1: float
    y1: float
    anchor_y: float
    size: float
    text: str
    flags: int = 0
    is_formula: bool = False


@dataclass
class MathPageExtraction:
    text: str
    raw_text: str
    formulas_reconstructed: int = 0
    has_uncertain_formula: bool = False
    formula_warnings: list[str] = field(default_factory=list)
    is_boilerplate_only: bool = False


def _is_simple_atom(expr: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9]+", expr.strip()))


def _format_radical(inner: str) -> str:
    cleaned = inner.strip()
    if _is_simple_atom(cleaned):
        return f"√{cleaned}"
    return f"√({cleaned})"


def _format_fraction(num: str, den: str) -> str:
    n = num.strip()
    d = den.strip()
    # Keep simple fractions crisp (2/3, 1/8, -b/(2a)); parenthesize compound expressions
    n_fmt = n if re.fullmatch(r"[-+]?[A-Za-z0-9√^]+", n) else f"({n})"
    d_fmt = d if re.fullmatch(r"[A-Za-z0-9]+", d) else f"({d})"
    if re.fullmatch(r"\d+[A-Za-z]+", d):
        # 2a in denominator should be grouped as (2a) for unambiguous inline algebra
        d_fmt = f"({d})"
    return f"{n_fmt}/{d_fmt}"


def _render_linear_tokens(tokens: list[_MathToken]) -> str:
    """
    Render a horizontally ordered list of glyphs/formula tokens on one baseline,
    converting verified small raised superscripts into ^exponent notation.
    """
    if not tokens:
        return ""

    ordered = sorted(tokens, key=lambda t: (t.x0, t.y0))
    non_formula_sizes = [t.size for t in ordered if not t.is_formula and t.text.strip()]
    line_base_size = sorted(non_formula_sizes)[len(non_formula_sizes) // 2] if non_formula_sizes else 10.5
    normal_y1s = [
        t.y1 for t in ordered if not t.is_formula and t.text.strip() and t.size >= 0.8 * line_base_size
    ]
    line_base_y1 = sorted(normal_y1s)[len(normal_y1s) // 2] if normal_y1s else max(t.y1 for t in ordered)

    parts: list[str] = []
    prev: Optional[_MathToken] = None
    in_superscript = False
    sup_buf: list[str] = []

    def flush_sup() -> None:
        nonlocal in_superscript, sup_buf
        if sup_buf:
            sup_str = "".join(sup_buf).strip()
            if sup_str:
                parts.append(f"^{sup_str}")
            sup_buf = []
        in_superscript = False

    for tok in ordered:
        txt = tok.text
        if not txt:
            continue

        is_sup = (
            not tok.is_formula
            and bool(re.fullmatch(r"[0-9a-zA-Z+-]+", txt))
            and tok.size <= 0.78 * line_base_size
            and tok.y1 < line_base_y1 - 1.5
            and prev is not None
            and (tok.x0 - prev.x1) <= max(4.5, 0.45 * line_base_size)
        )

        if is_sup:
            in_superscript = True
            sup_buf.append(txt)
            prev = tok
            continue

        if in_superscript:
            flush_sup()

        if prev is not None:
            gap = tok.x0 - prev.x1
            if txt == " ":
                if parts and not parts[-1].endswith(" "):
                    parts.append(" ")
                prev = tok
                continue
            # Insert a space when horizontal visual gap indicates word/operator separation
            prev_ch = parts[-1][-1] if parts and parts[-1] else ""
            if gap > max(1.8, 0.17 * line_base_size) and prev_ch not in (" ", "(", "["):
                if txt not in (",", ".", ";", ":", ")", "]", "°"):
                    parts.append(" ")
            elif tok.is_formula and prev_ch and prev_ch not in (" ", "(", "=", "-", "+", "±"):
                if gap > 0.6:
                    parts.append(" ")

        if txt == " " and (not parts or parts[-1].endswith(" ")):
            prev = tok
            continue

        parts.append(txt)
        prev = tok

    flush_sup()
    rendered = "".join(parts)
    # Clean spacing around operators inside formulas while keeping prose intact
    rendered = re.sub(r"[ \t]+", " ", rendered).strip()
    return rendered


def _extract_math_primitives(
    page: Any,
) -> tuple[list[tuple[float, float, float, float]], list[tuple[float, float, float, float]]]:
    """
    Detect in-body vector horizontal fraction bars and square-root radical polylines
    directly from PyMuPDF vector drawings.
    """
    page_w = float(page.rect.width)
    page_h = float(page.rect.height)
    frac_bars: list[tuple[float, float, float, float]] = []
    raw_radicals: list[tuple[float, float, float, float]] = []

    for dr in page.get_drawings():
        r = dr.get("rect")
        if r is None:
            continue
        x0, y0, x1, y1 = float(r.x0), float(r.y0), float(r.x1), float(r.y1)
        # Skip printer crop marks, page borders, and top/bottom running rules
        if x0 < 15.0 or x1 > page_w - 15.0 or y0 < 45.0 or y1 > page_h - 45.0:
            continue

        items = dr.get("items", [])
        if not items or not all(it[0] == "l" for it in items):
            continue

        w = x1 - x0
        h = y1 - y0

        # Fraction bar: single dark horizontal stroke
        if len(items) == 1 and h <= 1.2 and 4.5 <= w <= 150.0:
            # Exclude bright colored decorative header bars (e.g. cyan NCERT rule)
            color = dr.get("color") or dr.get("fill")
            if isinstance(color, (list, tuple)) and len(color) >= 3:
                if max(color[:3]) > 0.45 and (max(color[:3]) - min(color[:3])) > 0.2:
                    continue
            frac_bars.append((x0, y0, x1, y1))

        # Radical hook + horizontal top overbar: 4-6 line segments
        elif 4 <= len(items) <= 6 and 8.0 <= h <= 45.0 and 6.0 <= w <= 130.0:
            # Verify there is a horizontal top overbar segment near y0
            has_top_overbar = False
            for it in items:
                p1, p2 = it[1], it[2]
                if abs(p1.y - p2.y) <= 1.5 and abs(p1.y - y0) <= 2.5 and abs(p2.x - p1.x) >= 3.0:
                    has_top_overbar = True
                    break
            if has_top_overbar:
                raw_radicals.append((x0, y0, x1, y1))

    # Deduplicate overlapping double-stroked radical paths (MathType emits 2 strokes per √)
    radicals: list[tuple[float, float, float, float]] = []
    for rad in sorted(raw_radicals, key=lambda b: (b[1], b[0])):
        if not any(
            abs(rad[0] - e[0]) < 2.5 and abs(rad[1] - e[1]) < 2.5 and abs(rad[2] - e[2]) < 2.5
            for e in radicals
        ):
            radicals.append(rad)

    # Deduplicate overlapping fraction bars
    dedup_fracs: list[tuple[float, float, float, float]] = []
    for fb in sorted(frac_bars, key=lambda b: (b[1], b[0])):
        if not any(
            abs(fb[0] - e[0]) < 2.0 and abs(fb[1] - e[1]) < 2.0 and abs(fb[2] - e[2]) < 2.0
            for e in dedup_fracs
        ):
            dedup_fracs.append(fb)

    return dedup_fracs, radicals


def _is_boilerplate_only(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return True
    meaningful = [ln for ln in lines if not _BOILERPLATE_LINE_RE.match(ln)]
    return len(" ".join(meaningful).strip()) < 12


def extract_page_with_math_layout(page: Any) -> MathPageExtraction:
    """
    Extract text from a PyMuPDF page while:
      1. Preserving the unmodified raw_text for auditing.
      2. Normalizing verified Adobe Symbol PUA glyphs and Unicode italic math letters.
      3. Reconstructing vector-drawn square roots (√) and stacked fractions (a/b)
         directly from character bounding boxes and vector paths (no guessing).
      4. Flagging any unmapped PUA glyph or ambiguous fraction/radical explicitly.
      5. Stripping running headers/footers and detecting boilerplate-only NOTE pages.
    """
    raw_text = (page.get_text("text") or "").strip()
    if not raw_text:
        return MathPageExtraction(text="", raw_text="", is_boilerplate_only=True)

    page_h = float(page.rect.height)
    frac_bars, radicals = _extract_math_primitives(page)

    # Fast path: if the page has no vector fraction bars or radicals, normalize text directly
    # while still converting verified superscripts from rawdict and stripping running headers/footers.
    rawdict = page.get_text("rawdict")
    tokens: list[_MathToken] = []
    unmapped_pua: set[str] = set()
    formula_warnings: list[str] = []

    for block in rawdict.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                size = float(span.get("size", 10.0))
                flags = int(span.get("flags", 0))
                for ch_obj in span.get("chars", []):
                    ch = ch_obj.get("c", "")
                    if not ch:
                        continue
                    x0, y0, x1, y1 = [float(v) for v in ch_obj["bbox"]]
                    norm_ch, bad_pua = normalize_math_char(ch)
                    if bad_pua is not None:
                        unmapped_pua.add(bad_pua)
                    tokens.append(
                        _MathToken(
                            x0=x0,
                            y0=y0,
                            x1=x1,
                            y1=y1,
                            anchor_y=0.5 * (y0 + y1),
                            size=size,
                            text=norm_ch,
                            flags=flags,
                        )
                    )

    for code in sorted(unmapped_pua):
        formula_warnings.append(f"Unmapped Private-Use-Area glyph {code} found on page.")

    # Resolve nested math boxes (radicals & fractions) innermost-first by bounding box area
    primitives: list[tuple[float, str, tuple[float, float, float, float]]] = []
    for rad in radicals:
        area = (rad[2] - rad[0]) * (rad[3] - rad[1])
        primitives.append((area, "radical", rad))
    for fb in frac_bars:
        # Approximate vertical box height of a fraction as 26pt for innermost ordering
        area = (fb[2] - fb[0]) * 26.0
        primitives.append((area, "fraction", fb))

    primitives.sort(key=lambda item: item[0])

    formulas_reconstructed = 0
    for _area, kind, box in primitives:
        if kind == "radical":
            rx0, ry0, rx1, ry1 = box
            inside: list[int] = []
            for idx, tok in enumerate(tokens):
                if not tok.text.strip():
                    continue
                cx = 0.5 * (tok.x0 + tok.x1)
                cy = 0.5 * (tok.y0 + tok.y1)
                if (rx0 + 1.5) <= cx <= (rx1 + 2.5) and (ry0 - 2.0) <= cy <= (ry1 + 2.5):
                    inside.append(idx)

            if not inside:
                formula_warnings.append(
                    f"Radical drawing at bbox {[round(v, 1) for v in box]} contained no extractable text."
                )
                continue

            inner_tokens = [tokens[i] for i in inside]
            inner_str = _render_linear_tokens(inner_tokens)
            if not inner_str:
                formula_warnings.append(
                    f"Radical drawing at bbox {[round(v, 1) for v in box]} rendered empty radicand."
                )
                continue

            base_size = max(t.size for t in inner_tokens)
            rad_tok = _MathToken(
                x0=rx0,
                y0=ry0,
                x1=max(rx1, max(t.x1 for t in inner_tokens)),
                y1=max(ry1, max(t.y1 for t in inner_tokens)),
                anchor_y=0.5 * (ry0 + ry1),
                size=base_size,
                text=_format_radical(inner_str),
                is_formula=True,
            )
            inside_set = set(inside)
            tokens = [t for i, t in enumerate(tokens) if i not in inside_set]
            tokens.append(rad_tok)
            formulas_reconstructed += 1

        elif kind == "fraction":
            fx0, fy, fx1, _ = box
            # Select only the immediate single row above and below the fraction bar
            # (never reach across inter-line whitespace into an adjacent prose line).
            raw_num: list[int] = []
            raw_den: list[int] = []
            for idx, tok in enumerate(tokens):
                if not tok.text.strip():
                    continue
                cx = 0.5 * (tok.x0 + tok.x1)
                cy = 0.5 * (tok.y0 + tok.y1)
                if not ((fx0 - 2.0) <= cx <= (fx1 + 2.0)):
                    continue
                if (fy - 16.5) <= cy < fy and tok.y1 <= fy + 2.0:
                    raw_num.append(idx)
                elif fy < cy <= (fy + 16.0) and tok.y0 >= fy - 2.0:
                    raw_den.append(idx)

            def _keep_closest_band(indices: list[int], above: bool) -> list[int]:
                if not indices:
                    return []
                # Anchor on the token closest to fy, then keep tokens sharing that visual row
                # (including superscripts slightly above the numerator row).
                ordered_idx = sorted(
                    indices,
                    key=lambda i: (fy - tokens[i].y1) if above else (tokens[i].y0 - fy),
                )
                closest = tokens[ordered_idx[0]]
                anchor_y0, anchor_y1 = closest.y0, closest.y1
                kept: list[int] = []
                for i in ordered_idx:
                    t = tokens[i]
                    if above:
                        # Must overlap vertically with the closest row or sit immediately above it as superscript
                        if t.y1 >= anchor_y0 - 2.0:
                            kept.append(i)
                    else:
                        if t.y0 <= anchor_y1 + 2.0:
                            kept.append(i)
                return kept

            num_candidates = _keep_closest_band(raw_num, above=True)
            den_candidates = _keep_closest_band(raw_den, above=False)

            # Diagram horizontal lines (e.g., Fig. 4.2) have no numerator or denominator text
            if not num_candidates and not den_candidates:
                continue

            if not num_candidates or not den_candidates:
                # Could be an underline or diagram label near a horizontal line; flag only if math-like
                present = [tokens[i].text for i in (num_candidates or den_candidates)]
                if any(ch.isdigit() or ch in "xyzabc±√" for ch in "".join(present)):
                    formula_warnings.append(
                        f"Incomplete fraction around bar {[round(v, 1) for v in box]} "
                        f"(num_tokens={len(num_candidates)}, den_tokens={len(den_candidates)})."
                    )
                continue

            num_tokens = [tokens[i] for i in num_candidates]
            den_tokens = [tokens[i] for i in den_candidates]
            num_str = _render_linear_tokens(num_tokens)
            den_str = _render_linear_tokens(den_tokens)

            if not num_str or not den_str:
                formula_warnings.append(
                    f"Empty rendered fraction part at bar {[round(v, 1) for v in box]}."
                )
                continue

            all_used = num_tokens + den_tokens
            frac_tok = _MathToken(
                x0=min(fx0, min(t.x0 for t in all_used)),
                y0=min(t.y0 for t in all_used),
                x1=max(fx1, max(t.x1 for t in all_used)),
                y1=max(t.y1 for t in all_used),
                anchor_y=fy,
                size=max(t.size for t in all_used),
                text=_format_fraction(num_str, den_str),
                is_formula=True,
            )
            used_set = set(num_candidates) | set(den_candidates)
            tokens = [t for i, t in enumerate(tokens) if i not in used_set]
            tokens.append(frac_tok)
            formulas_reconstructed += 1

    # Cluster tokens into visual lines using baseline anchor_y
    non_space_tokens = [t for t in tokens if t.text != "\n"]
    if not non_space_tokens:
        return MathPageExtraction(
            text="",
            raw_text=raw_text,
            formulas_reconstructed=formulas_reconstructed,
            has_uncertain_formula=len(formula_warnings) > 0,
            formula_warnings=formula_warnings,
            is_boilerplate_only=True,
        )

    non_space_tokens.sort(key=lambda t: (t.anchor_y, t.x0))
    lines: list[list[_MathToken]] = []
    line_anchors: list[float] = []

    for tok in non_space_tokens:
        placed = False
        # Attach to closest existing line within vertical tolerance
        best_idx = -1
        best_dist = 999.0
        for l_idx, ly in enumerate(line_anchors):
            tol = 7.5 if tok.is_formula else 5.5
            dist = abs(tok.anchor_y - ly)
            if dist <= tol and dist < best_dist:
                best_dist = dist
                best_idx = l_idx
        if best_idx >= 0:
            lines[best_idx].append(tok)
            # Keep anchor stable using median of non-superscript tokens
            normals = [t.anchor_y for t in lines[best_idx] if t.size >= 8.0]
            if normals:
                normals.sort()
                line_anchors[best_idx] = normals[len(normals) // 2]
            placed = True
        if not placed:
            lines.append([tok])
            line_anchors.append(tok.anchor_y)

    # Sort lines top-to-bottom and assemble paragraphs using vertical gaps
    line_pairs = sorted(zip(line_anchors, lines), key=lambda pair: pair[0])
    rendered_lines: list[tuple[float, float, str]] = []
    for _ly, l_toks in line_pairs:
        txt = _render_linear_tokens(l_toks)
        if not txt or _BOILERPLATE_LINE_RE.match(txt):
            continue
        y_min = min(t.y0 for t in l_toks)
        y_max = max(t.y1 for t in l_toks)
        rendered_lines.append((y_min, y_max, txt))

    if not rendered_lines:
        return MathPageExtraction(
            text="",
            raw_text=raw_text,
            formulas_reconstructed=formulas_reconstructed,
            has_uncertain_formula=len(formula_warnings) > 0,
            formula_warnings=formula_warnings,
            is_boilerplate_only=True,
        )

    out_lines: list[str] = [rendered_lines[0][2]]
    for prev_line, curr_line in zip(rendered_lines, rendered_lines[1:]):
        v_gap = curr_line[0] - prev_line[1]
        if v_gap > 8.0:
            out_lines.append("")
        out_lines.append(curr_line[2])

    final_text = "\n".join(out_lines).strip()
    is_boilerplate = _is_boilerplate_only(final_text)

    return MathPageExtraction(
        text="" if is_boilerplate else final_text,
        raw_text=raw_text,
        formulas_reconstructed=formulas_reconstructed,
        has_uncertain_formula=len(formula_warnings) > 0,
        formula_warnings=formula_warnings,
        is_boilerplate_only=is_boilerplate,
    )


def extract_syllabus_section_from_page(page: Any, section_filter: str) -> tuple[str, list[str]]:
    """
    Extract only the table row(s) matching `section_filter` from a tabular CBSE syllabus page
    using PyMuPDF's table detector, formatting Content / Competencies / Explanation cleanly.
    Returns (extracted_text, warnings).
    """
    needle = section_filter.strip().lower()
    warnings: list[str] = []
    matched_sections: list[str] = []

    tables = page.find_tables()
    for tbl in tables.tables:
        for row in tbl.extract():
            cleaned_cells = []
            for cell in row:
                if cell:
                    norm_cell, w = normalize_math_text(cell)
                    warnings.extend(w)
                    # Collapse narrow-column line wraps into clean readable sentences
                    compact = re.sub(r"\s*\n\s*", " ", norm_cell).strip()
                    compact = re.sub(r"[ \t]+", " ", compact)
                    # Put bullets and numbered items on their own lines for crisp readability
                    compact = re.sub(r"\s*•\s*", "\n• ", compact)
                    compact = re.sub(r"(?<!\d)\s+(\d+\.\s+[A-Z])", r"\n\1", compact)
                    cleaned_cells.append(compact.strip())
                else:
                    cleaned_cells.append("")

            row_joined = " ".join(cleaned_cells).lower()
            if needle in row_joined:
                # Format table columns cleanly: [S.No., Content, Competencies, Explanation]
                non_empty = [c for c in cleaned_cells if c and not re.fullmatch(r"\d+\.?", c)]
                if len(non_empty) >= 3:
                    formatted = (
                        f"CBSE Syllabus Scope — {non_empty[0]}\n\n"
                        f"Competencies:\n{non_empty[1]}\n\n"
                        f"Learning Outcomes & Explanation:\n{non_empty[2]}"
                    )
                else:
                    formatted = "\n\n".join(non_empty)
                matched_sections.append(formatted.strip())

    if not matched_sections:
        warnings.append(
            f"Section filter '{section_filter}' matched no table rows on page {page.number + 1}."
        )
        return "", warnings

    return "\n\n".join(matched_sections), warnings
