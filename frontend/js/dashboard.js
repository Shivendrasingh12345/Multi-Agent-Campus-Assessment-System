let domainChart = null;
let radarChart = null;

async function loadDashboard() {
  try {
    let latest;
    try {
      latest = await apiRequest("/api/assessment/latest");
    } catch {
      latest = await apiRequest("/api/assessment/run", { method: "POST", body: JSON.stringify({ use_latest_saved: true }) });
    }
    renderDashboard(latest);

    const histResp = await apiRequest("/api/assessment/history?limit=10");
    renderHistory(histResp.history || []);
  } catch (err) {
    showAlert("dashAlert", `Failed to load dashboard: ${err.message}`, "error");
  }
}

function renderDashboard(report) {
  document.getElementById("overallScore").textContent = `${report.overall_score}/100`;
  const badge = document.getElementById("statusBadge");
  badge.textContent = report.classification;
  badge.className = badgeClass(report.classification);
  document.getElementById("campusMeta").textContent = `${report.campus_name} • ${report.department} (${report.academic_year})`;
  document.getElementById("formulaText").textContent = report.scoring_formula;

  const scores = report.domain_scores;
  const map = {
    academic: "scoreAcademic",
    faculty: "scoreFaculty",
    infrastructure: "scoreInfra",
    student_satisfaction: "scoreStudent",
    placement: "scorePlacement",
  };
  Object.entries(map).forEach(([k, id]) => {
    const el = document.getElementById(id);
    if (el) el.textContent = `${scores[k] ?? "--"}`;
  });

  const labels = ["Academic (25%)", "Faculty (20%)", "Infrastructure (20%)", "Student (15%)", "Placement (20%)"];
  const values = [scores.academic, scores.faculty, scores.infrastructure, scores.student_satisfaction, scores.placement];

  const barCtx = document.getElementById("domainBarChart");
  if (barCtx && window.Chart) {
    if (domainChart) domainChart.destroy();
    domainChart = new Chart(barCtx, {
      type: "bar",
      data: {
        labels,
        datasets: [{ label: "Domain Score (0-100)", data: values, backgroundColor: ["#6366f1", "#10b981", "#f59e0b", "#ec4899", "#3b82f6"], borderRadius: 6 }],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, max: 100 } } },
    });
  }

  const radCtx = document.getElementById("domainRadarChart");
  if (radCtx && window.Chart) {
    if (radarChart) radarChart.destroy();
    radarChart = new Chart(radCtx, {
      type: "radar",
      data: {
        labels,
        datasets: [{ label: "Campus Profile", data: values, backgroundColor: "rgba(99,102,241,0.25)", borderColor: "#6366f1", pointBackgroundColor: "#10b981" }],
      },
      options: { responsive: true, maintainAspectRatio: false, scales: { r: { beginAtZero: true, max: 100 } } },
    });
  }
}

function renderHistory(history) {
  const tbody = document.getElementById("historyBody");
  if (!tbody) return;
  if (!history.length) {
    tbody.innerHTML = '<tr><td colspan="5">No assessment runs recorded yet.</td></tr>';
    return;
  }
  tbody.innerHTML = history.map((h) => `
    <tr>
      <td>#${h.id}</td>
      <td>${h.campus_name} (${h.department})</td>
      <td><strong>${h.overall_score}</strong></td>
      <td><span class="${badgeClass(h.classification)}">${h.classification}</span></td>
      <td>${new Date(h.created_at).toLocaleString()}</td>
    </tr>
  `).join("");
}

document.addEventListener("DOMContentLoaded", () => {
  const runBtn = document.getElementById("quickRunBtn");
  if (runBtn) {
    runBtn.addEventListener("click", async () => {
      try {
        const res = await apiRequest("/api/assessment/run", { method: "POST", body: JSON.stringify({ use_latest_saved: true }) });
        renderDashboard(res);
        const histResp = await apiRequest("/api/assessment/history?limit=10");
        renderHistory(histResp.history || []);
        showAlert("dashAlert", `Assessment #${res.assessment_id} completed: ${res.overall_score}/100 (${res.classification})`, "success");
      } catch (err) {
        showAlert("dashAlert", err.message, "error");
      }
    });
  }
  loadDashboard();
});
