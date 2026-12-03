async function populateSampleData() {
  try {
    const sample = await apiRequest("/api/campus-data/sample");
    document.getElementById("campus_name").value = sample.campus_name;
    document.getElementById("department").value = sample.department;
    document.getElementById("academic_year").value = sample.academic_year;

    document.getElementById("pass_percentage").value = sample.academic.pass_percentage;
    document.getElementById("average_cgpa").value = sample.academic.average_cgpa;
    document.getElementById("distinction_percentage").value = sample.academic.distinction_percentage;
    document.getElementById("attendance_rate").value = sample.academic.attendance_rate;
    document.getElementById("research_publications").value = sample.academic.research_publications;

    document.getElementById("phd_percentage").value = sample.faculty.phd_percentage;
    document.getElementById("avg_experience_years").value = sample.faculty.avg_experience_years;
    document.getElementById("student_feedback_score").value = sample.faculty.student_feedback_score;
    document.getElementById("student_faculty_ratio").value = sample.faculty.student_faculty_ratio;
    document.getElementById("fdp_participation_rate").value = sample.faculty.fdp_participation_rate;

    document.getElementById("classroom_quality").value = sample.infrastructure.classroom_quality;
    document.getElementById("lab_modernization").value = sample.infrastructure.lab_modernization;
    document.getElementById("library_resources").value = sample.infrastructure.library_resources;
    document.getElementById("wifi_reliability").value = sample.infrastructure.wifi_reliability;
    document.getElementById("maintenance_score").value = sample.infrastructure.maintenance_score;

    document.getElementById("overall_satisfaction").value = sample.student_satisfaction.overall_satisfaction;
    document.getElementById("extracurricular_score").value = sample.student_satisfaction.extracurricular_score;
    document.getElementById("support_services_score").value = sample.student_satisfaction.support_services_score;
    document.getElementById("grievance_resolution_rate").value = sample.student_satisfaction.grievance_resolution_rate;
    document.getElementById("common_complaints").value = (sample.student_satisfaction.common_complaints || []).join("\n");

    document.getElementById("placement_percentage").value = sample.placement.placement_percentage;
    document.getElementById("average_package_lpa").value = sample.placement.average_package_lpa;
    document.getElementById("highest_package_lpa").value = sample.placement.highest_package_lpa;
    document.getElementById("internship_rate").value = sample.placement.internship_rate;
    document.getElementById("recruiter_count").value = sample.placement.recruiter_count;
    showAlert("formAlert", "Sample campus data loaded. Click 'Submit & Run Multi-Agent Assessment' to evaluate.", "success");
  } catch (err) {
    showAlert("formAlert", err.message, "error");
  }
}

function collectPayload() {
  const complaints = document.getElementById("common_complaints").value
    .split("\n").map((s) => s.trim()).filter(Boolean);
  return {
    campus_name: document.getElementById("campus_name").value.trim(),
    department: document.getElementById("department").value.trim(),
    academic_year: document.getElementById("academic_year").value.trim(),
    academic: {
      pass_percentage: Number(document.getElementById("pass_percentage").value),
      average_cgpa: Number(document.getElementById("average_cgpa").value),
      distinction_percentage: Number(document.getElementById("distinction_percentage").value),
      attendance_rate: Number(document.getElementById("attendance_rate").value),
      research_publications: Number(document.getElementById("research_publications").value),
    },
    faculty: {
      phd_percentage: Number(document.getElementById("phd_percentage").value),
      avg_experience_years: Number(document.getElementById("avg_experience_years").value),
      student_feedback_score: Number(document.getElementById("student_feedback_score").value),
      student_faculty_ratio: Number(document.getElementById("student_faculty_ratio").value),
      fdp_participation_rate: Number(document.getElementById("fdp_participation_rate").value),
    },
    infrastructure: {
      classroom_quality: Number(document.getElementById("classroom_quality").value),
      lab_modernization: Number(document.getElementById("lab_modernization").value),
      library_resources: Number(document.getElementById("library_resources").value),
      wifi_reliability: Number(document.getElementById("wifi_reliability").value),
      maintenance_score: Number(document.getElementById("maintenance_score").value),
    },
    student_satisfaction: {
      overall_satisfaction: Number(document.getElementById("overall_satisfaction").value),
      extracurricular_score: Number(document.getElementById("extracurricular_score").value),
      support_services_score: Number(document.getElementById("support_services_score").value),
      grievance_resolution_rate: Number(document.getElementById("grievance_resolution_rate").value),
      common_complaints: complaints,
    },
    placement: {
      placement_percentage: Number(document.getElementById("placement_percentage").value),
      average_package_lpa: Number(document.getElementById("average_package_lpa").value),
      highest_package_lpa: Number(document.getElementById("highest_package_lpa").value),
      internship_rate: Number(document.getElementById("internship_rate").value),
      recruiter_count: Number(document.getElementById("recruiter_count").value),
    },
  };
}

document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("campusForm");
  if (form) {
    document.getElementById("loadSampleBtn")?.addEventListener("click", populateSampleData);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const payload = collectPayload();
        const report = await apiRequest("/api/assessment/run", {
          method: "POST",
          body: JSON.stringify({ campus_data: payload, use_latest_saved: false }),
        });
        showAlert("formAlert", `Saved & evaluated! Overall Score: ${report.overall_score}/100 (${report.classification}). Redirecting to results...`, "success");
        setTimeout(() => { window.location.href = "assessment.html"; }, 900);
      } catch (err) {
        showAlert("formAlert", `Validation / API Error: ${err.message}`, "error");
      }
    });
    populateSampleData();
  }
});
