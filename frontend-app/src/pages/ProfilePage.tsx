import React, { useEffect, useState } from "react";
import { AppLayout } from "../components/AppLayout";
import { useAuth } from "../context/AuthContext";
import { api } from "../services/api";

export const ProfilePage: React.FC = () => {
  const { accessToken, user, setUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [bio, setBio] = useState(user?.bio || "");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    api.getProfile(accessToken).then((p) => {
      setFullName(p.full_name);
      setPhone(p.phone || "");
      setBio(p.bio || "");
      setUser(p);
    });
  }, [accessToken]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken) return;
    setStatusMsg(null);
    try {
      const updated = await api.updateProfile(accessToken, { full_name: fullName, phone, bio });
      setUser(updated);
      setStatusMsg("Profile updated successfully.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Update failed.");
    }
  };

  return (
    <AppLayout title="User Profile">
      <div className="max-w-xl bg-white border border-slate-200 rounded-xl p-6">
        <h2 className="text-lg font-semibold text-slate-900 mb-4">Profile Settings</h2>
        {statusMsg && <p className="mb-4 text-sm text-blue-700 bg-blue-50 rounded-lg px-3 py-2">{statusMsg}</p>}
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Email (read-only)</label>
            <input
              disabled
              value={user?.email || ""}
              className="w-full rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-sm text-slate-500"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Full Name</label>
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Phone</label>
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Bio</label>
            <textarea
              rows={3}
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium px-4 py-2"
          >
            Save Changes
          </button>
        </form>
      </div>
    </AppLayout>
  );
};
