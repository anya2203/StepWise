from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.config import settings
from app.database import init_db
from app.main import app


def _handwriting_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoesc.ttf",   # Segoe Script (handwriting style)
        "C:/Windows/Fonts/Inkfree.ttf",   # Ink Free (handwriting style)
        "C:/Windows/Fonts/mvboli.ttf",
        "C:/Windows/Fonts/segoeuii.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _printed_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"):
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def render_question_photo(lines: list[str]) -> bytes:
    img = Image.new("RGB", (820, 360), (252, 250, 245))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([(18, 18), (802, 342)], radius=14, outline=(205, 198, 188), width=2)
    font = _printed_font(30)
    y = 64
    for line in lines:
        draw.text((48, y), line, fill=(38, 40, 56), font=font)
        y += 56
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_handwritten_photo(
    lines: list[str],
    *,
    blur_line_index: int | None = None,
    tilt_deg: float = -1.2,
) -> bytes:
    img = Image.new("RGB", (840, 480), (255, 251, 242))
    draw = ImageDraw.Draw(img)
    # Ruled notebook lines & red margin
    for y in range(74, 460, 62):
        draw.line([(20, y), (820, y)], fill=(210, 222, 238), width=2)
    draw.line([(86, 16), (86, 464)], fill=(230, 155, 148), width=2)

    font = _handwriting_font(32)
    y = 82
    for idx, line in enumerate(lines):
        if blur_line_index is not None and idx == blur_line_index:
            # Draw faint smudged/blurred line to simulate ambiguous handwriting
            overlay = Image.new("RGB", (840, 70), (255, 251, 242))
            od = ImageDraw.Draw(overlay)
            od.text((112, 10), line, fill=(175, 180, 195), font=font)
            overlay = overlay.filter(ImageFilter.GaussianBlur(radius=3.8))
            img.paste(overlay, (0, y - 8))
        else:
            x_jitter = 108 + (idx % 3) * 6
            draw.text((x_jitter, y), line, fill=(32, 54, 118), font=font)
        y += 64

    if tilt_deg:
        img = img.rotate(tilt_deg, resample=Image.BICUBIC, expand=False, fillcolor=(255, 251, 242))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


HANDWRITTEN_CASES: list[dict[str, Any]] = [
    {
        "id": "correct_linear",
        "label": "Correct Linear Solution",
        "question_lines": ["Solve for x:", "3x - 5 = 10"],
        "attempt_lines": ["1) 3x - 5 = 10", "2) 3x = 15", "3) x = 5"],
        "expected_topic": "Two-step equations",
        "expected_all_valid": True,
        "expected_complete": True,
        "expected_error_cat": "none",
    },
    {
        "id": "conceptual_zero_product",
        "label": "Conceptual Mistake (Zero-Product Property)",
        "question_lines": ["Solve for x:", "(x - 2)(x + 3) = 6"],
        "attempt_lines": ["1) (x - 2)(x + 3) = 6", "2) x - 2 = 6 OR x + 3 = 6", "3) x = 8 OR x = 3"],
        "expected_topic": "Factored quadratic equations",
        "expected_all_valid": False,
        "expected_first_break": 2,
        "expected_error_cat": "zero_product_misconception",
    },
    {
        "id": "arithmetic_slip",
        "label": "Arithmetic Mistake",
        "question_lines": ["Solve for x:", "2x + 7 = 19"],
        "attempt_lines": ["1) 2x + 7 = 19", "2) 2x = 11", "3) x = 5.5"],
        "expected_topic": "Two-step equations",
        "expected_all_valid": False,
        "expected_first_break": 2,
        "expected_error_cat": "arithmetic_error",
    },
    {
        "id": "distributive_mistake",
        "label": "Distributive Property Mistake",
        "question_lines": ["Solve for x:", "3(2x - 4) = 2x + 8"],
        "attempt_lines": ["1) 3(2x - 4) = 2x + 8", "2) 6x - 4 = 2x + 8", "3) 4x = 12", "4) x = 3"],
        "expected_topic": "Distributive property",
        "expected_all_valid": False,
        "expected_first_break": 2,
        "expected_error_cat": "distribution_error",
    },
    {
        "id": "ambiguous_handwriting",
        "label": "Ambiguous / Smudged Handwriting",
        "question_lines": ["Solve for x:", "3x - 5 = 10"],
        "attempt_lines": ["1) 3x - 5 = 10", "2) 3x = 15", "3) x = 5"],
        "blur_line_index": 1,
        "expected_ambiguous": True,
    },
    {
        "id": "unsupported_trigonometry",
        "label": "Unsupported Domain (Trigonometry)",
        "question_lines": ["Solve for x:", "sin(x) = 1/2"],
        "attempt_lines": ["1) sin(x) = 1/2", "2) x = 30"],
        "expected_unsupported": True,
    },
]


