import React, { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

interface ExamQuestion {
  assessment_question_id: number;
  question_id: number;
  marks: number;
  statement: string;
  question_type: string;
  options: Array<{ label: string; option_text: string }>;
  saved_answer_text?: string | null;
  saved_selected_options: string[];
  is_marked_for_review: boolean;
  revision: number;
}

export const ExamAttemptPage: React.FC = () => {
  const { assessmentId } = useParams();
  const { accessToken, user } = useAuth();
  const navigate = useNavigate();

  const [attempt, setAttempt] = useState<any>(null);
  const [questions, setQuestions] = useState<ExamQuestion[]>([]);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [visited, setVisited] = useState<Set<number>>(new Set([0]));
  const [remainingSec, setRemainingSec] = useState<number>(0);
  const [saveState, setSaveState] = useState<"Idle" | "Saving" | "Saved" | "Save Failed">("Idle");
  const [showConfirm, setShowConfirm] = useState(false);
  const [receipt, setReceipt] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const debounceRef = useRef<number | null>(null);

  useEffect(() => {
    if (!accessToken || !assessmentId) return;
    api
      .startAttempt(accessToken, Number(assessmentId))
      .then(async (att) => {
        setAttempt(att);
        setRemainingSec(att.remaining_seconds);
        const qs = await api.getAttemptQuestions(accessToken, att.attempt_id);
        setQuestions(qs);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not start assessment."));
  }, [accessToken, assessmentId]);

  useEffect(() => {
    if (!attempt || receipt) return;
    const timer = window.setInterval(() => {
      setRemainingSec((prev) => {
        if (prev <= 1) {
          window.clearInterval(timer);
          handleSubmit();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [attempt, receipt]);

  const queueKey = user && attempt ? `exam_queue_${user.id}_${attempt.attempt_id}` : null;

  const persistAnswer = async (q: ExamQuestion) => {
    if (!accessToken || !attempt) return;
    setSaveState("Saving");
    const nextRev = (q.revision || 0) + 1;
    try {
      await api.saveAnswer(accessToken, attempt.attempt_id, q.question_id, {
        answer_text: q.saved_answer_text || "",
        selected_options: q.saved_selected_options,
        is_marked_for_review: q.is_marked_for_review,
        revision: nextRev,
      });
      setQuestions((prev) =>
        prev.map((item) => (item.question_id === q.question_id ? { ...item, revision: nextRev } : item))
      );
      if (queueKey) localStorage.removeItem(queueKey);
      setSaveState("Saved");
    } catch {
      if (queueKey) localStorage.setItem(queueKey, JSON.stringify({ question_id: q.question_id, q }));
      setSaveState("Save Failed");
    }
  };

  const updateCurrentQuestion = (updater: (q: ExamQuestion) => ExamQuestion) => {
    setQuestions((prev) => {
      const updated = prev.map((item, idx) => (idx === currentIndex ? updater(item) : item));
      const target = updated[currentIndex];
      if (debounceRef.current) window.clearTimeout(debounceRef.current);
      debounceRef.current = window.setTimeout(() => {
        if (target) persistAnswer(target);
      }, 400);
      return updated;
    });
  };

  const goTo = (idx: number) => {
    if (idx < 0 || idx >= questions.length) return;
    setCurrentIndex(idx);
    setVisited((prev) => new Set(prev).add(idx));
  };

  const handleSubmit = async () => {
    if (!accessToken || !attempt) return;
    try {
      const rec = await api.submitAttempt(accessToken, attempt.attempt_id);
      if (queueKey) localStorage.removeItem(queueKey);
      setReceipt(rec);
      setShowConfirm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Submission failed.");
    }
  };

  const isAnswered = (q: ExamQuestion) =>
    Boolean((q.saved_answer_text && q.saved_answer_text.trim()) || q.saved_selected_options.length > 0);

  const formatClock = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  };

  if (error) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="bg-white border border-red-200 rounded-xl p-6 max-w-md text-center">
          <p className="text-red-700 font-medium">{error}</p>
          <button
            type="button"
            onClick={() => navigate("/student/dashboard")}
            className="mt-4 rounded-lg bg-blue-600 text-white px-4 py-2 text-sm"
          >
            Back to Dashboard
          </button>
        </div>
      </div>
    );
  }

  if (receipt) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="bg-white border border-slate-200 rounded-xl p-8 max-w-lg w-full space-y-4">
          <p className="text-xs font-semibold uppercase text-emerald-600">Submission Confirmed</p>
          <h1 className="text-xl font-bold text-slate-900">{receipt.assessment_title}</h1>
          <div className="bg-slate-50 rounded-lg p-4 text-sm space-y-1 text-slate-700">
            <p><strong>Receipt Code:</strong> {receipt.receipt_code}</p>
            <p><strong>Status:</strong> {receipt.submission_status} ({receipt.submission_reason})</p>
            <p><strong>Answered:</strong> {receipt.answered_questions} / {receipt.total_questions}</p>
            <p><strong>Submitted At:</strong> {new Date(receipt.submitted_at).toLocaleString()}</p>
          </div>
          <button
            type="button"
            onClick={() => navigate("/student/dashboard")}
            className="w-full rounded-lg bg-blue-600 hover:bg-blue-700 text-white py-2.5 text-sm font-medium"
          >
            Return to Student Dashboard
          </button>
        </div>
      </div>
    );
  }

  const currentQ = questions[currentIndex];
  const answeredCount = questions.filter(isAnswered).length;
  const reviewCount = questions.filter((q) => q.is_marked_for_review).length;

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between">
        <div>
          <h1 className="text-sm font-semibold text-slate-900">{attempt?.assessment_title || "Loading Exam..."}</h1>
          <p className="text-xs text-slate-500">Save Status: {saveState}</p>
        </div>
        <div className="flex items-center gap-4">
          <span className="font-mono text-sm font-semibold px-3 py-1 rounded bg-blue-50 text-blue-700">
            Time Left: {formatClock(remainingSec)}
          </span>
          <button
            type="button"
            onClick={() => setShowConfirm(true)}
            className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium px-4 py-1.5"
          >
            Submit Assessment
          </button>
        </div>
      </header>

      <div className="flex-1 max-w-6xl w-full mx-auto p-6 grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="lg:col-span-3 bg-white border border-slate-200 rounded-xl p-6 flex flex-col justify-between">
          {currentQ ? (
            <div className="space-y-4">
              <div className="flex justify-between items-center text-xs text-slate-500">
                <span>Question {currentIndex + 1} of {questions.length}</span>
                <span className="font-medium text-slate-700">{currentQ.marks} Marks</span>
              </div>
              <p className="text-base font-medium text-slate-900">{currentQ.statement}</p>

              {currentQ.options.length > 0 ? (
                <div className="space-y-2 pt-2">
                  {currentQ.options.map((opt) => {
                    const checked = currentQ.saved_selected_options.includes(opt.label);
                    return (
                      <label
                        key={opt.label}
                        className={`flex items-center gap-3 p-3 rounded-lg border cursor-pointer ${
                          checked ? "border-blue-500 bg-blue-50" : "border-slate-200 hover:bg-slate-50"
                        }`}
                      >
                        <input
                          type={currentQ.question_type === "multi_select" ? "checkbox" : "radio"}
                          name={`q_${currentQ.question_id}`}
                          checked={checked}
                          onChange={() =>
                            updateCurrentQuestion((q) => {
                              const next =
                                q.question_type === "multi_select"
                                  ? checked
                                    ? q.saved_selected_options.filter((l) => l !== opt.label)
                                    : [...q.saved_selected_options, opt.label]
                                  : [opt.label];
                              return { ...q, saved_selected_options: next };
                            })
                          }
                        />
                        <span className="text-sm text-slate-800">
                          <strong>{opt.label}.</strong> {opt.option_text}
                        </span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <textarea
                  rows={6}
                  value={currentQ.saved_answer_text || ""}
                  onChange={(e) => updateCurrentQuestion((q) => ({ ...q, saved_answer_text: e.target.value }))}
                  placeholder="Type your response here..."
                  className="w-full rounded-lg border border-slate-300 p-3 text-sm font-mono"
                />
              )}
            </div>
          ) : (
            <p className="text-sm text-slate-500">Loading questions...</p>
          )}

          {currentQ && (
            <div className="pt-6 mt-6 border-t border-slate-100 flex flex-wrap justify-between gap-2">
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => updateCurrentQuestion((q) => ({ ...q, is_marked_for_review: !q.is_marked_for_review }))}
                  className="rounded-lg border border-amber-300 bg-amber-50 text-amber-800 text-xs font-medium px-3 py-2"
                >
                  {currentQ.is_marked_for_review ? "Unmark Review" : "Mark for Review"}
                </button>
                <button
                  type="button"
                  onClick={() => updateCurrentQuestion((q) => ({ ...q, saved_answer_text: "", saved_selected_options: [] }))}
                  className="rounded-lg border border-slate-300 text-slate-700 text-xs font-medium px-3 py-2"
                >
                  Clear Answer
                </button>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={currentIndex === 0}
                  onClick={() => goTo(currentIndex - 1)}
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={currentIndex === questions.length - 1}
                  onClick={() => goTo(currentIndex + 1)}
                  className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>

        <aside className="bg-white border border-slate-200 rounded-xl p-4 h-fit">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Question Palette</h2>
          <div className="grid grid-cols-5 gap-2">
            {questions.map((q, idx) => {
              const ans = isAnswered(q);
              const rev = q.is_marked_for_review;
              const vis = visited.has(idx);
              const cls =
                ans && rev
                  ? "bg-purple-600 text-white"
                  : rev
                  ? "bg-amber-400 text-slate-900"
                  : ans
                  ? "bg-emerald-600 text-white"
                  : vis
                  ? "bg-red-100 text-red-700 border border-red-300"
                  : "bg-slate-100 text-slate-600";
              return (
                <button
                  key={q.question_id}
                  type="button"
                  onClick={() => goTo(idx)}
                  className={`h-9 rounded-md text-xs font-semibold ${cls} ${idx === currentIndex ? "ring-2 ring-blue-600" : ""}`}
                >
                  {idx + 1}
                </button>
              );
            })}
          </div>
          <div className="mt-4 text-xs text-slate-500 space-y-1">
            <p>Answered: {answeredCount}</p>
            <p>Unanswered: {questions.length - answeredCount}</p>
            <p>Marked for Review: {reviewCount}</p>
          </div>
        </aside>
      </div>

      {showConfirm && (
        <div className="fixed inset-0 bg-slate-900/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-xl max-w-md w-full p-6 space-y-4">
            <h2 className="text-lg font-semibold text-slate-900">Confirm Assessment Submission</h2>
            <p className="text-sm text-slate-600">
              Total Questions: <strong>{questions.length}</strong> &middot; Answered:{" "}
              <strong>{answeredCount}</strong> &middot; Unanswered:{" "}
              <strong>{questions.length - answeredCount}</strong> &middot; Marked for Review:{" "}
              <strong>{reviewCount}</strong>
            </p>
            {saveState === "Save Failed" && (
              <p className="text-xs text-red-700 bg-red-50 rounded p-2">
                Warning: Some unsynchronized answers failed to save due to network issues.
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowConfirm(false)}
                className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSubmit}
                className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm font-medium"
              >
                Confirm Submit
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
