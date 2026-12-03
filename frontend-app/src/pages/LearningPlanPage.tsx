import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const LearningPlanPage: React.FC = () => {
  const { accessToken } = useAuth();
  const [plan, setPlan] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadPlan = () => {
    if (!accessToken) return;
    api.getMyLearningPlan(accessToken).then(setPlan).catch(() => {});
  };

  useEffect(() => {
    loadPlan();
  }, [accessToken]);

  const handleRefreshPlan = async () => {
    if (!accessToken) return;
    await api.generateRecommendations(accessToken, {});
    setMsg("Learning plan refreshed from your latest verified skill gaps.");
    loadPlan();
  };

  return (
    <AppLayout title="Personalized Learning Plan">
      <div className="space-y-5">
        <div className="bg-white border border-slate-200 rounded-xl p-5 flex flex-wrap justify-between items-center gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Learning Progress: {plan?.progress_pct ?? 0}%</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Self-reported activity completion is tracked separately; competency scores update only after new approved assessments.
            </p>
          </div>
          <button
            type="button"
            onClick={handleRefreshPlan}
            className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium px-4 py-2"
          >
            Refresh Learning Plan
          </button>
        </div>

        {msg && <p className="text-xs text-blue-700 bg-blue-50 rounded p-2">{msg}</p>}

        <div className="bg-white border border-slate-200 rounded-xl p-5">
          {!plan?.items?.length ? (
            <p className="text-sm text-slate-500">No active learning items yet. Click Refresh Learning Plan after published assessments.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {plan.items.map((item: any) => (
                <li key={item.id} className="py-3 flex justify-between items-center gap-3">
                  <label className="flex items-center gap-3 text-sm cursor-pointer">
                    <input
                      type="checkbox"
                      checked={item.is_completed}
                      onChange={async () => {
                        if (!accessToken) return;
                        await api.updatePlanItem(accessToken, item.id, !item.is_completed);
                        loadPlan();
                      }}
                    />
                    <span className={item.is_completed ? "line-through text-slate-400" : "text-slate-900"}>
                      {item.title}
                    </span>
                  </label>
                  <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700">{item.priority}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </AppLayout>
  );
};
