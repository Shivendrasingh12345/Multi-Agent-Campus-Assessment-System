export interface UserSummary {
  id: number;
  email: string;
  full_name: string;
  role: "student" | "faculty" | "admin";
  phone?: string | null;
  bio?: string | null;
  is_active: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  csrf_token: string;
  user: UserSummary;
}

export interface CourseItem {
  id: number;
  code: string;
  title: string;
  credits: number;
  semester: string;
  department: string;
  faculty_name?: string | null;
  enrolled_count: number;
}

export interface AssessmentItem {
  id: number;
  course_id: number;
  course_code: string;
  course_title: string;
  title: string;
  description?: string | null;
  assessment_type: string;
  max_score: number;
  due_date: string;
  status: string;
  pending_evaluations: number;
}

export interface ActivityItem {
  title: string;
  detail: string;
  timestamp: string;
}

export interface StudentDashboardData {
  welcome_message: string;
  student_info: {
    roll_number: string;
    department: string;
    semester: number;
    cgpa: number;
    attendance_rate: number;
  };
  enrolled_courses: CourseItem[];
  upcoming_assessments: AssessmentItem[];
  completed_assessments: AssessmentItem[];
  recent_activity: ActivityItem[];
  assessment_status: { total: number; upcoming: number; completed: number };
}

export interface FacultyDashboardData {
  welcome_message: string;
  faculty_info: {
    employee_code: string;
    designation: string;
    department: string;
    office_room?: string | null;
  };
  assigned_courses: CourseItem[];
  total_enrolled_students: number;
  active_assessments: AssessmentItem[];
  pending_evaluations: number;
  recent_activity: ActivityItem[];
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request<T>(
  path: string,
  options: RequestInit = {},
  accessToken?: string | null,
  csrfToken?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (accessToken) headers["Authorization"] = `Bearer ${accessToken}`;
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Request failed");
  }
  return data as T;
}

export const api = {
  login: (email: string, password: string) =>
    request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  refresh: (csrfToken: string) =>
    request<TokenResponse>("/api/v1/auth/refresh", { method: "POST" }, null, csrfToken),
  logout: (csrfToken: string) =>
    request<{ status: string }>("/api/v1/auth/logout", { method: "POST" }, null, csrfToken),
  me: (token: string) => request<UserSummary>("/api/v1/auth/me", {}, token),
  studentDashboard: (token: string) =>
    request<StudentDashboardData>("/api/v1/students/dashboard", {}, token),
  facultyDashboard: (token: string) =>
    request<FacultyDashboardData>("/api/v1/faculty/dashboard", {}, token),
  getProfile: (token: string) => request<UserSummary>("/api/v1/users/profile", {}, token),
  updateProfile: (token: string, body: { full_name?: string; phone?: string; bio?: string }) =>
    request<UserSummary>("/api/v1/users/profile", { method: "PATCH", body: JSON.stringify(body) }, token),
  createAssessment: (
    token: string,
    body: {
      course_id: number;
      title: string;
      description?: string;
      assessment_type: string;
      max_score: number;
      due_date: string;
    }
  ) =>
    request<AssessmentItem>("/api/v1/assessments", { method: "POST", body: JSON.stringify(body) }, token),
  listQuestions: (token: string, params = "") =>
    request<any[]>(`/api/v1/questions${params ? `?${params}` : ""}`, {}, token),
  createQuestion: (token: string, body: Record<string, unknown>) =>
    request<any>("/api/v1/questions", { method: "POST", body: JSON.stringify(body) }, token),
  archiveQuestion: (token: string, questionId: number) =>
    request<any>(`/api/v1/questions/${questionId}`, { method: "DELETE" }, token),
  startAttempt: (token: string, assessmentId: number) =>
    request<any>(`/api/v1/assessments/${assessmentId}/start`, { method: "POST" }, token),
  getAttemptState: (token: string, attemptId: number) =>
    request<any>(`/api/v1/attempts/${attemptId}`, {}, token),
  getAttemptQuestions: (token: string, attemptId: number) =>
    request<any[]>(`/api/v1/attempts/${attemptId}/questions`, {}, token),
  saveAnswer: (
    token: string,
    attemptId: number,
    questionId: number,
    body: { answer_text?: string; selected_options?: string[]; is_marked_for_review: boolean; revision: number }
  ) =>
    request<any>(`/api/v1/attempts/${attemptId}/answers/${questionId}`, { method: "PUT", body: JSON.stringify(body) }, token),
  submitAttempt: (token: string, attemptId: number) =>
    request<any>(`/api/v1/attempts/${attemptId}/submit`, { method: "POST" }, token),
  listSubmissions: (token: string, assessmentId: number) =>
    request<any[]>(`/api/v1/assessments/${assessmentId}/submissions`, {}, token),
  generateAIQuestions: (token: string, body: Record<string, unknown>) =>
    request<any>("/api/v1/ai/questions/generate", { method: "POST", body: JSON.stringify(body) }, token),
  getAIJobResults: (token: string, jobId: string) =>
    request<any[]>(`/api/v1/ai/questions/jobs/${jobId}/results`, {}, token),
  approveAIQuestion: (token: string, questionId: number) =>
    request<any>(`/api/v1/ai/questions/${questionId}/approve`, { method: "POST" }, token),
  rejectAIQuestion: (token: string, questionId: number) =>
    request<any>(`/api/v1/ai/questions/${questionId}/reject`, { method: "POST" }, token),
  listAIWorkflows: (token: string) => request<any[]>("/api/v1/ai/workflows", {}, token),
  listStudentResults: (token: string) => request<any[]>("/api/v1/students/results", {}, token),
  getStudentResultDetail: (token: string, assessmentId: number) =>
    request<any>(`/api/v1/students/results/${assessmentId}`, {}, token),
  getStudentFeedback: (token: string, assessmentId: number) =>
    request<any[]>(`/api/v1/students/results/${assessmentId}/feedback`, {}, token),
  studentAnalyticsOverview: (token: string) =>
    request<any>("/api/v1/analytics/students/me/overview", {}, token),
  studentAnalyticsPerformance: (token: string) =>
    request<any>("/api/v1/analytics/students/me/performance", {}, token),
  studentAnalyticsCompetencies: (token: string) =>
    request<any>("/api/v1/analytics/students/me/competencies", {}, token),
  studentAnalyticsSkillGaps: (token: string) =>
    request<any>("/api/v1/analytics/students/me/skill-gaps", {}, token),
  generateRecommendations: (token: string, body: Record<string, unknown> = {}) =>
    request<any>("/api/v1/recommendations/generate", { method: "POST", body: JSON.stringify(body) }, token),
  getMyLearningPlan: (token: string) => request<any>("/api/v1/learning-plans/me", {}, token),
  updatePlanItem: (token: string, itemId: number, is_completed: boolean) =>
    request<any>(`/api/v1/learning-plans/items/${itemId}`, { method: "PATCH", body: JSON.stringify({ is_completed }) }, token),
  generateReport: (token: string, report_type: string, target_id?: number) =>
    request<any>("/api/v1/reports/generate", { method: "POST", body: JSON.stringify({ report_type, target_id }) }, token),
  facultyCourseAnalytics: (token: string, courseId: number) =>
    request<any>(`/api/v1/analytics/courses/${courseId}`, {}, token),
  facultyCourseStudentsAnalytics: (token: string, courseId: number) =>
    request<any>(`/api/v1/analytics/courses/${courseId}/students`, {}, token),
};
