import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api, FacultyDashboardData } from "../services/api";

export const FacultyDashboardPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [data, setData] = useState<FacultyDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formMsg, setFormMsg] = useState<string | null>(null);
  const [courseId, setCourseId] = useState<number>(0);
  const [title, setTitle] = useState("");
  const [assessmentType, setAssessmentType] = useState("assignment");
  const [maxScore, setMaxScore] = useState(100);
  const [dueDate, setDueDate] = useState("2026-12-20T17:00");

  const loadData = () => {
    if (!accessToken) return;
    setLoading(true);
    api
      .facultyDashboard(accessToken)
      .then((res) => {
        setData(res);
        if (res.assigned_courses.length > 0 && courseId === 0) {
          setCourseId(res.assigned_courses[0].id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load faculty dashboard"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, [accessToken]);

  const handleCreateAssessment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !courseId) return;
    setFormMsg(null);
    try {
      await api.createAssessment(accessToken, {
        course_id: courseId,
        title,
        assessment_type: assessmentType,
        max_score: Number(maxScore),
        due_date: new Date(dueDate).toISOString(),
      });
      setTitle("");
      setFormMsg("Assessment created successfully.");
      loadData();
    } catch (err) {
      setFormMsg(err instanceof Error ? err.message : "Failed to create assessment.");
    }
  };

  return (
    <AppLayout title="Faculty Dashboard">
      {loading && <p className="text-sm text-slate-500">Loading faculty workspace...</p>}
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-sm text-red-700">{error}</div>
      )}
      {data && (
        <div className="space-y-6">
          <section className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="text-xl font-semibold text-slate-900">{data.welcome_message}</h2>
            <p className="text-sm text-slate-500 mt-1">
              {data.faculty_info.designation} &middot; {data.faculty_info.department} &middot; Employee ID:{" "}
              {data.faculty_info.employee_code}
            </p>
          </section>

          <section className="grid grid-cols-1 sm:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Assigned Courses</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{data.assigned_courses.length}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Enrolled Students</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{data.total_enrolled_students}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Active Assessments</p>
              <p className="text-2xl font-bold text-blue-600 mt-1">{data.active_assessments.length}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Pending Evaluations</p>
              <p className="text-2xl font-bold text-amber-600 mt-1">{data.pending_evaluations}</p>
            </div>
          </section>

          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-3">Assigned Courses</h3>
              {data.assigned_courses.length === 0 ? (
                <p className="text-sm text-slate-500">No assigned courses.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.assigned_courses.map((c) => (
                    <li key={c.id} className="py-3 flex justify-between items-center">
                      <div>
                        <p className="text-sm font-medium text-slate-900">
                          {c.code} &mdash; {c.title}
                        </p>
                        <p className="text-xs text-slate-500">
                          {c.department} &middot; {c.semester}
                        </p>
                      </div>
                      <span className="text-xs font-medium bg-blue-50 text-blue-700 px-2 py-1 rounded">
                        {c.enrolled_count} students
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-3">Create Assessment</h3>
              {formMsg && <p className="text-xs text-blue-700 bg-blue-50 rounded p-2 mb-3">{formMsg}</p>}
              <form onSubmit={handleCreateAssessment} className="space-y-3">
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Assigned Course</label>
                  <select
                    value={courseId}
                    onChange={(e) => setCourseId(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    {data.assigned_courses.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.code} — {c.title}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Title</label>
                  <input
                    required
                    minLength={3}
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="e.g., Unit 3 System Architecture Quiz"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Type</label>
                    <select
                      value={assessmentType}
                      onChange={(e) => setAssessmentType(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    >
                      <option value="assignment">Assignment</option>
                      <option value="quiz">Quiz</option>
                      <option value="exam">Exam</option>
                      <option value="lab">Lab</option>
                      <option value="project">Project</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-slate-600 mb-1">Max Score</label>
                    <input
                      type="number"
                      min={1}
                      max={1000}
                      value={maxScore}
                      onChange={(e) => setMaxScore(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Due Date</label>
                  <input
                    type="datetime-local"
                    value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium py-2"
                >
                  Create Assessment
                </button>
              </form>
            </div>
          </section>

          <section className="bg-white border border-slate-200 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-slate-800 mb-3">Recent Activity</h3>
            {data.recent_activity.length === 0 ? (
              <p className="text-sm text-slate-500">No recent activity.</p>
            ) : (
              <ul className="space-y-2">
                {data.recent_activity.map((act, idx) => (
                  <li key={idx} className="text-sm text-slate-700 flex justify-between border-b border-slate-100 pb-2">
                    <span>
                      <strong className="font-medium text-slate-900">{act.title}</strong> &mdash; {act.detail}
                    </span>
                    <span className="text-xs text-slate-400">{new Date(act.timestamp).toLocaleDateString()}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </AppLayout>
  );
};
