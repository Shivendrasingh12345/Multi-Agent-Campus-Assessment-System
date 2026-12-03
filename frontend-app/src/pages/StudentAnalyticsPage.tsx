import React, { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const StudentAnalyticsPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [overview, setOverview] = useState<any>(null);
  const [series, setSeries] = useState<any[]>([]);
  const [competencies, setCompetencies] = useState<any[]>([]);
  const [gaps, setGaps] = useState<any[]>([]);
  const [reportMsg, setReportMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    api.studentAnalyticsOverview(accessToken).then(setOverview).catch(() => {});
    api.studentAnalyticsPerformance(accessToken).then((r) => setSeries(r.series || [])).catch(() => {});
    api.studentAnalyticsCompetencies(accessToken).then((r) => setCompetencies(r.competencies || [])).catch(() => {});
    api.studentAnalyticsSkillGaps(accessToken).then((r) => setGaps(r.skill_gaps || [])).catch(() => {});
  }, [accessToken]);

  const handleDownloadPdf = async () => {
    if (!accessToken) return;
    const job = await api.generateReport(accessToken, "student_performance");
    setReportMsg(`Report ${job.report_id.slice(0, 8)} ready.`);
    window.open(`/api/v1/reports/${job.report_id}/download`, "_blank");
  };

  return (
    <AppLayout title="Performance Analytics & Skill Gaps">
      <div className="space-y-6">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <p className="text-sm text-slate-600">
            Official analytics computed exclusively from faculty-approved, published assessments.
          </p>
          <button
            type="button"
            onClick={handleDownloadPdf}
            className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium px-4 py-2"
          >
            Download PDF Performance Report
          </button>
        </div>
        {reportMsg && <p className="text-xs text-blue-700 bg-blue-50 rounded p-2">{reportMsg}</p>}

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs uppercase text-slate-500">Evaluated Assessments</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{overview?.assessments_evaluated ?? 0}</p>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs uppercase text-slate-500">Average Score</p>
            <p className="text-2xl font-bold text-blue-600 mt-1">
              {overview?.average_percentage != null ? `${overview.average_percentage}%` : "N/A"}
            </p>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs uppercase text-slate-500">Pass Percentage</p>
            <p className="text-2xl font-bold text-emerald-600 mt-1">
              {overview?.pass_percentage != null ? `${overview.pass_percentage}%` : "N/A"}
            </p>
          </div>
          <div className="bg-white border border-slate-200 rounded-xl p-4">
            <p className="text-xs uppercase text-slate-500">Identified Skill Gaps</p>
            <p className="text-2xl font-bold text-amber-600 mt-1">
              {gaps.filter((g) => g.gap_value > 0).length}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-800 mb-3">Assessment Performance Trend</h2>
            {series.length === 0 ? (
              <p className="text-sm text-slate-500">Insufficient published assessment history for trend chart.</p>
            ) : (
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="assessment_title" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Line type="monotone" dataKey="percentage" stroke="#2563eb" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="text-sm font-semibold text-slate-800 mb-3">Competency Scores vs. Target</h2>
            {competencies.length === 0 ? (
              <p className="text-sm text-slate-500">No competencies mapped for your enrolled courses yet.</p>
            ) : (
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={competencies.filter((c) => c.calculated_score != null)}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="competency_name" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Bar dataKey="calculated_score" fill="#2563eb" name="Current %" />
                    <Bar dataKey="target_score" fill="#cbd5e1" name="Target %" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-slate-800 mb-3">Competency &amp; Skill Gap Table (Accessible View)</h2>
          {gaps.length === 0 ? (
            <p className="text-sm text-slate-500">No skill gaps recorded.</p>
          ) : (
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-2">Competency</th>
                  <th className="py-2">Score</th>
                  <th className="py-2">Target</th>
                  <th className="py-2">Gap</th>
                  <th className="py-2">Priority</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {gaps.map((g) => (
                  <tr key={g.competency_id}>
                    <td className="py-2 font-medium text-slate-900">{g.competency_name}</td>
                    <td className="py-2">{g.current_score != null ? `${g.current_score}%` : "Insufficient Evidence"}</td>
                    <td className="py-2">{g.target_score}%</td>
                    <td className="py-2">{g.gap_value}%</td>
                    <td className="py-2">{g.priority}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppLayout>
  );
};
