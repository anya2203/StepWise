import { useCallback, useEffect, useState } from "react";
import { BarChart3, BookOpenCheck, CheckCircle2 } from "lucide-react";
import {
  checkBridgeQuestion,
  fetchLearnerProgress,
  fetchRemediationPack,
  fetchSessionDetail,
  fetchSystemStatus,
  requestProgressiveHint,
  retryDemoCorrected,
  startDemoScenario,
  submitDiagnosticProbe,
  submitRepairedSteps,
  submitTwinTransferCheck,
  uploadMathPhotos,
  verifySessionSteps,
} from "./api/client";
import {
  BridgeCheckResponse,
  DemoScenarioId,
  HintResponse,
  LearnerProgressResponse,
  ProbeEvaluationResponse,
  RemediationResponse,
  RepairStepResponse,
  SessionUploadResponse,
  SystemStatusResponse,
  TwinCheckResponse,
  VerificationReport,
} from "./types/tutor";
import { ClayChip } from "./components/clay/ClayChip";
import { ClaySnackBar } from "./components/clay/ClaySnackBar";
import { IntaglioMotif } from "./components/clay/IntaglioMotif";
import { StepWiseLogo } from "./components/StepWiseLogo";
import { PhotoUploadWorkspace } from "./components/PhotoUploadWorkspace";
import { EditableStep } from "./components/StepConfirmationPanel";
import { ReasoningWorkspace } from "./components/ReasoningWorkspace";
import { LearnerDemoBar } from "./components/LearnerDemoBar";
import { MasteryPanel } from "./components/MasteryPanel";

type ActiveTab = "tutor" | "mastery";
type WorkflowStage = "upload" | "investigate";

const WORKSPACE_LEARNER_ID = "student-default";
const ACTIVE_SESSION_STORAGE_KEY = "stepwise_active_session_v1";

interface PersistedSessionRef {
  sessionId: string;
  questionImageUrl: string | null;
  solutionImageUrl: string | null;
  activeDemo: DemoScenarioId | null;
}

