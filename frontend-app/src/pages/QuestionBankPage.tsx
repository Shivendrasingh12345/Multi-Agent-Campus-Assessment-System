import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const QuestionBankPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [questions, setQuestions] = useState<any[]>([]);
  const [difficultyFilter, setDifficultyFilter] = useState("");
  const [search, setSearch] = useState("");
  const [statement, setStatement] = useState("");
  const [courseId, setCourseId] = useState(1);
  const [topic, setTopic] = useState("Core Concepts");
  const [maxMarks, setMaxMarks] = useState(5);
  const [msg, setMsg] = useState<string | null>(null);

  const loadQuestions = () => {
    if (!accessToken) return;
    const params = new URLSearchParams();
    if (difficultyFilter) params.set("difficulty", difficultyFilter);
    if (search) params.set("q", search);
    api.listQuestions(accessToken, params.toString()).then(setQuestions).catch(() => {});
  };

  useEffect(() => {
    loadQuestions();
  }, [accessToken, difficultyFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setMsg(null);
    try {
      await api.createQuestion(accessToken, {
        course_id: Number(courseId),
        statement,
        question_type: "short_answer",
        max_marks: Number(maxMarks),
        difficulty: "medium",
        topic,
        tags: [],
      });
      setStatement("");
      setMsg("Question added to bank.");
      loadQuestions();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Failed to create question.");
    }
  };

  return (
    <AppLayout title="Question Bank Management">
      <div className="space-y-6">
        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="flex flex-wrap justify-between items-center gap-3 mb-4">
            <h2 className="text-base font-semibold text-slate-900">Add Question</h2>
            <a
              href="/api/v1/questions/template"
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Download CSV Import Template
            </a>
          </div>
          {msg && <p className="text-xs text-blue-700 bg-blue-50 rounded p-2 mb-3">{msg}</p>}
          <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              type="number"
              min={1}
              value={courseId}
              onChange={(e) => setCourseId(Number(e.target.value))}
              placeholder="Course ID"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Topic"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="number"
              min={1}
              value={maxMarks}
              onChange={(e) => setMaxMarks(Number(e.target.value))}
              placeholder="Marks"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button type="submit" className="rounded-lg bg-blue-600 text-white text-sm font-medium px-4 py-2">
              Save Question
            </button>
            <textarea
              required
              minLength={5}
              value={statement}
              onChange={(e) => setStatement(e.target.value)}
              placeholder="Enter question statement..."
              className="md:col-span-4 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              rows={2}
            />
          </form>
        </div>

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          <div className="flex flex-wrap gap-3 justify-between items-center mb-4">
            <h2 className="text-base font-semibold text-slate-900">Reusable Questions ({questions.length})</h2>
            <div className="flex gap-2">
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search statement..."
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              />
              <select
                value={difficultyFilter}
                onChange={(e) => setDifficultyFilter(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              >
                <option value="">All Difficulties</option>
                <option value="easy">Easy</option>
                <option value="medium">Medium</option>
                <option value="hard">Hard</option>
              </select>
              <button
                type="button"
                onClick={loadQuestions}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              >
                Filter
              </button>
            </div>
          </div>

          {questions.length === 0 ? (
            <p className="text-sm text-slate-500">No questions match your filters.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {questions.map((q) => (
                <li key={q.id} className="py-3 flex justify-between items-start gap-4">
                  <div>
                    <p className="text-sm font-medium text-slate-900">{q.statement}</p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Type: {q.question_type} &middot; Topic: {q.topic} &middot; Difficulty: {q.difficulty} &middot;{" "}
                      {q.max_marks} marks &middot; v{q.version}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      if (!accessToken) return;
                      await api.archiveQuestion(accessToken, q.id);
                      loadQuestions();
                    }}
                    className="text-xs text-red-600 hover:underline"
                  >
                    Archive
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </AppLayout>
  );
};
