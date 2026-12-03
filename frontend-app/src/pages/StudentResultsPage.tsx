import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const StudentResultsPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [results, setResults] = useState<any[]>([]);
  const [selectedFeedback, setSelectedFeedback] = useState<any[]>([]);

  useEffect(() => {
    if (!accessToken) return;
    api.listStudentResults(accessToken).then(setResults).catch(() => {});
  }, [accessToken]);

  return (
    <AppLayout title="My Published Results & Feedback">
      <div className="space-y-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="text-base font-semibold text-slate-900 mb-3">Published Assessment Results</h2>
          {results.length === 0 ? (
            <p className="text-sm text-slate-500">No published results available yet. Provisional AI evaluations remain hidden until faculty approval and release.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {results.map((r) => (
                <li key={r.assessment_id} className="py-3 flex justify-between items-center">
                  <div>
                    <p className="text-sm font-medium text-slate-900">Assessment #{r.assessment_id}</p>
                    <p className="text-xs text-slate-500">
                      Score: <strong>{r.awarded_marks} / {r.max_marks}</strong> ({r.questions_graded} questions)
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      if (!accessToken) return;
                      setSelectedFeedback(await api.getStudentFeedback(accessToken, r.assessment_id));
                    }}
                    className="rounded-lg border border-blue-300 text-blue-700 text-xs font-medium px-3 py-1.5"
                  >
                    View Approved Feedback
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {selectedFeedback.length > 0 && (
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-800">Approved Personalized Feedback</h3>
            {selectedFeedback.map((fb) => (
              <div key={fb.question_id} className="border border-slate-200 rounded-lg p-4 text-sm space-y-1">
                <p className="font-medium text-slate-900">{fb.summary}</p>
                <p className="text-xs text-emerald-700">Strengths: {(fb.strengths || []).join(" ")}</p>
                <p className="text-xs text-amber-700">Improvements: {(fb.improvements || []).join(" ")}</p>
                <p className="text-xs text-slate-600">Next Steps: {(fb.next_steps || []).join(" ")}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </AppLayout>
  );
};