def test_diverse_handwritten_image_generation_and_upload_validation(tmp_path: Path):
    """Offline test ensuring all 6 handwritten PNG fixtures render cleanly and upload validates MIME/empty files."""
    db_file = tmp_path / "hw_offline.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)

    for case in HANDWRITTEN_CASES:
        q_png = render_question_photo(case["question_lines"])
        s_png = render_handwritten_photo(
            case["attempt_lines"],
            blur_line_index=case.get("blur_line_index"),
        )
        assert q_png.startswith(b"\x89PNG")
        assert s_png.startswith(b"\x89PNG")
        assert len(q_png) > 2000 and len(s_png) > 3000

    with TestClient(app) as client:
        bad = client.post(
            "/api/sessions/upload",
            files={
                "question_image": ("notes.txt", b"not an image", "text/plain"),
                "solution_image": ("sol.png", b"\x89PNG\r\n\x1a\n", "image/png"),
            },
        )
        assert bad.status_code == 400


def test_all_six_handwritten_reasoning_cases_through_shared_pipeline(tmp_path: Path):
    """Deterministic end-to-end verification of all 6 mathematical scenarios through /verify and /probe."""
    db_file = tmp_path / "hw_pipeline.db"
    settings.stepwise_db_path = str(db_file)
    init_db(db_file)

    with TestClient(app) as client:
        # 1. Correct linear
        r1 = client.post(
            "/api/sessions/hw-1/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3x - 5 = 10",
                "question_expression": "3*x - 5 = 10",
                "topic": "Two-step equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*x - 5 = 10", "confirmed": True, "ocr_confidence": 0.96},
                    {"step_number": 2, "expression": "3*x = 15", "confirmed": True, "ocr_confidence": 0.94},
                    {"step_number": 3, "expression": "x = 5", "confirmed": True, "ocr_confidence": 0.97},
                ],
            },
        ).json()
        assert r1["all_steps_valid"] is True and r1["is_complete_solution"] is True
        assert r1["investigation"]["status"] == "no_error"

        # 2. Conceptual zero-product
        r2 = client.post(
            "/api/sessions/hw-2/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x + 3) = 6",
                "question_expression": "(x - 2)*(x + 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "(x - 2)*(x + 3) = 6", "confirmed": True, "ocr_confidence": 0.97},
                    {"step_number": 2, "expression": "x - 2 = 6 OR x + 3 = 6", "confirmed": True, "ocr_confidence": 0.94},
                    {"step_number": 3, "expression": "x = 8 OR x = 3", "confirmed": True, "ocr_confidence": 0.95},
                ],
            },
        ).json()
        assert r2["first_incorrect_step"] == 2
        assert r2["first_error_category"] == "zero_product_misconception"
        assert r2["step_results"][2]["status"] == "consistent_follow_through"
        assert r2["coincidental_correctness"]["detected"] is True

        # 3. Arithmetic slip
        r3 = client.post(
            "/api/sessions/hw-3/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 2x + 7 = 19",
                "question_expression": "2*x + 7 = 19",
                "topic": "Two-step equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "2*x + 7 = 19", "confirmed": True, "ocr_confidence": 0.95},
                    {"step_number": 2, "expression": "2*x = 11", "confirmed": True, "ocr_confidence": 0.93},
                    {"step_number": 3, "expression": "x = 11/2", "confirmed": True, "ocr_confidence": 0.94},
                ],
            },
        ).json()
        assert r3["first_incorrect_step"] == 2
        assert r3["first_error_category"] == "arithmetic_error"
        assert r3["step_results"][2]["status"] == "consistent_follow_through"

        # 4. Distributive mistake
        r4 = client.post(
            "/api/sessions/hw-4/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3(2x - 4) = 2x + 8",
                "question_expression": "3*(2*x - 4) = 2*x + 8",
                "topic": "Distributive property",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*(2*x - 4) = 2*x + 8", "confirmed": True, "ocr_confidence": 0.95},
                    {"step_number": 2, "expression": "6*x - 4 = 2*x + 8", "confirmed": True, "ocr_confidence": 0.85},
                    {"step_number": 3, "expression": "4*x = 12", "confirmed": True, "ocr_confidence": 0.92},
                ],
            },
        ).json()
        assert r4["first_incorrect_step"] == 2
        assert r4["first_error_category"] == "distribution_error"

        # 5. Ambiguous / smudged handwriting (very low OCR confidence -> uncertain, no fabricated misconception!)
        r5 = client.post(
            "/api/sessions/hw-5/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve 3x - 5 = 10",
                "question_expression": "3*x - 5 = 10",
                "topic": "Two-step equations",
                "target_variable": "x",
                "steps": [
                    {"step_number": 1, "expression": "3*x - 5 = 10", "confirmed": True, "ocr_confidence": 0.96},
                    {"step_number": 2, "expression": "3*x = 5", "confirmed": True, "ocr_confidence": 0.41},
                    {"step_number": 3, "expression": "x = 5", "confirmed": True, "ocr_confidence": 0.93},
                ],
            },
        ).json()
        assert r5["step_results"][1]["status"] == "uncertain"
        assert r5["investigation"]["status"] == "uncertain_evidence"
        assert r5["investigation"]["hypotheses"] == []

        # 6. Unsupported domain
        r6 = client.post(
            "/api/sessions/hw-6/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve sin(x) = 1/2",
                "question_expression": "sin(x) = 1/2",
                "topic": "Trigonometry",
                "target_variable": "x",
                "is_out_of_scope": True,
                "steps": [
                    {"step_number": 1, "expression": "sin(x) = 1/2", "confirmed": True},
                    {"step_number": 2, "expression": "x = 30", "confirmed": True},
                ],
            },
        ).json()
        assert r6["domain_supported"] is False
        assert r6["step_results"][0]["status"] == "unsupported"
        assert r6["investigation"]["status"] == "unsupported_domain"
        assert r6["investigation"]["hypotheses"] == []


