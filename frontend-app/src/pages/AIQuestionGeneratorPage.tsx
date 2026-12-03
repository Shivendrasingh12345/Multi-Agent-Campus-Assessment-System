import React, { useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

const STEPS = ["Request Received", "Generating", "Validating", "Faculty Review", "Completed"];

export const AIQuestionGeneratorPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [courseId, setCourseId] = useState(1);
  const [subject, setSubject] = useState("Computer Science");
  const [topic, setTopic] = useState("Transactions & Concurrency");
  const [syllabus, setSyllabus] = useState(
    "ACID properties, serializability, two-phase locking, deadlock detection, and isolation levels."
  );
  const [questionType, setQuestionType] = useState("mcq");
  const [difficulty, setDifficulty] = useState("medium");
  const [bloomLevel, setBloomLevel] = useState("apply");
  const [numQuestions, setNumQuestions] = useState(2);
  const [marks, setMarks] = useState(5);
  const [job, setJob] = useState<any>(null);
  const [generated, setGenerated] = useState<any[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setMsg(null);
    try {
      const resp = await api.generateAIQuestions(accessToken, {
        course_id: Number(courseId),
        subject,
        topic,
        syllabus_content: syllabus,
        question_type: questionType,
        difficulty,
        bloom_level: bloomLevel,
        num_questions: Number(numQuestions),
        marks_per_question: Number(marks),
      });
      setJob(resp);
      const items = await api.getAIJobResults(accessToken, resp.job_id);
      setGenerated(items);
      setMsg(`LangGraph workflow paused at Faculty Review (${items.length} draft question(s) ready).`);
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Generation failed.");
    }
  };

  const activeStep =
    !job ? 0 : job.status === "COMPLETED" ? 4 : job.status === "WAITING_FOR_REVIEW" ? 3 : 1;

  return (
    <AppLayout title="AI Question Generator (LangGraph)">
      <div className="space-y-6">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-xs font-semibold uppercase text-slate-500 mb-2">Workflow Progress</p>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {STEPS.map((step, i) => (
              <span
                key={step}
                className={`px-3 py-1 rounded-full font-medium ${
                  i <= activeStep ? "bg-blue-600 text-white" : "bg-slate-100 text-slate-500"
                }`}
              >
                {step}
              </span>
            ))}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <h2 className="text-base font-semibold text-slate-900 mb-4">Generation Parameters</h2>
          {msg && <p className="mb-3 text-xs text-blue-700 bg-blue-50 rounded p-2">{msg}</p>}
          <form onSubmit={handleGenerate} className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input type="number" min={1} value={courseId} onChange={(e) => setCourseId(Number(e.target.value))} placeholder="Course ID" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Topic" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <select value={questionType} onChange={(e) => setQuestionType(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="mcq">Multiple Choice</option>
              <option value="multi_select">Multiple Select</option>
              <option value="true_false">True / False</option>
              <option value="numerical">Numerical</option>
              <option value="short_answer">Short Answer</option>
              <option value="long_answer">Long Answer</option>
              <option value="coding">Coding</option>
            </select>
            <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
            <select value={bloomLevel} onChange={(e) => setBloomLevel(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="remember">Remember</option>
              <option value="understand">Understand</option>
              <option value="apply">Apply</option>
              <option value="analyze">Analyze</option>
              <option value="evaluate">Evaluate</option>
              <option value="create">Create</option>
            </select>
            <input type="number" min={1} max={10} value={numQuestions} onChange={(e) => setNumQuestions(Number(e.target.value))} placeholder="# Questions" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <input type="number" min={1} value={marks} onChange={(e) => setMarks(Number(e.target.value))} placeholder="Marks / Q" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <button type="submit" className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium px-4 py-2">
              Generate Questions
            </button>
            <textarea rows={2} value={syllabus} onChange={(e) => setSyllabus(e.target.value)} className="md:col-span-3 rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Paste syllabus content..." />
          </form>
        </div>

        {generated.length > 0 && (
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-slate-900">Faculty Review Queue</h2>
            {generated.map((q) => (
              <div key={q.id} className="border border-slate-200 rounded-lg p-4 flex flex-col gap-2">
                <div className="flex justify-between items-start gap-2">
                  <p className="text-sm font-medium text-slate-900">{q.statement}</p>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700">{q.review_status}</span>
                </div>
                <p className="text-xs text-slate-500">
                  Validation: <strong>{q.validation?.overall_status}</strong> ({q.validation?.quality_score}/100) &middot; Bloom: {q.bloom_level} &middot; {q.max_marks} marks
                </p>
                {q.review_status === "PENDING" && (
                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={async () => {
                        if (!accessToken || !job) return;
                        await api.approveAIQuestion(accessToken, q.id);
                        setGenerated(await api.getAIJobResults(accessToken, job.job_id));
                      }}
                      className="rounded bg-emerald-600 text-white text-xs px-3 py-1.5"
                    >
                      Approve &amp; Add to Bank
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        if (!accessToken || !job) return;
                        await api.rejectAIQuestion(accessToken, q.id);
                        setGenerated(await api.getAIJobResults(accessToken, job.job_id));
                      }}
                      className="rounded border border-red-300 text-red-700 text-xs px-3 py-1.5"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppLayout>
  );
};
