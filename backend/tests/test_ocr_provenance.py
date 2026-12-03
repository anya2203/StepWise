from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.database import init_db
from app.main import app
from app.models import (
    BoundingBox,
    ConfirmedStepInput,
    ExtractedStep,
    VisionExtractionResult,
)
from app.services.image_storage_service import (
    InvalidImageError,
    normalize_and_prepare_image,
)
from app.services.reasoning_pipeline import run_reasoning_verification
from app.services.vision_service import sanitize_step_bboxes, validate_and_sanitize_bbox
from app.verifiers import MathematicalContext


def _setup_isolated_env(tmp_path: Path) -> tuple[Path, Path]:
    db_file = tmp_path / "ocr_prov.db"
    uploads_dir = tmp_path / "uploads"
    settings.stepwise_db_path = str(db_file)
    settings.stepwise_uploads_dir = str(uploads_dir)
    init_db(db_file)
    return db_file, uploads_dir


def _make_png_bytes(width: int = 160, height: int = 100, color=(255, 250, 240)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _make_exif_rotated_jpeg(width: int = 120, height: int = 60, orientation: int = 6) -> bytes:
    """Create a JPEG with EXIF Orientation tag (6 = 90 deg CW -> 60x120 portrait after transpose)."""
    img = Image.new("RGB", (width, height), (240, 245, 255))
    exif = img.getexif()
    exif[274] = orientation  # 274 = EXIF Orientation tag
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_exif_orientation_normalization():
    raw_jpg = _make_exif_rotated_jpeg(width=120, height=60, orientation=6)
    norm_bytes, mime, w, h, ext = normalize_and_prepare_image(raw_jpg, content_type="image/jpeg")
    assert mime == "image/jpeg"
    assert ext == "jpg"
    assert (w, h) == (60, 120)

    with Image.open(io.BytesIO(norm_bytes)) as reloaded:
        assert reloaded.size == (60, 120)
        # Orientation tag should be stripped or 1 after exif_transpose
        assert reloaded.getexif().get(274) in (None, 1)


def test_invalid_image_rejected_cleanly():
    try:
        normalize_and_prepare_image(b"not-an-image-at-all", content_type="image/png")
        assert False, "Expected InvalidImageError"
    except InvalidImageError:
        pass


def test_bounding_box_validation_and_sanitization():
    # Valid box
    ok = validate_and_sanitize_bbox([100, 50, 220, 800], confidence=0.91)
    assert ok is not None
    assert (ok.ymin, ok.xmin, ok.ymax, ok.xmax, ok.confidence) == (100, 50, 220, 800, 0.91)

    # Inverted boxes rejected
    assert validate_and_sanitize_bbox([300, 50, 200, 800]) is None
    assert validate_and_sanitize_bbox([100, 600, 200, 400]) is None

    # Collapsed boxes (< 5 span) rejected
    assert validate_and_sanitize_bbox([100, 50, 102, 800]) is None
    assert validate_and_sanitize_bbox([100, 50, 200, 53]) is None

    # Out-of-range boxes rejected
    assert validate_and_sanitize_bbox([-10, 50, 200, 800]) is None
    assert validate_and_sanitize_bbox([100, 50, 1050, 800]) is None

    # Malformed / wrong length / non-numeric / bool / NaN rejected
    assert validate_and_sanitize_bbox([100, 50, 200]) is None
    assert validate_and_sanitize_bbox(["100", 50, 200, 800]) is None
    assert validate_and_sanitize_bbox([True, 50, 200, 800]) is None
    assert validate_and_sanitize_bbox([float("nan"), 50, 200, 800]) is None

    # Missing boxes return []
    assert sanitize_step_bboxes(raw_bbox=None, raw_bboxes=None) == []

    # Mixed valid + invalid + duplicate list keeps only unique valid boxes
    cleaned = sanitize_step_bboxes(
        raw_bboxes=[
            [100, 50, 200, 600],
            [100, 50, 200, 600],  # duplicate
            [400, 50, 300, 600],  # inverted
            [220, 60, 310, 700],  # valid second line
        ],
        bbox_confidence=0.88,
    )
    assert len(cleaned) == 2
    assert cleaned[0].ymin == 100 and cleaned[1].ymin == 220


def test_image_persistence_retrieval_and_refresh_hydration(tmp_path: Path, monkeypatch):
    _db_file, uploads_dir = _setup_isolated_env(tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key-for-mocked-vision")

    def fake_extract_from_photos(
        question_bytes: bytes,
        question_mime: str,
        solution_bytes: bytes,
        solution_mime: str,
        solution_image_id: str | None = None,
    ) -> VisionExtractionResult:
        # Confirm EXIF-normalized solution dimensions reached OCR
        with Image.open(io.BytesIO(solution_bytes)) as img:
            assert img.size == (60, 120)
        return VisionExtractionResult(
            question_text="Solve (x - 2)(x + 3) = 6",
            question_expression="(x - 2)*(x + 3) = 6",
            topic="Factored quadratic equations",
            target_variable="x",
            question_confidence=0.97,
            steps=[
                ExtractedStep(
                    step_number=1,
                    raw_text="(x - 2)(x + 3) = 6",
                    normalized_expression="(x - 2)*(x + 3) = 6",
                    confidence=0.98,
                    line_id=f"{solution_image_id}-L1",
                    image_id=solution_image_id,
                    bboxes=[BoundingBox(ymin=120, xmin=80, ymax=210, xmax=760, confidence=0.93)],
                ),
                ExtractedStep(
                    step_number=2,
                    raw_text="x - 2 = 6 OR x + 3 = 6",
                    normalized_expression="x - 2 = 6 OR x + 3 = 6",
                    confidence=0.95,
                    line_id=f"{solution_image_id}-L2",
                    image_id=solution_image_id,
                    bboxes=[BoundingBox(ymin=240, xmin=80, ymax=330, xmax=820, confidence=0.90)],
                ),
                ExtractedStep(
                    step_number=3,
                    raw_text="x = 8 OR x = 3",
                    normalized_expression="x = 8 OR x = 3",
                    confidence=0.96,
                    line_id=f"{solution_image_id}-L3",
                    image_id=solution_image_id,
                    bboxes=[],  # Missing bbox must not fail OCR or verification
                ),
            ],
        )

    monkeypatch.setattr("app.main.extract_from_photos", fake_extract_from_photos)

    q_png = _make_png_bytes(200, 100)
    s_jpg = _make_exif_rotated_jpeg(width=120, height=60, orientation=6)

    with TestClient(app) as client:
        up = client.post(
            "/api/sessions/upload",
            data={"learner_id": "student-default"},
            files={
                "question_image": ("q.png", q_png, "image/png"),
                "solution_image": ("s.jpg", s_jpg, "image/jpeg"),
            },
        )
        assert up.status_code == 200, up.text
        body = up.json()
        sid = body["session_id"]
        assert body["question_image_url"].startswith(f"/api/sessions/{sid}/images/")
        assert body["solution_image_url"].startswith(f"/api/sessions/{sid}/images/")
        assert len(body["images"]) == 2
        # Never expose local filesystem paths in API payload
        assert str(uploads_dir) not in up.text

        sol_img_meta = next(i for i in body["images"] if i["role"] == "solution")
        assert (sol_img_meta["width"], sol_img_meta["height"]) == (60, 120)

        # Retrieve served image bytes
        img_res = client.get(sol_img_meta["url"])
        assert img_res.status_code == 200
        assert img_res.headers["content-type"].startswith("image/jpeg")
        with Image.open(io.BytesIO(img_res.content)) as served_img:
            assert served_img.size == (60, 120)

        # Path traversal / unknown image rejected safely
        assert client.get(f"/api/sessions/{sid}/images/..%2Fsecret").status_code == 404
        assert client.get(f"/api/sessions/{sid}/images/nonexistent").status_code == 404

        # Simulate page refresh via GET /api/sessions/{session_id}
        detail = client.get(f"/api/sessions/{sid}")
        assert detail.status_code == 200
        dbody = detail.json()
        assert dbody["question_image_url"] == body["question_image_url"]
        assert dbody["solution_image_url"] == body["solution_image_url"]
        assert len(dbody["images"]) == 2
        assert dbody["extraction"]["steps"][1]["line_id"] == f"{sol_img_meta['image_id']}-L2"
        assert len(dbody["extraction"]["steps"][1]["bboxes"]) == 1
        assert dbody["extraction"]["steps"][2]["bboxes"] == []


def test_upload_rejects_corrupted_image_when_gemini_configured(tmp_path: Path, monkeypatch):
    _setup_isolated_env(tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    with TestClient(app) as client:
        res = client.post(
            "/api/sessions/upload",
            data={"learner_id": "student-default"},
            files={
                "question_image": ("q.png", b"corrupt-bytes", "image/png"),
                "solution_image": ("s.png", _make_png_bytes(), "image/png"),
            },
        )
        assert res.status_code == 400


def test_stable_line_provenance_through_edits_manual_insert_and_wrapped_step(tmp_path: Path, monkeypatch):
    _setup_isolated_env(tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")

    box_l1 = BoundingBox(ymin=100, xmin=60, ymax=180, xmax=700, confidence=0.95)
    box_l2a = BoundingBox(ymin=200, xmin=60, ymax=270, xmax=800, confidence=0.91)
    box_l2b = BoundingBox(ymin=280, xmin=90, ymax=350, xmax=760, confidence=0.89)
    box_l3 = BoundingBox(ymin=380, xmin=60, ymax=460, xmax=650, confidence=0.94)

    def fake_extract(question_bytes, question_mime, solution_bytes, solution_mime, solution_image_id=None):
        return VisionExtractionResult(
            question_text="Solve (x - 2)(x + 3) = 6",
            question_expression="(x - 2)*(x + 3) = 6",
            topic="Factored quadratic equations",
            target_variable="x",
            question_confidence=0.98,
            steps=[
                ExtractedStep(
                    step_number=1,
                    raw_text="(x - 2)(x + 3) = 6",
                    normalized_expression="(x - 2)*(x + 3) = 6",
                    confidence=0.98,
                    line_id=f"{solution_image_id}-L1",
                    image_id=solution_image_id,
                    bboxes=[box_l1],
                ),
                ExtractedStep(
                    step_number=2,
                    raw_text="x - 2 = 6 OR x + 3 = 6",
                    normalized_expression="x - 2 = 6 OR x + 3 = 6",
                    confidence=0.92,
                    line_id=f"{solution_image_id}-L2",
                    image_id=solution_image_id,
                    bboxes=[box_l2a, box_l2b],  # Wrapped step with 2 boxes
                ),
                ExtractedStep(
                    step_number=3,
                    raw_text="x = 8 OR x = 3",
                    normalized_expression="x = 8 OR x = 3",
                    confidence=0.96,
                    line_id=f"{solution_image_id}-L3",
                    image_id=solution_image_id,
                    bboxes=[box_l3],
                ),
            ],
        )

    monkeypatch.setattr("app.main.extract_from_photos", fake_extract)

    with TestClient(app) as client:
        up = client.post(
            "/api/sessions/upload",
            data={"learner_id": "student-default"},
            files={
                "question_image": ("q.png", _make_png_bytes(), "image/png"),
                "solution_image": ("s.png", _make_png_bytes(), "image/png"),
            },
        ).json()
        sid = up["session_id"]
        s_img_id = next(i["image_id"] for i in up["images"] if i["role"] == "solution")
        l1_id = up["extraction"]["steps"][0]["line_id"]
        l2_id = up["extraction"]["steps"][1]["line_id"]
        l3_id = up["extraction"]["steps"][2]["line_id"]

        # Student inserts a new manual step at step_number=2 (no source_line_ids),
        # and edits original L2 (now at step_number=3) while preserving source_line_ids=[l2_id].
        ver = client.post(
            f"/api/sessions/{sid}/verify",
            json={
                "learner_id": "student-default",
                "question_text": "Solve (x - 2)(x + 3) = 6",
                "question_expression": "(x - 2)*(x + 3) = 6",
                "topic": "Factored quadratic equations",
                "target_variable": "x",
                "steps": [
                    {
                        "step_number": 1,
                        "expression": "(x - 2)*(x + 3) = 6",
                        "confirmed": True,
                        "source_line_ids": [l1_id],
                    },
                    {
                        "step_number": 2,
                        "expression": "(x - 2)*(x + 3) = 6",
                        "confirmed": True,
                        "source_line_ids": [],  # Manually inserted step -> must have NO bbox
                    },
                    {
                        "step_number": 3,
                        "expression": "x - 2 = 6 OR x + 3 = 6",
                        "confirmed": True,
                        "source_line_ids": [l2_id],
                    },
                    {
                        "step_number": 4,
                        "expression": "x = 8 OR x = 3",
                        "confirmed": True,
                        "source_line_ids": [l3_id],
                    },
                ],
            },
        )
        assert ver.status_code == 200, ver.text
        vbody = ver.json()

        assert vbody["first_incorrect_step"] == 3
        assert vbody["first_error_category"] == "zero_product_misconception"

        s1, s2_manual, s3_break, s4 = vbody["step_results"]
        # Step 1 keeps L1 box
        assert s1["source_line_ids"] == [l1_id]
        assert s1["image_id"] == s_img_id
        assert len(s1["bboxes"]) == 1 and s1["bboxes"][0]["ymin"] == 100

        # Manually inserted Step 2 MUST have empty bboxes and no inherited image_id
        assert s2_manual["source_line_ids"] == []
        assert s2_manual["bboxes"] == []
        assert s2_manual["image_id"] is None

        # Shifted first-break Step 3 keeps BOTH wrapped boxes from L2
        assert s3_break["is_first_error"] is True
        assert s3_break["source_line_ids"] == [l2_id]
        assert s3_break["image_id"] == s_img_id
        assert len(s3_break["bboxes"]) == 2
        assert [b["ymin"] for b in s3_break["bboxes"]] == [200, 280]

        # Persisted verification in session detail retains provenance after refresh
        detail = client.get(f"/api/sessions/{sid}").json()
        assert detail["verification"]["step_results"][2]["source_line_ids"] == [l2_id]
        assert len(detail["verification"]["step_results"][2]["bboxes"]) == 2


def test_sympy_verdicts_unchanged_with_and_without_visual_metadata():
    ctx = MathematicalContext(
        topic="Factored quadratic equations",
        question_expression="(x - 2)*(x + 3) = 6",
        target_variable="x",
    )
    plain_steps = [
        ConfirmedStepInput(step_number=1, expression="(x - 2)*(x + 3) = 6"),
        ConfirmedStepInput(step_number=2, expression="x - 2 = 6 OR x + 3 = 6"),
        ConfirmedStepInput(step_number=3, expression="x = 8 OR x = 3"),
    ]
    annotated_steps = [
        ConfirmedStepInput(
            step_number=1,
            expression="(x - 2)*(x + 3) = 6",
            source_line_ids=["s1-L1"],
            image_id="s1",
            bboxes=[BoundingBox(ymin=100, xmin=50, ymax=180, xmax=700)],
        ),
        ConfirmedStepInput(
            step_number=2,
            expression="x - 2 = 6 OR x + 3 = 6",
            source_line_ids=["s1-L2"],
            image_id="s1",
            bboxes=[BoundingBox(ymin=200, xmin=50, ymax=280, xmax=800)],
        ),
        ConfirmedStepInput(
            step_number=3,
            expression="x = 8 OR x = 3",
            source_line_ids=["s1-L3"],
            image_id="s1",
            bboxes=[BoundingBox(ymin=300, xmin=50, ymax=380, xmax=650)],
        ),
    ]

    rep_plain, _ = run_reasoning_verification("s-plain", "student-default", ctx, plain_steps)
    rep_ann, _ = run_reasoning_verification("s-ann", "student-default", ctx, annotated_steps)

    assert rep_plain.all_steps_valid == rep_ann.all_steps_valid is False
    assert rep_plain.first_incorrect_step == rep_ann.first_incorrect_step == 2
    assert rep_plain.first_error_category == rep_ann.first_error_category == "zero_product_misconception"
    assert rep_plain.coincidental_correctness == rep_ann.coincidental_correctness
    assert [s.status for s in rep_plain.step_results] == [s.status for s in rep_ann.step_results]
    assert [s.error_category for s in rep_plain.step_results] == [s.error_category for s in rep_ann.step_results]