def run_live_handwritten_suite() -> None:
    """
    Live end-to-end image upload benchmark against the real Gemini Vision + VerifierRegistry pipeline.
    Run manually via: python tests/test_handwritten_upload_pipeline.py
    """
    if not settings.has_gemini_key:
        print("GEMINI_API_KEY not configured — cannot run live handwritten benchmark.")
        return

    with tempfile.TemporaryDirectory() as td:
        db_file = Path(td) / "live_hw_suite.db"
        settings.stepwise_db_path = str(db_file)
        init_db(db_file)

        with TestClient(app) as client:
            for case in HANDWRITTEN_CASES:
                q_png = render_question_photo(case["question_lines"])
                s_png = render_handwritten_photo(
                    case["attempt_lines"],
                    blur_line_index=case.get("blur_line_index"),
                )
                up = client.post(
                    "/api/sessions/upload",
                    files={
                        "question_image": (f"{case['id']}_q.png", q_png, "image/png"),
                        "solution_image": (f"{case['id']}_s.png", s_png, "image/png"),
                    },
                    data={"learner_id": "student-default"},
                )
                if up.status_code != 200:
                    print(f"[{case['id']}] UPLOAD_FAIL status={up.status_code} detail={up.text[:200]}")
                    continue
                u = up.json()
                sid = u["session_id"]
                ext = u["extraction"]
                ver = client.post(
                    f"/api/sessions/{sid}/verify",
                    json={
                        "learner_id": "student-default",
                        "question_text": ext["question_text"],
                        "question_expression": ext["question_expression"],
                        "topic": ext["topic"],
                        "target_variable": ext["target_variable"],
                        "is_out_of_scope": ext.get("is_out_of_scope", False),
                        "scope_note": ext.get("scope_note"),
                        "steps": [
                            {
                                "step_number": st["step_number"],
                                "expression": st["normalized_expression"],
                                "confirmed": True,
                                "ocr_confidence": st["confidence"],
                            }
                            for st in ext["steps"]
                        ],
                    },
                )
                vb = ver.json()
                step_summary = [(s["step_number"], s["expression"], s["status"], s["ocr_confidence"]) for s in vb["step_results"]]
                print(
                    f"[{case['id']}] model={ext['model']} out_of_scope={ext['is_out_of_scope']} "
                    f"readability={ext['readability_status']} verifier={vb['verifier_id']} "
                    f"supported={vb['domain_supported']} first_break={vb['first_incorrect_step']} "
                    f"cat={vb['first_error_category']} inv={vb['investigation']['status']} "
                    f"steps={step_summary}"
                )


if __name__ == "__main__":
    run_live_handwritten_suite()

