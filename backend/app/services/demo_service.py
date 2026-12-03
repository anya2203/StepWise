from __future__ import annotations

from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw, ImageFont

from ..config import BACKEND_ROOT, settings
from ..models import (
    ConfirmedStepInput,
    DemoScenarioId,
    DemoScenarioInfo,
    ExtractedStep,
    TopicName,
    VisionExtractionResult,
)
from .vision_service import extract_from_photos

DEMO_IMAGE_DIR = BACKEND_ROOT / "data" / "demo_images"


DEMO_SCENARIOS: dict[str, dict] = {
    "signature_zero_product": {
        "id": "signature_zero_product",
        "title": "Sample 1 · Factored Quadratic — Zero-Product Property",
        "learner_id": "demo-signature-quadratic",
        "learner_name": "Sample Exercise · Factored Quadratic",
        "topic": "Factored quadratic equations",
        "target_variable": "x",
        "description": (
            "(x − 2)(x + 3) = 6 with a non-zero RHS split, coincidental partial root (x = 3), consistent follow-through, "
            "diagnostic probe, SymPy-verified rewrite, and twin transfer check."
        ),
        "expected_flow": (
            "Inspect transcript -> SymPy flags Step 2 (Zero-Product Property) + coincidental x = 3 -> "
            "Answer probe -> Verify repair -> Solve twin problem (x - 1)(x + 2) = 4."
        ),
        "question_text": "Solve for x: (x - 2)(x + 3) = 6",
        "question_expression": "(x - 2)*(x + 3) = 6",
        "question_lines": [
            "Sample Exercise · Factored Quadratic Equations",
            "Reasoning Investigation",
            "",
            "Solve the equation for x:",
            "    (x - 2)(x + 3) = 6",
        ],
        "attempt_lines": [
            "Handwritten Attempt (Sample 1)",
            "1.  (x - 2)(x + 3) = 6",
            "2.  x - 2 = 6  OR  x + 3 = 6",
            "3.  x = 8  OR  x = 3",
        ],
        "corrected_lines": [
            "Repaired Working (Sample 1)",
            "1.  (x - 2)(x + 3) = 6",
            "2.  x^2 + x - 6 = 6",
            "3.  x^2 + x - 12 = 0",
            "4.  (x + 4)(x - 3) = 0",
            "5.  x = -4  OR  x = 3",
        ],
        "extracted_steps": [
            ExtractedStep(
                step_number=1,
                raw_text="(x - 2)(x + 3) = 6",
                normalized_expression="(x - 2)*(x + 3) = 6",
                confidence=0.98,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=2,
                raw_text="x - 2 = 6 OR x + 3 = 6",
                normalized_expression="x - 2 = 6 OR x + 3 = 6",
                confidence=0.95,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=3,
                raw_text="x = 8 OR x = 3",
                normalized_expression="x = 8 OR x = 3",
                confidence=0.97,
                needs_confirmation=False,
            ),
        ],
        "corrected_steps": [
            ConfirmedStepInput(step_number=1, expression="(x - 2)*(x + 3) = 6"),
            ConfirmedStepInput(step_number=2, expression="x^2 + x - 6 = 6"),
            ConfirmedStepInput(step_number=3, expression="x^2 + x - 12 = 0"),
            ConfirmedStepInput(step_number=4, expression="(x + 4)*(x - 3) = 0"),
            ConfirmedStepInput(step_number=5, expression="x = -4 OR x = 3"),
        ],
    },
    "quick_learner": {
        "id": "quick_learner",
        "title": "Sample 2 · Variables on Both Sides — Sign Transposition",
        "learner_id": "demo-quick-learner",
        "learner_name": "Sample Exercise · Linear Sign Check",
        "topic": "Variables on both sides",
        "target_variable": "x",
        "description": "4x − 7 = 2x + 5 with a single transposition sign error on Step 2, consistent follow-through, probe, and clean repair.",
        "expected_flow": "Verify steps -> SymPy flags Step 2 transposition slip -> Diagnostic probe -> Verified repair -> Twin transfer.",
        "question_text": "Linear Equations · Variables on both sides: Solve for x: 4x - 7 = 2x + 5",
        "question_expression": "4*x - 7 = 2*x + 5",
        "question_lines": [
            "Sample Exercise · Linear Equations",
            "Skill: Variables on both sides",
            "",
            "Solve the equation for x:",
            "    4x - 7 = 2x + 5",
        ],
        "attempt_lines": [
            "Handwritten Attempt (Sample 2)",
            "1.  4x - 7 = 2x + 5",
            "2.  4x - 2x = 5 - 7",
            "3.  2x = -2",
            "4.  x = -1",
        ],
        "corrected_lines": [
            "Repaired Working (Sample 2)",
            "1.  4x - 7 = 2x + 5",
            "2.  4x - 2x = 5 + 7",
            "3.  2x = 12",
            "4.  x = 6",
        ],
        "extracted_steps": [
            ExtractedStep(
                step_number=1,
                raw_text="4x - 7 = 2x + 5",
                normalized_expression="4*x - 7 = 2*x + 5",
                confidence=0.98,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=2,
                raw_text="4x - 2x = 5 - 7",
                normalized_expression="4*x - 2*x = 5 - 7",
                confidence=0.96,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=3,
                raw_text="2x = -2",
                normalized_expression="2*x = -2",
                confidence=0.97,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=4,
                raw_text="x = -1",
                normalized_expression="x = -1",
                confidence=0.98,
                needs_confirmation=False,
            ),
        ],
        "corrected_steps": [
            ConfirmedStepInput(step_number=1, expression="4*x - 7 = 2*x + 5"),
            ConfirmedStepInput(step_number=2, expression="4*x - 2*x = 5 + 7"),
            ConfirmedStepInput(step_number=3, expression="2*x = 12"),
            ConfirmedStepInput(step_number=4, expression="x = 6"),
        ],
    },
    "confused_learner": {
        "id": "confused_learner",
        "title": "Sample 3 · Distributive Property — Low-Confidence OCR",
        "learner_id": "demo-confused-learner",
        "learner_name": "Sample Exercise · Distributive Property",
        "topic": "Distributive property",
        "target_variable": "x",
        "description": "3(2x − 4) = 2x + 8 featuring a 61% confidence OCR line requiring confirmation, incomplete bracket distribution, probe, repair, and transfer.",
        "expected_flow": "Confirm low-confidence Step 2 -> SymPy flags distribution error -> Probe & repair -> Solve twin problem.",
        "question_text": "Linear Equations · Distributive property: Solve for x: 3(2x - 4) = 2x + 8",
        "question_expression": "3*(2*x - 4) = 2*x + 8",
        "question_lines": [
            "Sample Exercise · Linear Equations",
            "Skill: Distributive property",
            "",
            "Solve the equation for x:",
            "    3(2x - 4) = 2x + 8",
        ],
        "attempt_lines": [
            "Handwritten Attempt (Sample 3 - faint line 2)",
            "1.  3(2x - 4) = 2x + 8",
            "2.  6x - 4 = 2x + 8   [faint]",
            "3.  6x - 2x = 8 + 4",
            "4.  4x = 12",
            "5.  x = 3",
        ],
        "attempt2_lines": [
            "Second Attempt (Sample 3 - follow-up slip)",
            "1.  3(2x - 4) = 2x + 8",
            "2.  6x - 12 = 2x + 8",
            "3.  6x + 2x = 8 + 12",
            "4.  8x = 20",
            "5.  x = 2.5",
        ],
        "corrected_lines": [
            "Repaired Working (Sample 3)",
            "1.  3(2x - 4) = 2x + 8",
            "2.  6x - 12 = 2x + 8",
            "3.  6x - 2x = 8 + 12",
            "4.  4x = 20",
            "5.  x = 5",
        ],
        "extracted_steps": [
            ExtractedStep(
                step_number=1,
                raw_text="3(2x - 4) = 2x + 8",
                normalized_expression="3*(2*x - 4) = 2*x + 8",
                confidence=0.95,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=2,
                raw_text="6x - 4 = 2x + 8",
                normalized_expression="6*x - 4 = 2*x + 8",
                confidence=0.61,
                needs_confirmation=True,
                ocr_note="Low legibility around '- 4' (faint pencil stroke). Confirm this matches the handwritten photo.",
            ),
            ExtractedStep(
                step_number=3,
                raw_text="6x - 2x = 8 + 4",
                normalized_expression="6*x - 2*x = 8 + 4",
                confidence=0.89,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=4,
                raw_text="4x = 12",
                normalized_expression="4*x = 12",
                confidence=0.93,
                needs_confirmation=False,
            ),
            ExtractedStep(
                step_number=5,
                raw_text="x = 3",
                normalized_expression="x = 3",
                confidence=0.96,
                needs_confirmation=False,
            ),
        ],
        "second_misconception_steps": [
            ConfirmedStepInput(step_number=1, expression="3*(2*x - 4) = 2*x + 8"),
            ConfirmedStepInput(step_number=2, expression="6*x - 12 = 2*x + 8"),
            ConfirmedStepInput(step_number=3, expression="6*x + 2*x = 8 + 12"),
            ConfirmedStepInput(step_number=4, expression="8*x = 20"),
            ConfirmedStepInput(step_number=5, expression="x = 5/2"),
        ],
        "corrected_steps": [
            ConfirmedStepInput(step_number=1, expression="3*(2*x - 4) = 2*x + 8"),
            ConfirmedStepInput(step_number=2, expression="6*x - 12 = 2*x + 8"),
            ConfirmedStepInput(step_number=3, expression="6*x - 2*x = 8 + 12"),
            ConfirmedStepInput(step_number=4, expression="4*x = 20"),
            ConfirmedStepInput(step_number=5, expression="x = 5"),
        ],
    },
}


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_paper_image(
    path: Path,
    lines: list[str],
    style: Literal["question", "notebook", "corrected"],
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    width, height = 840, 460
    bg = (254, 252, 249) if style == "question" else (255, 250, 240)
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    if style in ("notebook", "corrected"):
        for y in range(88, height - 20, 56):
            draw.line([(24, y), (width - 24, y)], fill=(215, 224, 236), width=2)
        draw.line([(92, 20), (92, height - 20)], fill=(232, 160, 152), width=2)
    else:
        draw.rounded_rectangle([(20, 20), (width - 20, height - 20)], radius=18, outline=(212, 201, 187), width=3)

    title_font = _load_font(24)
    body_font = _load_font(30 if style == "question" else 28)
    ink = (45, 48, 71) if style == "question" else ((35, 58, 120) if style == "notebook" else (27, 102, 74))

    y_pos = 44
    for idx, line in enumerate(lines):
        font = title_font if idx == 0 else body_font
        color = (90, 93, 108) if idx == 0 else ink
        x_pos = 46 if style == "question" else 112
        draw.text((x_pos, y_pos), line, fill=color, font=font)
        y_pos += 54 if idx > 0 else 48

    img.save(path, format="PNG")
    return path


def ensure_demo_images(scenario_id: DemoScenarioId, force: bool = False) -> dict[str, Path]:
    cfg = DEMO_SCENARIOS[scenario_id]
    q_path = DEMO_IMAGE_DIR / f"{scenario_id}_question.png"
    s_path = DEMO_IMAGE_DIR / f"{scenario_id}_attempt.png"
    c_path = DEMO_IMAGE_DIR / f"{scenario_id}_corrected.png"

    if force or not q_path.exists():
        _render_paper_image(q_path, cfg["question_lines"], "question")
    if force or not s_path.exists():
        _render_paper_image(s_path, cfg["attempt_lines"], "notebook")
    if force or not c_path.exists():
        _render_paper_image(c_path, cfg["corrected_lines"], "corrected")

    paths: dict[str, Path] = {"question": q_path, "attempt": s_path, "corrected": c_path}
    if "attempt2_lines" in cfg:
        a2_path = DEMO_IMAGE_DIR / f"{scenario_id}_attempt2.png"
        if force or not a2_path.exists():
            _render_paper_image(a2_path, cfg["attempt2_lines"], "notebook")
        paths["attempt2"] = a2_path

    return paths


def list_demo_scenarios() -> list[DemoScenarioInfo]:
    return [
        DemoScenarioInfo(
            id=cfg["id"],
            title=cfg["title"],
            learner_id=cfg["learner_id"],
            learner_name=cfg["learner_name"],
            topic=cfg["topic"],
            description=cfg["description"],
            expected_flow=cfg["expected_flow"],
        )
        for cfg in DEMO_SCENARIOS.values()
    ]


def build_demo_extraction(
    scenario_id: DemoScenarioId,
    use_live_vision: bool = False,
) -> tuple[str, VisionExtractionResult, str, str]:
    cfg = DEMO_SCENARIOS[scenario_id]
    imgs = ensure_demo_images(scenario_id)

    q_url = f"/api/demos/images/{imgs['question'].name}"
    s_url = f"/api/demos/images/{imgs['attempt'].name}"

    if use_live_vision and settings.has_gemini_key:
        extraction = extract_from_photos(
            question_bytes=imgs["question"].read_bytes(),
            question_mime="image/png",
            solution_bytes=imgs["attempt"].read_bytes(),
            solution_mime="image/png",
        )
        extraction.is_demo_worksheet = True
        return cfg["learner_id"], extraction, q_url, s_url

    warnings = []
    if scenario_id == "confused_learner":
        warnings.append(
            "Step 2 has low recognition confidence (61%) — confirm it matches the handwritten photo before verifying."
        )

    extraction = VisionExtractionResult(
        question_text=cfg["question_text"],
        question_expression=cfg["question_expression"],
        topic=cfg["topic"],
        target_variable=cfg["target_variable"],
        question_confidence=0.97,
        steps=cfg["extracted_steps"],
        provider="demo_worksheet",
        model="demo-preextracted-worksheet",
        is_demo_worksheet=True,
        warnings=warnings,
    )
    return cfg["learner_id"], extraction, q_url, s_url


def get_demo_retry_payload(
    scenario_id: DemoScenarioId,
    attempt_stage: Literal["second_misconception", "corrected"] = "corrected",
) -> tuple[str, TopicName, str, str, str, list[ConfirmedStepInput], str]:
    cfg = DEMO_SCENARIOS[scenario_id]
    imgs = ensure_demo_images(scenario_id)
    if attempt_stage == "second_misconception" and "second_misconception_steps" in cfg:
        return (
            cfg["learner_id"],
            cfg["topic"],
            cfg["question_text"],
            cfg["question_expression"],
            cfg["target_variable"],
            cfg["second_misconception_steps"],
            f"/api/demos/images/{imgs['attempt2'].name}",
        )
    return (
        cfg["learner_id"],
        cfg["topic"],
        cfg["question_text"],
        cfg["question_expression"],
        cfg["target_variable"],
        cfg["corrected_steps"],
        f"/api/demos/images/{imgs['corrected'].name}",
    )
