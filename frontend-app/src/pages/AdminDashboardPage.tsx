import React from "react";
import { AppLayout } from "../components/AppLayout";

export const AdminDashboardPage: React.FC = () => (
  <AppLayout title="Administrator Console">
    <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-3">
      <h2 className="text-lg font-semibold text-slate-900">Administrator Dashboard Shell</h2>
      <p className="text-sm text-slate-600">
        Role-protected administrative workspace reserved for user management, role governance, department &amp; course
        provisioning, and audit log review in upcoming phases.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
        <div className="border border-slate-200 rounded-lg p-4">
          <p className="text-sm font-medium text-slate-800">User &amp; Role Management</p>
          <p className="text-xs text-slate-500 mt-1">Scheduled for Phase 2</p>
        </div>
        <div className="border border-slate-200 rounded-lg p-4">
          <p className="text-sm font-medium text-slate-800">Departments &amp; Courses</p>
          <p className="text-xs text-slate-500 mt-1">Scheduled for Phase 2</p>
        </div>
        <div className="border border-slate-200 rounded-lg p-4">
          <p className="text-sm font-medium text-slate-800">Security Audit Logs</p>
          <p className="text-xs text-slate-500 mt-1">Active in PostgreSQL</p>
        </div>
      </div>
    </div>
  </AppLayout>
);
