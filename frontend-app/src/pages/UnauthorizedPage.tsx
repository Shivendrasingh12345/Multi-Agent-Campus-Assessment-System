import React from "react";
import { Link } from "react-router-dom";

export const UnauthorizedPage: React.FC = () => (
  <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
    <div className="bg-white border border-slate-200 rounded-xl p-8 max-w-md text-center">
      <p className="text-xs font-semibold uppercase text-red-600">403 Forbidden</p>
      <h1 className="text-2xl font-bold text-slate-900 mt-1">Unauthorized Access</h1>
      <p className="text-sm text-slate-600 mt-2">
        Your current role does not have permission to view this resource.
      </p>
      <Link to="/login" className="inline-block mt-5 rounded-lg bg-blue-600 text-white text-sm font-medium px-4 py-2">
        Return to Sign In
      </Link>
    </div>
  </div>
);