function saveActiveSessionRef(ref: PersistedSessionRef | null) {
  try {
    if (!ref) {
      window.sessionStorage.removeItem(ACTIVE_SESSION_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(ACTIVE_SESSION_STORAGE_KEY, JSON.stringify(ref));
    }
  } catch {
    // ignore storage errors in restricted contexts
  }
}

function loadActiveSessionRef(): PersistedSessionRef | null {
  try {
    const raw = window.sessionStorage.getItem(ACTIVE_SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PersistedSessionRef>;
    if (!parsed.sessionId) return null;
    return {
      sessionId: parsed.sessionId,
      questionImageUrl: parsed.questionImageUrl ?? null,
      solutionImageUrl: parsed.solutionImageUrl ?? null,
      activeDemo: parsed.activeDemo ?? null,
    };
  } catch {
    return null;
  }
}

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("tutor");
  const [stage, setStage] = useState<WorkflowStage>("upload");

  const [systemStatus, setSystemStatus] = useState<SystemStatusResponse | null>(null);
  const [progress, setProgress] = useState<LearnerProgressResponse | null>(null);
  const [loadingProgress, setLoadingProgress] = useState(false);

  // Upload state
  const [questionFile, setQuestionFile] = useState<File | null>(null);
  const [solutionFile, setSolutionFile] = useState<File | null>(null);
  const [questionPreviewUrl, setQuestionPreviewUrl] = useState<string | null>(null);
  const [solutionPreviewUrl, setSolutionPreviewUrl] = useState<string | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Active reasoning session & editable OCR transcript state
  const [session, setSession] = useState<SessionUploadResponse | null>(null);
  const [questionText, setQuestionText] = useState("");
  const [questionExpression, setQuestionExpression] = useState("");
  const [topic, setTopic] = useState<string>("Two-step equations");
  const [targetVariable, setTargetVariable] = useState("x");
  const [questionEdited, setQuestionEdited] = useState(false);
  const [editableSteps, setEditableSteps] = useState<EditableStep[]>([]);

  // Verification, investigation, hints & remediation state
  const [isVerifying, setIsVerifying] = useState(false);
  const [report, setReport] = useState<VerificationReport | null>(null);
  const [probeEval, setProbeEval] = useState<ProbeEvaluationResponse | null>(null);
  const [repairResult, setRepairResult] = useState<RepairStepResponse | null>(null);
  const [twinResult, setTwinResult] = useState<TwinCheckResponse | null>(null);
  const [isSubmittingProbe, setIsSubmittingProbe] = useState(false);
  const [isCheckingRepair, setIsCheckingRepair] = useState(false);
  const [isCheckingTwin, setIsCheckingTwin] = useState(false);

  const [hints, setHints] = useState<HintResponse[]>([]);
  const [loadingHintLevel, setLoadingHintLevel] = useState<1 | 2 | 3 | null>(null);
  const [remediation, setRemediation] = useState<RemediationResponse | null>(null);
  const [bridgeResults, setBridgeResults] = useState<Record<string, BridgeCheckResponse>>({});
  const [checkingBridgeId, setCheckingBridgeId] = useState<string | null>(null);

  // Sample exercise state
  const [loadingDemo, setLoadingDemo] = useState<DemoScenarioId | null>(null);
  const [activeDemo, setActiveDemo] = useState<DemoScenarioId | null>(null);
  const [demoAttemptCount, setDemoAttemptCount] = useState<number>(1);
  const [isRetrying, setIsRetrying] = useState(false);

  // Toast snackbar
  const [toast, setToast] = useState<{ message: string; tone: "info" | "success" | "error" } | null>(null);

  const showToast = useCallback((message: string, tone: "info" | "success" | "error" = "info") => {
    setToast({ message, tone });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  const loadProgress = useCallback(async () => {
    setLoadingProgress(true);
    try {
      const data = await fetchLearnerProgress(WORKSPACE_LEARNER_ID);
      setProgress(data);
    } catch {
      // handled silently on startup
    } finally {
      setLoadingProgress(false);
    }
  }, []);

  useEffect(() => {
    fetchSystemStatus()
      .then(setSystemStatus)
      .catch(() => {
        showToast("Backend API is not reachable on /api/health.", "error");
      });
    loadProgress();

    const saved = loadActiveSessionRef();
    if (saved) {
      fetchSessionDetail(saved.sessionId)
        .then((detail) => {
          if (!detail.extraction) return;
          setSession({
            session_id: detail.session_id,
            learner_id: detail.learner_id,
            extraction: detail.extraction,
            question_image_url: saved.questionImageUrl,
            solution_image_url: saved.solutionImageUrl,
          });
          setActiveDemo(saved.activeDemo);
          setQuestionText(detail.extraction.question_text);
          setQuestionExpression(
            detail.verification?.question_expression ?? detail.extraction.question_expression
          );
          setTopic(detail.verification?.topic ?? detail.extraction.topic);
          setTargetVariable(
            detail.verification?.target_variable ?? detail.extraction.target_variable
          );
          if (saved.questionImageUrl && !saved.questionImageUrl.startsWith("blob:")) {
            setQuestionPreviewUrl(saved.questionImageUrl);
          }
          if (saved.solutionImageUrl && !saved.solutionImageUrl.startsWith("blob:")) {
            setSolutionPreviewUrl(saved.solutionImageUrl);
          }
          const verifiedSteps = detail.verification?.step_results;
          if (verifiedSteps && verifiedSteps.length > 0) {
            setEditableSteps(
              verifiedSteps.map((s) => ({
                step_number: s.step_number,
                raw_text: s.expression,
                expression: s.expression,
                confidence: s.ocr_confidence,
                needs_confirmation: false,
                confirmed: true,
                user_verified_transcript: true,
              }))
            );
          } else {
            setEditableSteps(
              detail.extraction.steps.map((s) => ({
                step_number: s.step_number,
                raw_text: s.raw_text,
                expression: s.normalized_expression,
                confidence: s.confidence,
                needs_confirmation: s.needs_confirmation,
                confirmed: !s.needs_confirmation,
                user_verified_transcript: false,
                ocr_note: s.ocr_note,
              }))
            );
          }
          if (detail.verification) {
            const hydratedReport: VerificationReport = {
              ...detail.verification,
              investigation: detail.investigation ?? detail.verification.investigation ?? null,
              curriculum_evidence:
                detail.verification.curriculum_evidence ??
                detail.investigation?.curriculum_evidence ??
                null,
            };
            setReport(hydratedReport);
          }
          setStage("investigate");
        })
        .catch(() => {
          saveActiveSessionRef(null);
        });
    }
  }, [showToast, loadProgress]);

  const loadRemediationForSession = useCallback(async (sessionId: string) => {
    try {
      const pack = await fetchRemediationPack(sessionId);
      setRemediation(pack);
    } catch {
      // non-fatal
    }
  }, []);

  const clearInvestigationState = () => {
    setProbeEval(null);
    setRepairResult(null);
    setTwinResult(null);
    setHints([]);
    setRemediation(null);
    setBridgeResults({});
  };

  const handleSelectQuestionFile = (file: File | null) => {
    if (questionPreviewUrl && questionPreviewUrl.startsWith("blob:")) {
      URL.revokeObjectURL(questionPreviewUrl);
    }
    setQuestionFile(file);
    setQuestionPreviewUrl(file ? URL.createObjectURL(file) : null);
    setUploadError(null);
  };

  const handleSelectSolutionFile = (file: File | null) => {
    if (solutionPreviewUrl && solutionPreviewUrl.startsWith("blob:")) {
      URL.revokeObjectURL(solutionPreviewUrl);
    }
    setSolutionFile(file);
    setSolutionPreviewUrl(file ? URL.createObjectURL(file) : null);
    setUploadError(null);
  };

  const openUnifiedWorkspace = (
    res: SessionUploadResponse,
    qImgUrl: string | null,
    sImgUrl: string | null
  ) => {
    setSession(res);
    setQuestionText(res.extraction.question_text);
    setQuestionExpression(res.extraction.question_expression);
    setTopic(res.extraction.topic);
    setTargetVariable(res.extraction.target_variable);
    setQuestionEdited(false);
    setEditableSteps(
      res.extraction.steps.map((s) => ({
        step_number: s.step_number,
        raw_text: s.raw_text,
        expression: s.normalized_expression,
        confidence: s.confidence,
        needs_confirmation: s.needs_confirmation,
        confirmed: !s.needs_confirmation,
        user_verified_transcript: false,
        ocr_note: s.ocr_note,
      }))
    );
    if (qImgUrl) setQuestionPreviewUrl(qImgUrl);
    if (sImgUrl) setSolutionPreviewUrl(sImgUrl);
    setReport(null);
    clearInvestigationState();
    setStage("investigate");
    setActiveTab("tutor");
    saveActiveSessionRef({
      sessionId: res.session_id,
      questionImageUrl: qImgUrl && !qImgUrl.startsWith("blob:") ? qImgUrl : null,
      solutionImageUrl: sImgUrl && !sImgUrl.startsWith("blob:") ? sImgUrl : null,
      activeDemo: res.session_id.startsWith("demo-") ? activeDemo : null,
    });
  };

  const handleUploadPhotos = async () => {
    if (!questionFile || !solutionFile) return;
    setIsUploading(true);
    setUploadError(null);
    setActiveDemo(null);
    setDemoAttemptCount(1);
    try {
      const res = await uploadMathPhotos({
        questionFile,
        solutionFile,
        learnerId: WORKSPACE_LEARNER_ID,
      });
      openUnifiedWorkspace(res, questionPreviewUrl, solutionPreviewUrl);
      showToast("Photos recognised. Review the transcript and run SymPy verification.", "success");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to recognise photos.";
      setUploadError(msg);
      showToast(msg, "error");
    } finally {
      setIsUploading(false);
    }
  };

  const handleLaunchDemo = async (scenario: DemoScenarioId, useLiveVision: boolean) => {
    setLoadingDemo(scenario);
    setUploadError(null);
    try {
      const res = await startDemoScenario({ scenario, useLiveVision });
      setActiveDemo(scenario);
      setDemoAttemptCount(1);
      setQuestionFile(null);
      setSolutionFile(null);
      openUnifiedWorkspace(
        res,
        res.question_image_url ?? null,
        res.solution_image_url ?? null
      );
      saveActiveSessionRef({
        sessionId: res.session_id,
        questionImageUrl: res.question_image_url ?? null,
        solutionImageUrl: res.solution_image_url ?? null,
        activeDemo: scenario,
      });
      showToast("Sample exercise loaded into the Reasoning Workspace.", "info");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load sample exercise.";
      showToast(msg, "error");
    } finally {
      setLoadingDemo(null);
    }
  };

  const handleVerifyWithSymPy = async () => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setIsVerifying(true);
    try {
      const result = await verifySessionSteps({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        questionText,
        questionExpression,
        topic,
        targetVariable,
        steps: editableSteps.map((s, idx) => ({
          step_number: idx + 1,
          expression: s.expression.trim(),
          confirmed: s.confirmed,
          ocr_confidence: s.confidence,
          needs_clarification: s.needs_confirmation && !s.confirmed,
          user_verified_transcript: Boolean(s.user_verified_transcript),
        })),
        isRetry: report !== null,
        hintsUsedSoFar: hints.reduce((acc, h) => Math.max(acc, h.level), 0),
        isOutOfScope: questionEdited ? false : session.extraction.is_out_of_scope,
        scopeNote: questionEdited ? null : session.extraction.scope_note,
      });
      setReport(result);
      clearInvestigationState();
      if (result.remediation_recommended) {
        await loadRemediationForSession(session.session_id);
      }
      await loadProgress();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "SymPy verification failed.";
      showToast(msg, "error");
    } finally {
      setIsVerifying(false);
    }
  };

  const handleSubmitProbe = async (selectedOptionId?: string, freeText?: string) => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setIsSubmittingProbe(true);
    try {
      const evaluation = await submitDiagnosticProbe({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        selectedOptionId,
        freeText,
      });
      setProbeEval(evaluation);
      showToast("Hypotheses updated from your probe response.", "info");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not evaluate probe response.";
      showToast(msg, "error");
    } finally {
      setIsSubmittingProbe(false);
    }
  };

  const handleSubmitRepair = async (rewrittenSteps: string[]) => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setIsCheckingRepair(true);
    try {
      const res = await submitRepairedSteps({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        rewrittenSteps,
      });
      setRepairResult(res);
      setTwinResult(null);
      if (res.is_valid) {
        if (typeof res.updated_topic_mastery === "number") {
          setReport((prev) =>
            prev
              ? {
                  ...prev,
                  updated_topic_mastery: res.updated_topic_mastery,
                  mastery_delta: res.mastery_delta,
                }
              : prev
          );
        }
        await loadProgress();
        showToast("Correction verified by SymPy! Complete the twin transfer check below.", "success");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not verify repaired step.";
      showToast(msg, "error");
    } finally {
      setIsCheckingRepair(false);
    }
  };

  const handleSubmitTwin = async (twinId: string, studentSteps: string[]) => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setIsCheckingTwin(true);
    try {
      const res = await submitTwinTransferCheck({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        twinId,
        studentSteps,
      });
      setTwinResult(res);
      if (res.transfer_passed) {
        if (typeof res.updated_topic_mastery === "number") {
          setReport((prev) =>
            prev ? { ...prev, updated_topic_mastery: res.updated_topic_mastery } : prev
          );
        }
        await loadProgress();
        showToast("Transfer verified by SymPy!", "success");
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not verify twin solution.";
      showToast(msg, "error");
    } finally {
      setIsCheckingTwin(false);
    }
  };

  const handleRequestHint = async (level: 1 | 2 | 3) => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setLoadingHintLevel(level);
    try {
      const hint = await requestProgressiveHint({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        level,
      });
      setHints((prev) => {
        const filtered = prev.filter((h) => h.level !== level);
        return [...filtered, hint].sort((a, b) => a.level - b.level);
      });
      if (hint.unlock_remediation) {
        await loadRemediationForSession(session.session_id);
      }
      await loadProgress();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not generate hint.";
      showToast(msg, "error");
    } finally {
      setLoadingHintLevel(null);
    }
  };

  const handleCheckBridgeAnswer = async (questionId: string, answer: string) => {
    if (!session) return;
    const activeLearnerId = session.learner_id || WORKSPACE_LEARNER_ID;
    setCheckingBridgeId(questionId);
    try {
      const res = await checkBridgeQuestion({
        sessionId: session.session_id,
        learnerId: activeLearnerId,
        questionId,
        answer,
      });
      setBridgeResults((prev) => ({ ...prev, [questionId]: res }));
      if (res.is_correct && typeof res.updated_topic_mastery === "number") {
        setReport((prev) =>
          prev ? { ...prev, updated_topic_mastery: res.updated_topic_mastery } : prev
        );
        await loadProgress();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not check bridge answer.";
      showToast(msg, "error");
    } finally {
      setCheckingBridgeId(null);
    }
  };

  const handleDemoRetryStage = async (attemptStage: "second_misconception" | "corrected") => {
    if (!session || !activeDemo) return;
    setIsRetrying(true);
    try {
      const res = await retryDemoCorrected({
        sessionId: session.session_id,
        scenario: activeDemo,
        attemptStage,
      });
      setSolutionPreviewUrl(res.corrected_image_url);
      setReport(res.report);
      clearInvestigationState();
      setDemoAttemptCount((c) => c + 1);
      if (res.report.remediation_recommended) {
        await loadRemediationForSession(session.session_id);
      }
      await loadProgress();
      showToast(
        attemptStage === "second_misconception"
          ? "Follow-up attempt checked: SymPy caught a transposition slip at Step 3."
          : "Repaired working verified by SymPy — mastery updated.",
        attemptStage === "corrected" ? "success" : "info"
      );
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sample retry failed.";
      showToast(msg, "error");
    } finally {
      setIsRetrying(false);
    }
  };

  const handleUploadCorrectedSolutionPhoto = async (newSolutionFile: File) => {
    if (!questionFile) {
      showToast("Original question photo is missing — please upload both photos.", "error");
      setStage("upload");
      return;
    }
    setIsRetrying(true);
    try {
      handleSelectSolutionFile(newSolutionFile);
      const res = await uploadMathPhotos({
        questionFile,
        solutionFile: newSolutionFile,
        learnerId: WORKSPACE_LEARNER_ID,
      });
      const newUrl = URL.createObjectURL(newSolutionFile);
      openUnifiedWorkspace(res, questionPreviewUrl, newUrl);
      showToast("Revised handwritten photo recognised. Confirm transcript to re-verify.", "success");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not recognise revised photo.";
      showToast(msg, "error");
    } finally {
      setIsRetrying(false);
    }
  };

  const handleResetToNewProblem = () => {
    setStage("upload");
    setSession(null);
    setReport(null);
    clearInvestigationState();
    setActiveDemo(null);
    setDemoAttemptCount(1);
    setQuestionFile(null);
    setSolutionFile(null);
    setQuestionPreviewUrl(null);
    setSolutionPreviewUrl(null);
    setUploadError(null);
    setActiveTab("tutor");
    saveActiveSessionRef(null);
  };

  return (
    <div className="min-h-screen bg-clay-bg text-clay-text relative">
      <IntaglioMotif />

      {/* Compact StepWise Header */}
      <header className="relative z-10 border-b border-clay-border bg-clay-surface/95 backdrop-blur-sm">
        <div className="max-w-6xl mx-auto px-[20px] py-[12px] flex items-center justify-between gap-[12px]">
          <button
            type="button"
            onClick={() => setActiveTab("tutor")}
            aria-label="StepWise Home"
            className="flex items-center cursor-pointer text-left"
          >
            <StepWiseLogo variant="horizontal" />
          </button>

          <nav aria-label="Primary navigation" className="flex items-center gap-[8px]">
            <ClayChip
              tone="teal"
              selected={activeTab === "tutor"}
              icon={<BookOpenCheck className="w-4 h-4" />}
              onClick={() => setActiveTab("tutor")}
              className="!py-[6px] !px-[14px] !min-h-[40px]"
            >
              Reasoning Studio
            </ClayChip>
            <ClayChip
              tone="purple"
              selected={activeTab === "mastery"}
              icon={<BarChart3 className="w-4 h-4" />}
              onClick={() => {
                setActiveTab("mastery");
                loadProgress();
              }}
              className="!py-[6px] !px-[14px] !min-h-[40px]"
            >
              {progress?.overall_mastery !== null && progress?.overall_mastery !== undefined
                ? `Mastery (${progress.overall_mastery}%)`
                : "Mastery"}
            </ClayChip>
          </nav>
        </div>
      </header>

      <main
        className={`relative z-10 mx-auto px-[20px] py-[28px] flex flex-col gap-[24px] ${
          stage === "investigate" && activeTab === "tutor" ? "max-w-6xl" : "max-w-4xl"
        }`}
      >
        {/* Minimal Stage Trail when investigating */}
        {activeTab === "tutor" && stage === "investigate" && (
          <div className="flex items-center gap-[8px]">
            <button
              type="button"
              onClick={() => setStage("upload")}
              className="inline-flex items-center gap-[4px] rounded-clayFull px-[12px] py-[4px] min-h-[32px] bg-wash-teal text-clay-text type-label-sm cursor-pointer"
            >
              <CheckCircle2 className="w-3.5 h-3.5 text-[#2D7A56]" />
              1. Upload Photos
            </button>
            <span className="type-label-sm text-clay-textMuted">→</span>
            <span className="inline-flex items-center rounded-clayFull px-[12px] py-[4px] min-h-[32px] bg-clay-text text-clay-bg type-label-sm">
              2. Reasoning Investigation
            </span>
          </div>
        )}

        {activeTab === "tutor" ? (
          stage === "upload" ? (
            <>
              <PhotoUploadWorkspace
                questionFile={questionFile}
                solutionFile={solutionFile}
                questionPreviewUrl={questionPreviewUrl}
                solutionPreviewUrl={solutionPreviewUrl}
                geminiConfigured={Boolean(systemStatus?.gemini_configured)}
                visionModel={systemStatus?.vision_model ?? "gemini-3.5-flash-lite"}
                isUploading={isUploading}
                uploadError={uploadError}
                onSelectQuestion={handleSelectQuestionFile}
                onSelectSolution={handleSelectSolutionFile}
                onSubmitPhotos={handleUploadPhotos}
                onClearError={() => setUploadError(null)}
              />

              <LearnerDemoBar
                geminiConfigured={Boolean(systemStatus?.gemini_configured)}
                loadingScenario={loadingDemo}
                activeScenario={activeDemo}
                onLaunchDemo={handleLaunchDemo}
              />
            </>
          ) : (
            session && (
              <ReasoningWorkspace
                extraction={session.extraction}
                questionText={questionText}
                questionExpression={questionExpression}
                topic={topic}
                targetVariable={targetVariable}
                steps={editableSteps}
                questionImageUrl={questionPreviewUrl}
                solutionImageUrl={solutionPreviewUrl}
                isVerifying={isVerifying}
                report={report}
                probeEval={probeEval}
                repairResult={repairResult}
                twinResult={twinResult}
                isSubmittingProbe={isSubmittingProbe}
                isCheckingRepair={isCheckingRepair}
                isCheckingTwin={isCheckingTwin}
                hints={hints}
                loadingHintLevel={loadingHintLevel}
                remediation={remediation}
                bridgeResults={bridgeResults}
                checkingBridgeId={checkingBridgeId}
                activeDemoScenario={activeDemo}
                demoAttemptCount={demoAttemptCount}
                isRetrying={isRetrying}
                onChangeQuestionExpression={(val) => {
                  setQuestionExpression(val);
                  setQuestionEdited(true);
                }}
                onChangeStepExpression={(idx, val) =>
                  setEditableSteps((prev) =>
                    prev.map((item, i) =>
                      i === idx
                        ? { ...item, expression: val, confirmed: true, user_verified_transcript: true }
                        : item
                    )
                  )
                }
                onToggleStepConfirmed={(idx) =>
                  setEditableSteps((prev) =>
                    prev.map((item, i) =>
                      i === idx
                        ? {
                            ...item,
                            confirmed: !item.confirmed,
                            user_verified_transcript: !item.confirmed,
                          }
                        : item
                    )
                  )
                }
                onConfirmAllSteps={() =>
                  setEditableSteps((prev) =>
                    prev.map((item) => ({
                      ...item,
                      confirmed: true,
                      user_verified_transcript: true,
                    }))
                  )
                }
                onAddStep={() =>
                  setEditableSteps((prev) => [
                    ...prev,
                    {
                      step_number: prev.length + 1,
                      raw_text: "",
                      expression: "",
                      confidence: 1.0,
                      needs_confirmation: false,
                      confirmed: true,
                      user_verified_transcript: true,
                    },
                  ])
                }
                onRemoveStep={(idx) =>
                  setEditableSteps((prev) =>
                    prev
                      .filter((_, i) => i !== idx)
                      .map((item, i) => ({ ...item, step_number: i + 1 }))
                  )
                }
                onVerifyWithSymPy={handleVerifyWithSymPy}
                onSubmitProbe={handleSubmitProbe}
                onSubmitRepair={handleSubmitRepair}
                onSubmitTwin={handleSubmitTwin}
                onRequestHint={handleRequestHint}
                onCheckBridgeAnswer={handleCheckBridgeAnswer}
                onDemoRetryStage={handleDemoRetryStage}
                onUploadCorrectedSolutionPhoto={handleUploadCorrectedSolutionPhoto}
                onStartNewProblem={handleResetToNewProblem}
                onViewMastery={() => {
                  setActiveTab("mastery");
                  loadProgress();
                }}
              />
            )
          )
        ) : (
          <MasteryPanel
            progress={progress}
            loading={loadingProgress}
            onRefresh={loadProgress}
            onReturnToTutor={() => setActiveTab("tutor")}
          />
        )}
      </main>

      <ClaySnackBar
        message={toast?.message ?? null}
        tone={toast?.tone ?? "info"}
        onDismiss={() => setToast(null)}
      />
    </div>
  );
}
