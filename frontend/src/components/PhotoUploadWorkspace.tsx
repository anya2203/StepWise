import React, { useRef, useState } from "react";
import { Camera, CheckCircle2, ImagePlus, Sparkles, Trash2 } from "lucide-react";
import { ClayButton } from "./clay/ClayButton";
import { ClayCard } from "./clay/ClayCard";

interface PhotoUploadWorkspaceProps {
  questionFile: File | null;
  solutionFile: File | null;
  questionPreviewUrl: string | null;
  solutionPreviewUrl: string | null;
  geminiConfigured: boolean;
  visionModel: string;
  isUploading: boolean;
  uploadError: string | null;
  onSelectQuestion: (file: File | null) => void;
  onSelectSolution: (file: File | null) => void;
  onSubmitPhotos: () => void;
  onClearError: () => void;
}

interface DropSlotProps {
  stepNumber: string;
  title: string;
  subtitle: string;
  file: File | null;
  previewUrl: string | null;
  icon: "question" | "working";
  onFileChange: (file: File | null) => void;
}

const PhotoDropSlot: React.FC<DropSlotProps> = ({
  stepNumber,
  title,
  subtitle,
  file,
  previewUrl,
  icon,
  onFileChange,
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const picked = files[0];
    if (!picked.type.startsWith("image/")) return;
    onFileChange(picked);
  };

  return (
    <ClayCard
      selected={Boolean(previewUrl)}
      padding="hero"
      className="flex flex-col gap-[16px] h-full"
    >
      <div className="flex items-start justify-between gap-[12px]">
        <div>
          <span className="type-pill-badge text-clay-textMuted">{stepNumber}</span>
          <h3 className="type-h2 text-clay-text mt-[4px]">{title}</h3>
          <p className="type-body-sm text-clay-textMuted mt-[4px]">{subtitle}</p>
        </div>

        {previewUrl && (
          <button
            type="button"
            onClick={() => {
              onFileChange(null);
              if (inputRef.current) inputRef.current.value = "";
            }}
            aria-label={`Remove ${title}`}
            className="inline-flex items-center gap-[4px] rounded-clayFull px-[10px] py-[6px] min-h-[36px] type-label-sm text-clay-textMuted hover:bg-clay-surfaceAlt cursor-pointer shrink-0"
          >
            <Trash2 className="w-4 h-4" />
            Clear
          </button>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="sr-only"
        onChange={(e) => handleFiles(e.target.files)}
      />

      {previewUrl ? (
        <div className="flex flex-col gap-[12px] flex-1">
          <div className="rounded-clayLg overflow-hidden bg-clay-surfaceAlt/60 flex items-center justify-center h-[230px]">
            <img
              src={previewUrl}
              alt={title}
              className="w-full h-full object-contain"
            />
          </div>
          <div className="flex items-center justify-between gap-[10px]">
            <div className="flex items-center gap-[8px] type-label-sm text-clay-text truncate">
              <CheckCircle2 className="w-4 h-4 text-[#2D7A56] shrink-0" />
              <span className="truncate">{file ? file.name : "Photo ready"}</span>
            </div>
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="rounded-clayFull px-[12px] py-[6px] min-h-[36px] type-label-sm text-clay-text bg-clay-surfaceAlt hover:bg-clay-border/60 clay-pressable cursor-pointer shrink-0"
            >
              Replace
            </button>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            handleFiles(e.dataTransfer.files);
          }}
          className={[
            "clay-well flex-1 rounded-clayLg border-thick border-dashed p-[28px] min-h-[240px]",
            "flex flex-col items-center justify-center text-center gap-[12px] cursor-pointer",
            "transition-colors duration-150",
            dragging ? "border-clay-text bg-wash-teal/65" : "border-clay-borderControl/80 hover:border-clay-text",
          ].join(" ")}
        >
          <div className="w-[56px] h-[56px] rounded-clayMd bg-clay-surface border-card border-clay-border flex items-center justify-center">
            {icon === "question" ? (
              <Camera className="w-7 h-7 text-clay-text" />
            ) : (
              <ImagePlus className="w-7 h-7 text-clay-text" />
            )}
          </div>
          <div>
            <p className="type-title-xs text-clay-text">
              Upload or drop photo here
            </p>
            <p className="type-body-sm text-clay-textMuted mt-[4px]">
              PNG, JPEG, or WebP · Well-lit & readable
            </p>
          </div>
        </button>
      )}
    </ClayCard>
  );
};

export const PhotoUploadWorkspace: React.FC<PhotoUploadWorkspaceProps> = ({
  questionFile,
  solutionFile,
  questionPreviewUrl,
  solutionPreviewUrl,
  geminiConfigured,
  visionModel,
  isUploading,
  uploadError,
  onSelectQuestion,
  onSelectSolution,
  onSubmitPhotos,
  onClearError,
}) => {
  const canRecognise = Boolean(questionFile && solutionFile);

  return (
    <section className="flex flex-col gap-[24px] animate-clay-rise">
      {/* 3. Welcome heading and short description */}
      <div className="max-w-2xl">
        <h2 className="type-display-lg text-clay-text">
          Check your maths working, step by step
        </h2>
        <p className="type-body-md text-clay-textMuted mt-[8px]">
          Upload a photograph of the question and a photograph of your handwritten attempt.
          SymPy verifies every algebraic step independently, and StepWise guides you with progressive hints.
        </p>
      </div>

      {uploadError && (
        <div
          role="alert"
          className="rounded-clayLg border-card border-accent-error bg-[#D98A8A]/15 px-[18px] py-[14px] flex items-start justify-between gap-[12px]"
        >
          <p className="type-body-sm text-clay-text">
            <strong>Vision recognition unavailable:</strong> {uploadError}
          </p>
          <button
            type="button"
            onClick={onClearError}
            className="shrink-0 type-label-sm text-clay-text underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* 4. Two prominent, equally sized photo-upload panels */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-[20px]">
        <PhotoDropSlot
          stepNumber="Photo 1"
          title="Maths Question"
          subtitle="Snap or upload the textbook or worksheet equation."
          file={questionFile}
          previewUrl={questionPreviewUrl}
          icon="question"
          onFileChange={onSelectQuestion}
        />
        <PhotoDropSlot
          stepNumber="Photo 2"
          title="Handwritten Working"
          subtitle="Snap or upload your notebook lines showing each step."
          file={solutionFile}
          previewUrl={solutionPreviewUrl}
          icon="working"
          onFileChange={onSelectSolution}
        />
      </div>

      {/* 5. Clear primary action */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-[14px] pt-[4px]">
        <p className="type-body-sm text-clay-textMuted">
          {geminiConfigured ? (
            <>Live vision OCR ready ({visionModel}). Low-confidence lines are flagged for confirmation.</>
          ) : (
            <>
              Live photo OCR needs <code className="px-1.5 py-0.5 rounded bg-clay-surfaceAlt text-clay-text text-[12px]">GEMINI_API_KEY</code> in <code className="px-1.5 py-0.5 rounded bg-clay-surfaceAlt text-clay-text text-[12px]">backend/.env</code> — StepWise never fakes OCR.
            </>
          )}
        </p>

        <ClayButton
          variant="primary"
          loading={isUploading}
          disabled={!canRecognise}
          icon={<Sparkles className="w-5 h-5" />}
          onClick={onSubmitPhotos}
          className="sm:shrink-0 px-[28px]"
        >
          Recognise Question &amp; Working
        </ClayButton>
      </div>
    </section>
  );
};
