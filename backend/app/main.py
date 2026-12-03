from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import sympy as sp
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import settings
from .database import (
    get_investigation_state,
    get_session,
    init_db,
    mark_session_repaired_in_history,
    record_bridge_completion,
    record_hint_usage,
    save_investigation_state,
    save_session_extraction,
    update_session_verification,
)
from .models import (
    BridgeCheckRequest,
    BridgeCheckResponse,
    DemoRetryRequest,
    DemoScenarioInfo,
    DemoStartRequest,
    ExtractedStep,
    HintRequest,
    HintResponse,
    InvestigationState,
    LearnerProgressResponse,
    ProbeEvaluationResponse,
    ProbeSubmissionRequest,
    RemediationResponse,
    RepairStepRequest,
    RepairStepResponse,
    SessionDetailResponse,
    SessionImageAsset,
    SessionUploadResponse,
    SystemStatusResponse,
    TwinCheckRequest,
    TwinCheckResponse,
    VerificationReport,
    VerifySessionRequest,
    VisionExtractionResult,
)
from .services.demo_service import (
    DEMO_IMAGE_DIR,
    build_demo_extraction,
    ensure_demo_images,
    get_demo_retry_payload,
    list_demo_scenarios,
)
from .services.hint_engine import generate_progressive_hint
from .services.image_storage_service import (
    ImageStorageError,
    InvalidImageError,
    generate_image_id,
    normalize_and_prepare_image,
    resolve_session_image_path,
    save_session_image,
)
from .services.investigation_service import (
    evaluate_probe_response,
    verify_repaired_steps,
    verify_twin_transfer,
)
from .services.mastery_service import (
    ALL_TOPICS,
    award_bridge_mastery_bonus,
    award_transfer_mastery_bonus_once,
    get_learner_progress,
    update_mastery_after_verification,
)
from .services.reasoning_pipeline import run_reasoning_verification
from .services.remediation_service import build_remediation_pack, verify_bridge_answer
from .services.vision_service import VisionServiceUnavailableError, extract_from_photos
from .verifiers import MathematicalContext, default_verifier_registry


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_demo_images("signature_zero_product")
    ensure_demo_images("quick_learner")
    ensure_demo_images("confused_learner")
    yield


app = FastAPI(
    title="StepWise — Mathematical Reasoning Intelligence API",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=SystemStatusResponse)
def get_health() -> SystemStatusResponse:
    return SystemStatusResponse(
        status="ok",
        gemini_configured=settings.has_gemini_key,
        vision_model=settings.gemini_vision_model,
        hint_model=settings.gemini_hint_model,
        sympy_version=sp.__version__,
        low_confidence_threshold=settings.low_confidence_threshold,
        timestamp=datetime.now(timezone.utc),
    )


@app.get("/api/verifiers")
def list_registered_verifiers() -> list[dict[str, object]]:
    """Lists all registered domain-specific mathematical verifiers."""
    return default_verifier_registry.list_verifiers()


@app.get("/api/sessions/{session_id}", response_model=SessionDetailResponse)
def fetch_session_detail(session_id: str) -> SessionDetailResponse:
    """Hydrate persisted extraction, images, verification, and investigation state for a session."""
    session = get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    inv_raw = get_investigation_state(session_id)
    images = [SessionImageAsset.model_validate(item) for item in (session.get("images") or [])]
    q_url = next((img.url for img in images if img.role == "question"), None)
    s_url = next((img.url for img in images if img.role == "solution"), None)
    return SessionDetailResponse(
        session_id=session_id,
        learner_id=session["learner_id"],
        extraction=VisionExtractionResult.model_validate(session["extraction"]) if session.get("extraction") else None,
        verification=VerificationReport.model_validate(session["verification"]) if session.get("verification") else None,
        investigation=InvestigationState.model_validate(inv_raw) if inv_raw else None,
        question_image_url=q_url,
        solution_image_url=s_url,
        images=images,
    )


@app.get("/api/sessions/{session_id}/images/{image_id}")
def serve_session_image(session_id: str, image_id: str):
    """Serve a persisted uploaded image scoped strictly to its session."""
    resolved = resolve_session_image_path(session_id=session_id, image_id=image_id)
    if resolved is None:
        raise HTTPException(status_code=404, detail="Session image not found.")
    file_path, media_type = resolved
    return FileResponse(str(file_path), media_type=media_type)


