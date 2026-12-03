import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api, StudentDashboardData } from "../services/api";

export const StudentDashboardPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [data, setData] = useState<StudentDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    setLoading(true);
    api
      .studentDashboard(accessToken)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load dashboard"))
      .finally(() => setLoading(false));
  }, [accessToken]);

  return (
    <AppLayout title="Student Dashboard">
      {loading && <p className="text-sm text-slate-500">Loading your academic dashboard...</p>}
      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 p-4 text-sm text-red-700">{error}</div>
      )}
      {data && (
        <div className="space-y-6">
          <section className="bg-white border border-slate-200 rounded-xl p-5">
            <h2 className="text-xl font-semibold text-slate-900">{data.welcome_message}</h2>
            <p className="text-sm text-slate-500 mt-1">
              Roll No: {data.student_info.roll_number} &middot; {data.student_info.department} &middot; Semester{" "}
              {data.student_info.semester} &middot; CGPA: {data.student_info.cgpa} &middot; Attendance:{" "}
              {data.student_info.attendance_rate}%
            </p>
          </section>

          <section className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Enrolled Courses</p>
              <p className="text-2xl font-bold text-slate-900 mt-1">{data.enrolled_courses.length}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Upcoming Assessments</p>
              <p className="text-2xl font-bold text-blue-600 mt-1">{data.assessment_status.upcoming}</p>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <p className="text-xs font-medium text-slate-500 uppercase">Completed Assessments</p>
              <p className="text-2xl font-bold text-emerald-600 mt-1">{data.assessment_status.completed}</p>
            </div>
          </section>

          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-3">Enrolled Courses</h3>
              {data.enrolled_courses.length === 0 ? (
                <p className="text-sm text-slate-500">No enrolled courses yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.enrolled_courses.map((c) => (
                    <li key={c.id} className="py-3 flex justify-between items-center">
                      <div>
                        <p className="text-sm font-medium text-slate-900">
                          {c.code} &mdash; {c.title}
                        </p>
                        <p className="text-xs text-slate-500">
                          {c.faculty_name || "Faculty TBA"} &middot; {c.semester}
                        </p>
                      </div>
                      <span className="text-xs font-medium text-slate-600 bg-slate-100 px-2 py-1 rounded">
                        {c.credits} cr
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-slate-800 mb-3">Upcoming &amp; Completed Assessments</h3>
              {[...data.upcoming_assessments, ...data.completed_assessments].length === 0 ? (
                <p className="text-sm text-slate-500">No assessments scheduled.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {[...data.upcoming_assessments, ...data.completed_assessments].map((a) => (
                    <li key={a.id} className="py-3 flex justify-between items-center gap-3">
                      <div>
                        <p className="text-sm font-medium text-slate-900">{a.title}</p>
                        <p className="text-xs text-slate-500">
                          {a.course_code} &middot; Max {a.max_score} pts &middot; Due{" "}
                          {new Date(a.due_date).toLocaleDateString()}
                        </p>
                      </div>
                      <span
                        className={`text-xs font-medium px-2 py-0.5 rounded-full capitalize ${
                          a.status === "completed"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-blue-50 text-blue-700"
                        }`}
                      >
                        {a.status}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </section>

          <section className="bg-white border border-slate-200 rounded-xl p-5">
            <h3 className="text-sm font-semibold text-slate-800 mb-3">Recent Academic Activity</h3>
            {data.recent_activity.length === 0 ? (
              <p className="text-sm text-slate-500">No recent academic activity.</p>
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
