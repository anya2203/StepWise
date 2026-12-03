from __future__ import annotations

import base64
import math
import re
from typing import Any, Optional

from pydantic import BaseModel, Field

from ..config import settings
from ..models import BoundingBox, ExtractedStep, ReadabilityStatus, TopicName, VisionExtractionResult


class VisionServiceUnavailableError(RuntimeError):
    """Raised when live Gemini Vision is requested without credentials or fails."""


class _GeminiStepPayload(BaseModel):
    step_number: int = Field(description="1-based line number of the handwritten step.")
    line_id: Optional[str] = Field(
        default=None,
        description="Optional stable identifier for this handwritten line (e.g. 'L1', 'L2').",
    )
    image_index: Optional[int] = Field(
        default=0,
        description="0-based index of the handwritten solution photo containing this line (0 for Photo 2).",
    )
    raw_text: str = Field(description="Exact transcription of what the student wrote on this line.")
    normalized_expression: str = Field(
        description=(
            "Clean ASCII math expression parseable by SymPy, e.g. '(x - 2)*(x + 3) = 6', "
            "'x - 2 = 6 OR x + 3 = 6', 'x = 8 OR x = 3'. Preserve any mistakes the student made — NEVER correct them."
        )
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Handwriting legibility/transcription confidence from 0.0 to 1.0.",
    )
    ocr_note: Optional[str] = Field(
        default=None,
        description="Brief note if handwriting is ambiguous, smudged, or crossed out.",
    )
    bbox: Optional[list[int]] = Field(
        default=None,
        description=(
            "Optional tight bounding box [ymin, xmin, ymax, xmax] normalized to 0-1000 around this handwritten line "
            "in Photo 2. Set to null if the line position is uncertain."
        ),
    )
    bboxes: Optional[list[list[int]]] = Field(
        default=None,
        description=(
            "Optional list of [ymin, xmin, ymax, xmax] boxes (0-1000) ONLY when a single mathematical step wraps "
            "across multiple visual lines in Photo 2."
        ),
    )
    bbox_confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional confidence (0.0 to 1.0) for the reported bounding box coordinates.",
    )


class _GeminiVisionPayload(BaseModel):
    question_text: str = Field(description="Full printed/written maths question from Photo 1.")
    question_expression: str = Field(
        description="Core mathematical equation or expression from Photo 1 in clean SymPy-ready ASCII."
    )
    topic: TopicName = Field(description="Closest matching supported algebra skill.")
    target_variable: str = Field(default="x", description="Primary unknown variable to solve for, e.g. 'x'.")
    question_confidence: float = Field(ge=0.0, le=1.0, description="Confidence reading the question image.")
    readability_status: ReadabilityStatus = Field(
        default="clear",
        description="'clear' if legible, 'partial' if some lines are smudged/ambiguous, 'unreadable' if photo cannot be read.",
    )
    is_out_of_scope: bool = Field(
        default=False,
        description="True if the question is outside single-variable linear equations and factored-product quadratics (e.g. calculus, geometry proof, matrices, trigonometry).",
    )
    scope_note: Optional[str] = Field(
        default=None,
        description="If is_out_of_scope is True, briefly explain what topic was detected.",
    )
    steps: list[_GeminiStepPayload] = Field(
        description="Ordered list of every handwritten mathematical step from Photo 2, preserving original order and student mistakes."
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Photo quality or legibility warnings (blur, glare, cropped edge, ambiguous digits).",
    )


