import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const SubmissionsPage: React.FC = () => {
  const { assessmentId } = useParams();
  const { accessToken } = useAuth();
  const [rows, setRows] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken || !assessmentId) return;
    api
      .listSubmissions(accessToken, Number(assessmentId))
      .then(setRows)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load submissions"));
  }, [accessToken, assessmentId]);

  return (
    <AppLayout title={`Assessment #${assessmentId} Submissions`}>
      <div className="bg-white border border-slate-200 rounded-xl p-5">
        <div className="flex justify-between items-center mb-4">
          <h2 className="text-base font-semibold text-slate-900">Student Submissions ({rows.length})</h2>
          <a
            href={`/api/v1/assessments/${assessmentId}/submissions/export`}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Export CSV
          </a>
        </div>
        {error && <p className="text-sm text-red-600 mb-3">{error}</p>}
        {rows.length === 0 ? (
          <p className="text-sm text-slate-500">No submissions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-2">Receipt</th>
                  <th className="py-2">Student</th>
                  <th className="py-2">Answered</th>
                  <th className="py-2">Method</th>
                  <th className="py-2">Submitted</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.submission_id}>
                    <td className="py-2 font-mono text-xs">{r.receipt_code}</td>
                    <td className="py-2">{r.student_name} ({r.roll_number})</td>
                    <td className="py-2">{r.answered_questions}/{r.total_questions}</td>
                    <td className="py-2">{r.submission_method}</td>
                    <td className="py-2 text-xs text-slate-500">{new Date(r.submitted_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppLayout>
  );
};
