import {
  BridgeCheckResponse,
  ConfirmedStepInput,
  DemoScenarioId,
  DemoScenarioInfo,
  HintResponse,
  LearnerProgressResponse,
  ProbeEvaluationResponse,
  RemediationResponse,
  RepairStepResponse,
  SessionDetailResponse,
  SessionUploadResponse,
  SystemStatusResponse,
  TwinCheckResponse,
  VerificationReport,
} from "../types/tutor";

async function parseResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed with status ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchSystemStatus(): Promise<SystemStatusResponse> {
  const res = await fetch("/api/health");
  return parseResponse<SystemStatusResponse>(res);
}

export async function fetchSessionDetail(sessionId: string): Promise<SessionDetailResponse> {
  const res = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}`);
  return parseResponse<SessionDetailResponse>(res);
}

export async function uploadMathPhotos(params: {
  questionFile: File;
  solutionFile: File;
  learnerId: string;
}): Promise<SessionUploadResponse> {
  const form = new FormData();
  form.append("question_image", params.questionFile);
  form.append("solution_image", params.solutionFile);
  form.append("learner_id", params.learnerId);

  const res = await fetch("/api/sessions/upload", {
    method: "POST",
    body: form,
  });
  return parseResponse<SessionUploadResponse>(res);
}

export async function verifySessionSteps(params: {
  sessionId: string;
  learnerId: string;
  questionText: string;
  questionExpression: string;
  topic: string;
  targetVariable: string;
  steps: ConfirmedStepInput[];
  isRetry?: boolean;
  hintsUsedSoFar?: number;
  isOutOfScope?: boolean;
  scopeNote?: string | null;
}): Promise<VerificationReport> {
  const res = await fetch(`/api/sessions/${encodeURIComponent(params.sessionId)}/verify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: params.learnerId,
      question_text: params.questionText,
      question_expression: params.questionExpression,
      topic: params.topic,
      target_variable: params.targetVariable,
      steps: params.steps,
      is_retry: params.isRetry ?? false,
      hints_used_so_far: params.hintsUsedSoFar ?? 0,
      is_out_of_scope: params.isOutOfScope ?? false,
      scope_note: params.scopeNote ?? null,
    }),
  });
  return parseResponse<VerificationReport>(res);
}

export async function submitDiagnosticProbe(params: {
  sessionId: string;
  learnerId: string;
  selectedOptionId?: string;
  freeText?: string;
}): Promise<ProbeEvaluationResponse> {
  const res = await fetch(`/api/investigations/${encodeURIComponent(params.sessionId)}/probe`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: params.learnerId,
      selected_option_id: params.selectedOptionId,
      free_text: params.freeText,
    }),
  });
  return parseResponse<ProbeEvaluationResponse>(res);
}

export async function submitRepairedSteps(params: {
  sessionId: string;
  learnerId: string;
  rewrittenSteps: string[];
}): Promise<RepairStepResponse> {
  const res = await fetch(`/api/investigations/${encodeURIComponent(params.sessionId)}/repair`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: params.learnerId,
      rewritten_steps: params.rewrittenSteps,
    }),
  });
  return parseResponse<RepairStepResponse>(res);
}

export async function submitTwinTransferCheck(params: {
  sessionId: string;
  learnerId: string;
  twinId: string;
  studentSteps: string[];
}): Promise<TwinCheckResponse> {
  const res = await fetch(`/api/investigations/${encodeURIComponent(params.sessionId)}/twin-check`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: params.learnerId,
      twin_id: params.twinId,
      student_steps: params.studentSteps,
    }),
  });
  return parseResponse<TwinCheckResponse>(res);
}

export async function requestProgressiveHint(params: {
  sessionId: string;
  learnerId: string;
  level: 1 | 2 | 3;
}): Promise<HintResponse> {
  const res = await fetch("/api/hints", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: params.sessionId,
      learner_id: params.learnerId,
      level: params.level,
    }),
  });
  return parseResponse<HintResponse>(res);
}

export async function fetchRemediationPack(sessionId: string): Promise<RemediationResponse> {
  const res = await fetch(`/api/remediation/${encodeURIComponent(sessionId)}`);
  return parseResponse<RemediationResponse>(res);
}

export async function checkBridgeQuestion(params: {
  sessionId: string;
  learnerId: string;
  questionId: string;
  answer: string;
}): Promise<BridgeCheckResponse> {
  const res = await fetch(`/api/remediation/${encodeURIComponent(params.sessionId)}/check`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      learner_id: params.learnerId,
      question_id: params.questionId,
      answer: params.answer,
    }),
  });
  return parseResponse<BridgeCheckResponse>(res);
}

export async function fetchLearnerProgress(learnerId: string): Promise<LearnerProgressResponse> {
  const res = await fetch(`/api/learners/${encodeURIComponent(learnerId)}/progress`);
  return parseResponse<LearnerProgressResponse>(res);
}

export async function fetchDemoScenarios(): Promise<DemoScenarioInfo[]> {
  const res = await fetch("/api/demos");
  return parseResponse<DemoScenarioInfo[]>(res);
}

export async function startDemoScenario(params: {
  scenario: DemoScenarioId;
  useLiveVision?: boolean;
}): Promise<SessionUploadResponse> {
  const res = await fetch("/api/demos/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      scenario: params.scenario,
      use_live_vision: params.useLiveVision ?? false,
    }),
  });
  return parseResponse<SessionUploadResponse>(res);
}

export async function retryDemoCorrected(params: {
  sessionId: string;
  scenario: DemoScenarioId;
  attemptStage?: "second_misconception" | "corrected";
}): Promise<{
  corrected_image_url: string;
  attempt_stage: "second_misconception" | "corrected";
  report: VerificationReport;
}> {
  const res = await fetch("/api/demos/retry-corrected", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: params.sessionId,
      scenario: params.scenario,
      attempt_stage: params.attemptStage ?? "corrected",
    }),
  });
  return parseResponse<{
    corrected_image_url: string;
    attempt_stage: "second_misconception" | "corrected";
    report: VerificationReport;
  }>(res);
}