VISION_EXTRACTION_PROMPT = """You are a careful mathematics handwriting transcriber for Class 10 students.
You are given TWO photographs:
1. Photo 1: The mathematics QUESTION.
2. Photo 2: The student's HANDWRITTEN attempted solution.

CRITICAL RULES:
- Transcribe EXACTLY what the student wrote on each line of Photo 2, preserving the ORIGINAL line order.
- NEVER fix, silently correct, or improve the student's mathematical mistakes! An independent SymPy verifier checks correctness later.
- Output normalized_expression in clean ASCII algebra: use ^ for exponents, * where helpful, sqrt(...) for square roots, 'OR' between branched equations (like 'x - 2 = 6 OR x + 3 = 6'), and '=' for equations.
- Be honest about confidence: if a sign (+ vs -), digit (2 vs 3, 5 vs S), exponent, or parenthesis is ambiguous or messy, set confidence below 0.80 and add a brief ocr_note so the student can clarify without being blamed for an OCR error.
- For each handwritten solution line in Photo 2, optionally return a tight normalized bounding box `bbox` as `[ymin, xmin, ymax, xmax]` in integers from 0 to 1000 (where 0 is top/left edge and 1000 is bottom/right edge of Photo 2). If a single mathematical step wraps across two visual lines, you may return `bboxes` with both boxes. If you are uncertain about the coordinates, return `null` for `bbox` — NEVER invent or guess coordinates.
- If the handwriting is severely blurry or unreadable, set readability_status='unreadable' and explain in warnings.
- Classify topic into one of: "One-step equations", "Two-step equations", "Variables on both sides", "Distributive property", "Factored quadratic equations".
- If the question is outside linear equations and simple factored quadratics (e.g., calculus, geometry proofs, trigonometry, statistics), set is_out_of_scope=true and fill scope_note.
Return ONLY valid JSON conforming to the requested schema.
"""


_MIN_BOX_SPAN = 5


def validate_and_sanitize_bbox(
    raw_box: Any,
    confidence: Optional[float] = None,
) -> Optional[BoundingBox]:
    """
    Validate a raw [ymin, xmin, ymax, xmax] bounding box in normalized 0..1000 coordinates.
    Rejects malformed, non-numeric, out-of-range, inverted, or collapsed boxes cleanly.
    """
    if not isinstance(raw_box, (list, tuple)) or len(raw_box) != 4:
        return None

    coords: list[int] = []
    for val in raw_box:
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return None
        if not math.isfinite(val):
            return None
        int_val = int(round(val))
        if int_val < 0 or int_val > 1000:
            return None
        coords.append(int_val)

    ymin, xmin, ymax, xmax = coords
    if ymin >= ymax or xmin >= xmax:
        return None
    if (ymax - ymin) < _MIN_BOX_SPAN or (xmax - xmin) < _MIN_BOX_SPAN:
        return None

    clean_conf: Optional[float] = None
    if confidence is not None and not isinstance(confidence, bool) and isinstance(confidence, (int, float)):
        if math.isfinite(confidence) and 0.0 <= float(confidence) <= 1.0:
            clean_conf = round(float(confidence), 2)

    try:
        return BoundingBox(ymin=ymin, xmin=xmin, ymax=ymax, xmax=xmax, confidence=clean_conf)
    except Exception:
        return None


def sanitize_step_bboxes(
    raw_bbox: Any = None,
    raw_bboxes: Any = None,
    bbox_confidence: Optional[float] = None,
) -> list[BoundingBox]:
    """Return deduplicated, server-validated bounding boxes for a single extracted step."""
    candidates: list[Any] = []
    if isinstance(raw_bboxes, list) and raw_bboxes:
        candidates.extend(raw_bboxes)
    elif raw_bbox is not None:
        candidates.append(raw_bbox)

    valid: list[BoundingBox] = []
    seen: set[tuple[int, int, int, int]] = set()
    for item in candidates:
        box = validate_and_sanitize_bbox(item, confidence=bbox_confidence)
        if box is None:
            continue
        key = (box.ymin, box.xmin, box.ymax, box.xmax)
        if key not in seen:
            seen.add(key)
            valid.append(box)
    return valid


def _extract_json_text(raw_text: str) -> str:
    stripped = raw_text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    return stripped.strip()


def _candidate_vision_models() -> list[str]:
    ordered = [
        settings.gemini_vision_model,
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-4-hydrogen",
    ]
    seen: list[str] = []
    for m in ordered:
        if m and m not in seen:
            seen.append(m)
    return seen