@app.post("/api/sessions/upload", response_model=SessionUploadResponse)
async def upload_math_photos(
    question_image: UploadFile = File(...),
    solution_image: UploadFile = File(...),
    learner_id: str = Form("student-default"),
) -> SessionUploadResponse:
    q_bytes = await question_image.read()
    s_bytes = await solution_image.read()

    if not q_bytes or not s_bytes:
        raise HTTPException(
            status_code=400,
            detail="Both a question photograph and a handwritten solution photograph are required.",
        )

    for label, file_obj in [("Question photo", question_image), ("Solution photo", solution_image)]:
        ctype = (file_obj.content_type or "").lower()
        if ctype and not ctype.startswith("image/"):
            raise HTTPException(
                status_code=400,
                detail=f"{label} must be an image file (PNG, JPEG, or WebP).",
            )

    if not settings.has_gemini_key:
        raise HTTPException(
            status_code=503,
            detail=(
                "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY=<your-key> in backend/.env to run live photo recognition, "
                "or try the guided demonstrations below."
            ),
        )

    try:
        q_norm, q_mime, q_w, q_h, q_ext = normalize_and_prepare_image(
            q_bytes, content_type=question_image.content_type
        )
        s_norm, s_mime, s_w, s_h, s_ext = normalize_and_prepare_image(
            s_bytes, content_type=solution_image.content_type
        )
    except InvalidImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    session_id = f"sess-{uuid.uuid4().hex[:10]}"
    q_image_id = generate_image_id("question", page_index=0)
    s_image_id = generate_image_id("solution", page_index=0)

    try:
        extraction = extract_from_photos(
            question_bytes=q_norm,
            question_mime=q_mime,
            solution_bytes=s_norm,
            solution_mime=s_mime,
            solution_image_id=s_image_id,
        )
    except VisionServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    try:
        q_asset = save_session_image(
            session_id=session_id,
            role="question",
            normalized_bytes=q_norm,
            mime_type=q_mime,
            width=q_w,
            height=q_h,
            ext=q_ext,
            page_index=0,
            image_id=q_image_id,
        )
        s_asset = save_session_image(
            session_id=session_id,
            role="solution",
            normalized_bytes=s_norm,
            mime_type=s_mime,
            width=s_w,
            height=s_h,
            ext=s_ext,
            page_index=0,
            image_id=s_image_id,
        )
    except ImageStorageError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    image_assets = [q_asset, s_asset]
    save_session_extraction(
        session_id=session_id,
        learner_id=learner_id,
        extraction=extraction.model_dump(),
        is_demo=False,
        images=[img.model_dump() for img in image_assets],
    )

    return SessionUploadResponse(
        session_id=session_id,
        learner_id=learner_id,
        extraction=extraction,
        question_image_url=q_asset.url,
        solution_image_url=s_asset.url,
        images=image_assets,
    )


@app.post("/api/sessions/{session_id}/verify", response_model=VerificationReport)
def verify_confirmed_steps(
    session_id: str,
    payload: VerifySessionRequest,
) -> VerificationReport:
    # Preserve the session's original learner identity (especially demo learners) so demo runs
    # can never silently overwrite or pollute student-default mastery records.
    existing_session = get_session(session_id)
    effective_learner_id = (
        str(existing_session["learner_id"])
        if existing_session and existing_session.get("learner_id")
        else payload.learner_id
    )

    context = MathematicalContext(
        topic=payload.topic,
        question_expression=payload.question_expression,
        target_variable=payload.target_variable,
        question_text=payload.question_text,
        is_out_of_scope=payload.is_out_of_scope,
        scope_note=payload.scope_note,
    )

    extracted_steps: list[ExtractedStep] = []
    if existing_session and existing_session.get("extraction"):
        raw_steps = existing_session["extraction"].get("steps") or []
        extracted_steps = [ExtractedStep.model_validate(s) for s in raw_steps]

    report, _domain_result = run_reasoning_verification(
        session_id=session_id,
        learner_id=effective_learner_id,
        context=context,
        steps=payload.steps,
        extracted_steps=extracted_steps,
    )

    # Never fabricate mastery changes or misconception logs for unsupported, uncertain, or clarification-blocked runs
    non_gradable = (
        not report.domain_supported
        or any(sr.status in ("unsupported", "uncertain") for sr in report.step_results)
        or (
            not report.all_steps_valid
            and report.first_incorrect_step is None
            and any(sr.status == "needs_clarification" for sr in report.step_results)
        )
    )

    if non_gradable:
        progress = get_learner_progress(effective_learner_id)
        report.learner_persona = progress.persona
        report.mastery_delta = 0
        report.updated_topic_mastery = None
        total_misconceptions = sum(m.count for m in progress.misconceptions)
    else:
        valid_count = sum(1 for sr in report.step_results if sr.status == "verified")
        valid_ratio = valid_count / max(1, len(report.step_results))

        if payload.topic in ALL_TOPICS:
            delta, updated_mastery, persona, total_misconceptions = update_mastery_after_verification(
                learner_id=effective_learner_id,
                topic=payload.topic,  # type: ignore[arg-type]
                all_steps_valid=report.all_steps_valid,
                is_complete_solution=report.is_complete_solution,
                first_error_category=report.first_error_category,
                hints_used=payload.hints_used_so_far,
                is_retry=payload.is_retry,
                valid_step_ratio=valid_ratio,
                session_id=session_id,
            )
            report.mastery_delta = delta
            report.updated_topic_mastery = updated_mastery
            report.learner_persona = persona
        else:
            progress = get_learner_progress(effective_learner_id)
            report.learner_persona = progress.persona
            total_misconceptions = sum(m.count for m in progress.misconceptions)

    report.remediation_recommended = (
        report.domain_supported
        and not non_gradable
        and not report.all_steps_valid
        and report.first_incorrect_step is not None
        and (total_misconceptions >= 2 or payload.hints_used_so_far >= 3 or payload.is_retry)
    )

    if report.investigation is not None:
        save_investigation_state(
            session_id=session_id,
            learner_id=effective_learner_id,
            state=report.investigation.model_dump(),
        )

    update_session_verification(
        session_id=session_id,
        learner_id=effective_learner_id,
        topic=payload.topic,
        question_text=payload.question_text,
        question_expression=payload.question_expression,
        target_variable=payload.target_variable,
        verification=report.model_dump(),
        mastery_delta=report.mastery_delta,
    )
    return report


