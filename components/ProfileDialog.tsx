import React, { useEffect, useState } from 'react';

interface ProfileDialogProps {
  onClose: () => void;
  onSaved?: () => void;
}

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

const ProfileDialog: React.FC<ProfileDialogProps> = ({ onClose, onSaved }) => {
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [age, setAge] = useState<string>('');
  const [grade, setGrade] = useState<string>('');
  const [school, setSchool] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem('token') || '';
    if (!token) return;
    fetch(`${API_BASE}/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((r) => r.json())
      .then((d) => {
        if (d?.ok && d.profile) {
          setUsername(d.profile.username || '');
          setEmail(d.profile.email || '');
          setAge(d.profile.age != null ? String(d.profile.age) : '');
          setGrade(d.profile.grade_level != null ? String(d.profile.grade_level) : '');
          setSchool(d.profile.school || '');
        }
      })
      .catch(() => {});
  }, []);

  async function save() {
    setLoading(true);
    setMessage(null);
    const token = localStorage.getItem('token') || '';
    try {
      const res = await fetch(`${API_BASE}/profile`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          username: username || null,
          email: email || null,
          age: age ? Number(age) : null,
          grade_level: grade ? Number(grade) : null,
          school: school || null,
        }),
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok || d?.ok === false) {
        throw new Error(d?.detail || 'Save failed');
      }
      try { window.dispatchEvent(new Event('profile-updated')); } catch {}
      // Clean up the session practice cache to prevent the cache from blocking the module refresh after grade changes
      try { sessionStorage.removeItem('practice_cache_v1'); } catch {}
      onSaved?.();
      onClose();
      // Force a full-page refresh to ensure that all views are immediately aligned with the latest data
      try { window.location.reload(); } catch {}
    } catch (e: any) {
      setMessage(e?.message || 'Save failed');
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
      <div className="w-full max-w-lg bg-white rounded-2xl shadow-xl p-6">
        <h3 className="text-lg font-bold text-gray-800 mb-4">Complete your profile</h3>
        {message && <div className="text-sm text-red-500 mb-2">{message}</div>}
        <div className="grid grid-cols-1 gap-3">
          <input className="border rounded px-3 py-2" placeholder="Username" value={username} onChange={(e) => setUsername(e.target.value)} />
          <input className="border rounded px-3 py-2" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
          <div className="grid grid-cols-2 gap-3">
            <input className="border rounded px-3 py-2" placeholder="Age" value={age} onChange={(e) => setAge(e.target.value)} />
            <input className="border rounded px-3 py-2" placeholder="Grade" value={grade} onChange={(e) => setGrade(e.target.value)} />
          </div>
          <input className="border rounded px-3 py-2" placeholder="School" value={school} onChange={(e) => setSchool(e.target.value)} />
        </div>
        <div className="flex justify-end gap-2 mt-4">
          <button className="px-4 py-2 rounded bg-gray-100" onClick={onClose}>Cancel</button>
          <button className="px-4 py-2 rounded bg-[#3DADFF] text-white" disabled={loading} onClick={save}>{loading ? 'Saving...' : 'Save'}</button>
        </div>
      </div>
    </div>
  );
};

export default ProfileDialog;