def extract_from_photos(
    question_bytes: bytes,
    question_mime: str,
    solution_bytes: bytes,
    solution_mime: str,
    solution_image_id: Optional[str] = None,
) -> VisionExtractionResult:
    """
    Recognise a maths question photo and handwritten solution photo using Gemini Vision.
    Automatically fails over across current Gemini models on transient 503 high-demand spikes.
    NEVER fabricates OCR when GEMINI_API_KEY is missing or all API calls fail.
    """
    if not settings.has_gemini_key:
        raise VisionServiceUnavailableError(
            "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY=<your-key> in backend/.env to run live photo recognition, "
            "or try the guided demonstrations below."
        )

    try:
        from google import genai
    except ImportError as exc:
        raise VisionServiceUnavailableError(f"google-genai SDK is not installed: {exc}") from exc

    q_b64 = base64.b64encode(question_bytes).decode("utf-8")
    s_b64 = base64.b64encode(solution_bytes).decode("utf-8")
    q_mime = question_mime if question_mime.startswith("image/") else "image/jpeg"
    s_mime = solution_mime if solution_mime.startswith("image/") else "image/jpeg"

    client = genai.Client(api_key=settings.gemini_api_key.strip())
    schema = _GeminiVisionPayload.model_json_schema()

    payload: Optional[_GeminiVisionPayload] = None
    used_model = settings.gemini_vision_model
    last_error: Optional[Exception] = None

    for model_name in _candidate_vision_models():
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=[
                    {"type": "text", "text": VISION_EXTRACTION_PROMPT},
                    {"type": "text", "text": "Photo 1 (Mathematics Question):"},
                    {"type": "image", "data": q_b64, "mime_type": q_mime},
                    {"type": "text", "text": "Photo 2 (Student's Handwritten Attempt):"},
                    {"type": "image", "data": s_b64, "mime_type": s_mime},
                ],
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema,
                },
                timeout=25.0,
            )
            raw_output = interaction.output_text
            if not raw_output:
                raise VisionServiceUnavailableError(f"Gemini model {model_name} returned an empty response.")
            payload = _GeminiVisionPayload.model_validate_json(_extract_json_text(raw_output))
            used_model = model_name
            break
        except Exception as exc:
            last_error = exc
            err_str = str(exc).lower()
            # Fail over to next current model on transient availability/rate/404 issues
            if any(tok in err_str for tok in ("503", "service_unavailable", "high demand", "429", "404", "timeout")):
                continue
            break

    if payload is None:
        raise VisionServiceUnavailableError(
            f"Gemini Vision recognition failed ({type(last_error).__name__}: {last_error}). "
            "Check your GEMINI_API_KEY and network connectivity, then try again."
        )

    threshold = settings.low_confidence_threshold
    warnings = list(payload.warnings)

    if payload.readability_status == "unreadable" or not payload.steps:
        warnings.append(
            "Handwriting was difficult to read clearly. You can upload a brighter photo or edit the transcript lines directly below."
        )

    if payload.is_out_of_scope:
        warnings.append(
            payload.scope_note
            or "This question looks outside StepWise's verified scope (linear equations and factored-product quadratics). You can still inspect the transcript, though SymPy verification is best tested on those skills."
        )

    line_prefix = solution_image_id or "s1"
    extracted_steps = [
        ExtractedStep(
            step_number=idx + 1,
            raw_text=step.raw_text,
            normalized_expression=step.normalized_expression,
            confidence=round(float(step.confidence), 2),
            needs_confirmation=float(step.confidence) < threshold or payload.readability_status != "clear",
            ocr_note=step.ocr_note,
            line_id=f"{line_prefix}-L{idx + 1}",
            image_id=solution_image_id,
            bboxes=sanitize_step_bboxes(
                raw_bbox=step.bbox,
                raw_bboxes=step.bboxes,
                bbox_confidence=step.bbox_confidence,
            ),
        )
        for idx, step in enumerate(payload.steps)
    ]

    if not extracted_steps:
        # Unreadable handwriting recovery: provide a single editable placeholder flagged for clarification
        extracted_steps = [
            ExtractedStep(
                step_number=1,
                raw_text="[Unreadable handwriting — please type or re-upload]",
                normalized_expression=payload.question_expression or "x = ?",
                confidence=0.2,
                needs_confirmation=True,
                ocr_note="Photo 2 could not be read reliably. Re-upload a clearer photo or edit this transcript line.",
                line_id=f"{line_prefix}-L1",
                image_id=solution_image_id,
                bboxes=[],
            )
        ]

    return VisionExtractionResult(
        question_text=payload.question_text,
        question_expression=payload.question_expression,
        topic=payload.topic,
        target_variable=payload.target_variable or "x",
        question_confidence=round(float(payload.question_confidence), 2),
        steps=extracted_steps,
        provider="gemini",
        model=used_model,
        is_demo_worksheet=False,
        readability_status=payload.readability_status,
        is_out_of_scope=payload.is_out_of_scope,
        scope_note=payload.scope_note,
        warnings=warnings,
    )
