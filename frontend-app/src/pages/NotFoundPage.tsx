import React from "react";
import { Link } from "react-router-dom";

export const NotFoundPage: React.FC = () => (
  <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
    <div className="bg-white border border-slate-200 rounded-xl p-8 max-w-md text-center">
      <p className="text-xs font-semibold uppercase text-blue-600">404 Not Found</p>
      <h1 className="text-2xl font-bold text-slate-900 mt-1">Page Not Found</h1>
      <p className="text-sm text-slate-600 mt-2">The requested page does not exist.</p>
      <Link to="/login" className="inline-block mt-5 rounded-lg bg-blue-600 text-white text-sm font-medium px-4 py-2">
        Go to Home
      </Link>
    </div>
  </div>
);
