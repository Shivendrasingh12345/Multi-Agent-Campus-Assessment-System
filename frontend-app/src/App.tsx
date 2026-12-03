import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { AIQuestionGeneratorPage } from "./pages/AIQuestionGeneratorPage";
import { ExamAttemptPage } from "./pages/ExamAttemptPage";
import { FacultyDashboardPage } from "./pages/FacultyDashboardPage";
import { LearningPlanPage } from "./pages/LearningPlanPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { ProfilePage } from "./pages/ProfilePage";
import { QuestionBankPage } from "./pages/QuestionBankPage";
import { StudentAnalyticsPage } from "./pages/StudentAnalyticsPage";
import { StudentDashboardPage } from "./pages/StudentDashboardPage";
import { StudentResultsPage } from "./pages/StudentResultsPage";
import { SubmissionsPage } from "./pages/SubmissionsPage";
import { UnauthorizedPage } from "./pages/UnauthorizedPage";

export const App: React.FC = () => (
  <Routes>
    <Route path="/" element={<Navigate to="/login" replace />} />
    <Route path="/login" element={<LoginPage />} />
    <Route
      path="/student/dashboard"
      element={
        <ProtectedRoute allowedRoles={["student"]}>
          <StudentDashboardPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/faculty/dashboard"
      element={
        <ProtectedRoute allowedRoles={["faculty"]}>
          <FacultyDashboardPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/admin/dashboard"
      element={
        <ProtectedRoute allowedRoles={["admin"]}>
          <AdminDashboardPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/profile"
      element={
        <ProtectedRoute allowedRoles={["student", "faculty", "admin"]}>
          <ProfilePage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/exam/:assessmentId"
      element={
        <ProtectedRoute allowedRoles={["student"]}>
          <ExamAttemptPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/faculty/questions"
      element={
        <ProtectedRoute allowedRoles={["faculty", "admin"]}>
          <QuestionBankPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/faculty/submissions/:assessmentId"
      element={
        <ProtectedRoute allowedRoles={["faculty", "admin"]}>
          <SubmissionsPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/faculty/ai/generator"
      element={
        <ProtectedRoute allowedRoles={["faculty", "admin"]}>
          <AIQuestionGeneratorPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/student/results"
      element={
        <ProtectedRoute allowedRoles={["student"]}>
          <StudentResultsPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/student/analytics"
      element={
        <ProtectedRoute allowedRoles={["student"]}>
          <StudentAnalyticsPage />
        </ProtectedRoute>
      }
    />
    <Route
      path="/student/learning-plan"
      element={
        <ProtectedRoute allowedRoles={["student"]}>
          <LearningPlanPage />
        </ProtectedRoute>
      }
    />
    <Route path="/unauthorized" element={<UnauthorizedPage />} />
    <Route path="*" element={<NotFoundPage />} />
  </Routes>
);

export default App;