@app.post("/api/investigations/{session_id}/probe", response_model=ProbeEvaluationResponse)
def submit_diagnostic_probe(
    session_id: str,
    payload: ProbeSubmissionRequest,
) -> ProbeEvaluationResponse:
    session = get_session(session_id)
    inv_raw = get_investigation_state(session_id)
    if not session or not session.get("verification") or not inv_raw:
        raise HTTPException(status_code=404, detail="Active investigation not found for this session.")

    report = VerificationReport.model_validate(session["verification"])
    state = InvestigationState.model_validate(inv_raw)
    if state.status in ("unsupported_domain", "uncertain_evidence", "needs_clarification"):
        raise HTTPException(
            status_code=400,
            detail="Diagnostic probing is disabled when domain support or evidence is insufficient.",
        )
    if not payload.selected_option_id and not (payload.free_text and payload.free_text.strip()):
        raise HTTPException(status_code=400, detail="Select an option or enter a brief response to the diagnostic probe.")

    evaluation = evaluate_probe_response(
        state=state,
        report=report,
        selected_option_id=payload.selected_option_id,
        free_text=payload.free_text,
    )

    state.hypotheses = evaluation.updated_hypotheses
    state.student_response = evaluation.student_response
    state.intervention = evaluation.intervention
    state.probe_answer_summary = evaluation.rubric_verdict
    state.status = "probed_awaiting_repair"
    save_investigation_state(
        session_id=session_id,
        learner_id=payload.learner_id or report.learner_id,
        state=state.model_dump(),
        probe_response=evaluation.student_response.model_dump(),
    )
    return evaluation


@app.post("/api/investigations/{session_id}/repair", response_model=RepairStepResponse)
def verify_investigation_repair(
    session_id: str,
    payload: RepairStepRequest,
) -> RepairStepResponse:
    session = get_session(session_id)
    inv_raw = get_investigation_state(session_id)
    if not session or not session.get("verification"):
        raise HTTPException(status_code=404, detail="Verified session not found.")

    report = VerificationReport.model_validate(session["verification"])
    learner_id = str(session.get("learner_id") or report.learner_id or payload.learner_id)
    res = verify_repaired_steps(
        session_id=session_id,
        learner_id=learner_id,
        report=report,
        rewritten_steps=payload.rewritten_steps,
    )

    if res.is_valid:
        delta = 0
        if report.topic in ALL_TOPICS:
            delta, updated_mastery, _persona, _total = update_mastery_after_verification(
                learner_id=learner_id,
                topic=report.topic,  # type: ignore[arg-type]
                all_steps_valid=True,
                is_complete_solution=res.is_complete_solution,
                first_error_category="none",
                hints_used=int(session.get("max_hint_level") or 1),
                is_retry=True,
                valid_step_ratio=1.0,
                session_id=session_id,
            )
            res.mastery_delta = delta
            res.updated_topic_mastery = updated_mastery

        mark_session_repaired_in_history(
            session_id=session_id,
            is_complete_solution=res.is_complete_solution,
            mastery_delta=delta,
        )

        if inv_raw:
            state = InvestigationState.model_validate(inv_raw)
            state.repair_verified = True
            state.twin_problem = res.twin_problem
            state.status = "repaired_awaiting_twin"
            save_investigation_state(
                session_id=session_id,
                learner_id=learner_id,
                state=state.model_dump(),
            )

    return res


