import React, { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export const AppLayout: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => {
  const [collapsed, setCollapsed] = useState(false);
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const homePath =
    user?.role === "faculty" ? "/faculty/dashboard" : user?.role === "admin" ? "/admin/dashboard" : "/student/dashboard";

  const navItems = [
    { label: "Dashboard", path: homePath },
    ...(user?.role === "student"
      ? [
          { label: "My Results", path: "/student/results" },
          { label: "Performance Analytics", path: "/student/analytics" },
          { label: "Learning Plan", path: "/student/learning-plan" },
        ]
      : []),
    ...(user?.role === "faculty" || user?.role === "admin"
      ? [
          { label: "Question Bank", path: "/faculty/questions" },
          { label: "AI Question Generator", path: "/faculty/ai/generator" },
        ]
      : []),
    { label: "My Profile", path: "/profile" },
  ];

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <aside
        className={`${
          collapsed ? "w-16" : "w-60"
        } bg-white border-r border-slate-200 transition-all duration-200 flex flex-col`}
      >
        <div className="h-14 flex items-center justify-between px-4 border-b border-slate-200">
          {!collapsed && <span className="font-semibold text-blue-600 text-sm tracking-tight">Campus Assessment</span>}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            className="text-slate-500 hover:text-slate-900 text-xs border border-slate-200 rounded px-2 py-1"
            aria-label="Toggle sidebar"
          >
            {collapsed ? ">" : "<"}
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {navItems.map((item) => {
            const active = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                className={`block rounded-md px-3 py-2 text-sm font-medium ${
                  active ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                {collapsed ? item.label[0] : item.label}
              </Link>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-200">
          <button
            type="button"
            onClick={handleLogout}
            className="w-full text-left rounded-md px-3 py-2 text-sm font-medium text-slate-600 hover:bg-red-50 hover:text-red-700"
          >
            {collapsed ? "X" : "Sign Out"}
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between">
          <h1 className="text-base font-semibold text-slate-800">{title}</h1>
          <div className="flex items-center gap-3 text-sm">
            <span className="text-slate-600">{user?.full_name}</span>
            <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-blue-50 text-blue-700 capitalize">
              {user?.role}
            </span>
          </div>
        </header>
        <main className="p-6 max-w-6xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
};