@app.post("/api/investigations/{session_id}/twin-check", response_model=TwinCheckResponse)
def check_twin_problem_transfer(
    session_id: str,
    payload: TwinCheckRequest,
) -> TwinCheckResponse:
    session = get_session(session_id)
    inv_raw = get_investigation_state(session_id)
    if not session or not session.get("verification"):
        raise HTTPException(status_code=404, detail="Verified session not found.")
    if not inv_raw:
        raise HTTPException(
            status_code=400,
            detail="No active investigation found for this session.",
        )

    state = InvestigationState.model_validate(inv_raw)
    if not state.repair_verified or state.twin_problem is None:
        raise HTTPException(
            status_code=400,
            detail="Verify your repaired step before attempting the transfer problem.",
        )
    if payload.twin_id != state.twin_problem.twin_id:
        raise HTTPException(
            status_code=400,
            detail="Submitted twin_id does not match the transfer problem assigned to this session.",
        )

    report = VerificationReport.model_validate(session["verification"])
    learner_id = str(session.get("learner_id") or report.learner_id or payload.learner_id)

    result = verify_twin_transfer(
        session_id=session_id,
        learner_id=learner_id,
        twin_id=state.twin_problem.twin_id,
        student_steps=payload.student_steps,
        twin_problem=state.twin_problem,
    )

    if result.transfer_passed:
        if report.topic in ALL_TOPICS:
            awarded, updated = award_transfer_mastery_bonus_once(
                session_id=session_id,
                learner_id=learner_id,
                topic=report.topic,  # type: ignore[arg-type]
                bonus=result.mastery_bonus,
            )
            if awarded and updated is not None:
                result.updated_topic_mastery = updated
            else:
                result.mastery_bonus = 0
        else:
            result.mastery_bonus = 0

        state.transfer_verified = True
        state.status = "transfer_verified"
        save_investigation_state(
            session_id=session_id,
            learner_id=learner_id,
            state=state.model_dump(),
        )
    return result


@app.post("/api/hints", response_model=HintResponse)
def request_progressive_hint(payload: HintRequest) -> HintResponse:
    session = get_session(payload.session_id)
    if not session or not session.get("verification"):
        raise HTTPException(
            status_code=404,
            detail="Verified session not found. Confirm and verify steps with SymPy before requesting hints.",
        )

    report = VerificationReport.model_validate(session["verification"])
    if not report.domain_supported:
        raise HTTPException(
            status_code=400,
            detail="Hints are unavailable for unsupported mathematical domains.",
        )
    if any(sr.status in ("uncertain", "needs_clarification", "unsupported") for sr in report.step_results):
        raise HTTPException(
            status_code=400,
            detail="Hints are paused until the uncertain or unclarified transcript step is resolved.",
        )

    progress = get_learner_progress(payload.learner_id or report.learner_id)
    hint = generate_progressive_hint(
        report=report,
        level=payload.level,
        persona=progress.persona,
    )
    hint.unlock_remediation = payload.level == 3 or report.remediation_recommended
    record_hint_usage(session_id=payload.session_id, level=payload.level)
    return hint


@app.get("/api/remediation/{session_id}", response_model=RemediationResponse)
def get_remediation_pack(session_id: str) -> RemediationResponse:
    session = get_session(session_id)
    if not session or not session.get("verification"):
        raise HTTPException(status_code=404, detail="Verified session not found.")
    report = VerificationReport.model_validate(session["verification"])
    topic = report.topic if report.topic in ALL_TOPICS else "Two-step equations"
    return build_remediation_pack(
        session_id=session_id,
        topic=topic,  # type: ignore[arg-type]
        error_category=report.first_error_category,
    )


@app.post("/api/remediation/{session_id}/check", response_model=BridgeCheckResponse)
def check_bridge_question(
    session_id: str,
    payload: BridgeCheckRequest,
) -> BridgeCheckResponse:
    session = get_session(session_id)
    if not session or not session.get("verification"):
        raise HTTPException(status_code=404, detail="Verified session not found.")

    report = VerificationReport.model_validate(session["verification"])
    result = verify_bridge_answer(payload.question_id, payload.answer)

    if result.is_correct:
        is_first_time = record_bridge_completion(
            session_id=session_id,
            question_id=payload.question_id,
            learner_id=payload.learner_id or report.learner_id,
        )
        if is_first_time and report.topic in ALL_TOPICS:
            updated = award_bridge_mastery_bonus(
                learner_id=payload.learner_id or report.learner_id,
                topic=report.topic,  # type: ignore[arg-type]
                bonus=result.mastery_bonus,
            )
            result.updated_topic_mastery = updated
        else:
            result.mastery_bonus = 0
    return result


@app.get("/api/learners/{learner_id}/progress", response_model=LearnerProgressResponse)
def fetch_learner_progress(learner_id: str) -> LearnerProgressResponse:
    return get_learner_progress(learner_id)


@app.get("/api/demos", response_model=list[DemoScenarioInfo])
def get_demos() -> list[DemoScenarioInfo]:
    return list_demo_scenarios()


@app.post("/api/demos/start", response_model=SessionUploadResponse)
def start_demo_session(payload: DemoStartRequest) -> SessionUploadResponse:
    try:
        learner_id, extraction, q_url, s_url = build_demo_extraction(
            scenario_id=payload.scenario,
            use_live_vision=payload.use_live_vision,
        )
    except VisionServiceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    session_id = f"demo-{payload.scenario[:5]}-{uuid.uuid4().hex[:8]}"
    demo_images = [
        SessionImageAsset(
            image_id=f"{payload.scenario}-question",
            role="question",
            page_index=0,
            url=q_url,
            mime_type="image/png",
            width=840,
            height=460,
        ),
        SessionImageAsset(
            image_id=f"{payload.scenario}-solution",
            role="solution",
            page_index=0,
            url=s_url,
            mime_type="image/png",
            width=840,
            height=460,
        ),
    ]
    save_session_extraction(
        session_id=session_id,
        learner_id=learner_id,
        extraction=extraction.model_dump(),
        is_demo=True,
        images=[img.model_dump() for img in demo_images],
    )
    return SessionUploadResponse(
        session_id=session_id,
        learner_id=learner_id,
        extraction=extraction,
        question_image_url=q_url,
        solution_image_url=s_url,
        images=demo_images,
    )


@app.post("/api/demos/retry-corrected", response_model=dict)
def demo_retry_corrected(payload: DemoRetryRequest) -> dict:
    session = get_session(payload.session_id)
    hints_used = int(session.get("max_hint_level", 1)) if session else 1

    (
        learner_id,
        topic,
        q_text,
        q_expr,
        target_var,
        retry_steps,
        retry_img_url,
    ) = get_demo_retry_payload(payload.scenario, attempt_stage=payload.attempt_stage)

    context = MathematicalContext(
        topic=topic,
        question_expression=q_expr,
        target_variable=target_var,
        question_text=q_text,
    )
    report, _ = run_reasoning_verification(
        session_id=payload.session_id,
        learner_id=learner_id,
        context=context,
        steps=retry_steps,
    )

    valid_count = sum(1 for sr in report.step_results if sr.status == "verified")
    valid_ratio = valid_count / max(1, len(report.step_results))

    delta, updated_mastery, persona, total_misconceptions = update_mastery_after_verification(
        learner_id=learner_id,
        topic=topic,
        all_steps_valid=report.all_steps_valid,
        is_complete_solution=report.is_complete_solution,
        first_error_category=report.first_error_category,
        hints_used=hints_used,
        is_retry=True,
        valid_step_ratio=valid_ratio,
        session_id=payload.session_id,
    )
    report.mastery_delta = delta
    report.updated_topic_mastery = updated_mastery
    report.learner_persona = persona
    report.remediation_recommended = not report.all_steps_valid and (
        total_misconceptions >= 2 or hints_used >= 3 or payload.attempt_stage == "second_misconception"
    )
    if report.investigation is not None:
        save_investigation_state(
            session_id=payload.session_id,
            learner_id=learner_id,
            state=report.investigation.model_dump(),
        )

    update_session_verification(
        session_id=payload.session_id,
        learner_id=learner_id,
        topic=topic,
        question_text=q_text,
        question_expression=q_expr,
        target_variable=target_var,
        verification=report.model_dump(),
        mastery_delta=delta,
    )

    return {
        "corrected_image_url": retry_img_url,
        "attempt_stage": payload.attempt_stage,
        "report": report.model_dump(),
    }


@app.get("/api/demos/images/{filename}")
def serve_demo_image(filename: str):
    safe_name = Path(filename).name
    file_path = DEMO_IMAGE_DIR / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Demo image not found")
    return FileResponse(str(file_path), media_type="image/png")
