import React, { useEffect, useMemo, useState } from "react";

const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

type Option = {
  id: number;
  name: string;
  code?: string;
};

type SyllabusSettings = {
  curriculum_id: number;
  curriculum_code?: string | null;
  curriculum_name?: string | null;
  year_level_id: number;
  year_level_name?: string | null;
  stream_id: number;
  stream_name?: string | null;
  display_label?: string;
  source?: string;
};

const SyllabusSettingsView: React.FC = () => {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [hasSaved, setHasSaved] = useState(false);
  const [source, setSource] = useState<string | null>(null);

  const [curricula, setCurricula] = useState<Option[]>([]);
  const [yearLevels, setYearLevels] = useState<Option[]>([]);
  const [streams, setStreams] = useState<Option[]>([]);

  const [selectedCurriculumId, setSelectedCurriculumId] = useState<number | null>(null);
  const [selectedYearLevelId, setSelectedYearLevelId] = useState<number | null>(null);
  const [selectedStreamId, setSelectedStreamId] = useState<number | null>(null);

  useEffect(() => {
    function syncToken() {
      const t = localStorage.getItem("token") || "";
      if (t !== token) setToken(t);
    }
    window.addEventListener("storage", syncToken);
    window.addEventListener("auth-token-updated", syncToken as any);
    return () => {
      window.removeEventListener("storage", syncToken);
      window.removeEventListener("auth-token-updated", syncToken as any);
    };
  }, [token]);

  async function fetchOptions(params?: { curriculum_id?: number; year_level_id?: number }) {
    const qs = new URLSearchParams();
    if (params?.curriculum_id != null) qs.set("curriculum_id", String(params.curriculum_id));
    if (params?.year_level_id != null) qs.set("year_level_id", String(params.year_level_id));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    const res = await fetch(`${API_BASE}/syllabus/options${suffix}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    return res.json();
  }

  async function loadInitial() {
    if (!token) return;
    setLoading(true);
    setMessage(null);
    try {
      const [settingsRes, rootOptsRes] = await Promise.all([
        fetch(`${API_BASE}/syllabus/settings`, { headers: { Authorization: `Bearer ${token}` } }),
        fetchOptions(),
      ]);
      const settingsData = await settingsRes.json();
      const optsData = rootOptsRes;

      setCurricula(Array.isArray(optsData.curricula) ? optsData.curricula : []);
      setHasSaved(!!settingsData?.has_saved);
      setSource(settingsData?.settings?.source || null);

      const settings: SyllabusSettings | null = settingsData?.settings || null;
      if (settings) {
        setSelectedCurriculumId(settings.curriculum_id ?? null);
        setSelectedYearLevelId(settings.year_level_id ?? null);
        setSelectedStreamId(settings.stream_id ?? null);

        const yearsData = await fetchOptions({ curriculum_id: settings.curriculum_id });
        const years = Array.isArray(yearsData.year_levels) ? yearsData.year_levels : [];
        setYearLevels(years);

        const streamsData = await fetchOptions({
          curriculum_id: settings.curriculum_id,
          year_level_id: settings.year_level_id,
        });
        const ss = Array.isArray(streamsData.streams) ? streamsData.streams : [];
        setStreams(ss);
      } else {
        setSelectedCurriculumId(null);
        setSelectedYearLevelId(null);
        setSelectedStreamId(null);
        setYearLevels([]);
        setStreams([]);
      }
    } catch (e) {
      setMessage("Failed to load syllabus settings.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token) void loadInitial();
  }, [token]);

  async function onCurriculumChange(curriculumId: number) {
    setSelectedCurriculumId(curriculumId);
    setSelectedYearLevelId(null);
    setSelectedStreamId(null);
    setStreams([]);
    setMessage(null);
    try {
      const data = await fetchOptions({ curriculum_id: curriculumId });
      setYearLevels(Array.isArray(data.year_levels) ? data.year_levels : []);
    } catch {
      setYearLevels([]);
      setMessage("Failed to load stage/year levels.");
    }
  }

  async function onYearLevelChange(yearLevelId: number) {
    setSelectedYearLevelId(yearLevelId);
    setSelectedStreamId(null);
    setMessage(null);
    try {
      const data = await fetchOptions({
        curriculum_id: selectedCurriculumId ?? undefined,
        year_level_id: yearLevelId,
      });
      const ss: Option[] = Array.isArray(data.streams) ? data.streams : [];
      setStreams(ss);
      if (ss.length === 1) setSelectedStreamId(ss[0].id);
    } catch {
      setStreams([]);
      setMessage("Failed to load streams.");
    }
  }

  async function saveSettings() {
    if (!selectedCurriculumId || !selectedYearLevelId) return;
    setSaving(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE}/syllabus/settings`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          curriculum_id: selectedCurriculumId,
          year_level_id: selectedYearLevelId,
          stream_id: selectedStreamId,
          subject_code: "MATH",
        }),
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        setMessage(data?.detail || "Failed to save settings.");
        return;
      }
      setHasSaved(true);
      setSource("saved");
      setMessage("Syllabus settings saved.");
      try {
        window.dispatchEvent(new Event("syllabus-settings-updated"));
      } catch {
        // ignore
      }
      await loadInitial();
    } catch {
      setMessage("Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  const canSave = useMemo(
    () => !!selectedCurriculumId && !!selectedYearLevelId && (streams.length === 0 || !!selectedStreamId),
    [selectedCurriculumId, selectedYearLevelId, selectedStreamId, streams.length]
  );

  if (!token) {
    return (
      <div className="h-full p-6">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm text-slate-600">
          Please login to configure syllabus settings.
        </div>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl space-y-4">
        <div>
          <h2 className="text-2xl font-bold text-slate-800">Syllabus Settings</h2>
          <p className="text-sm text-slate-500">
            Choose your curriculum context. Learning Overview will use this selection.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
          {loading ? (
            <p className="text-sm text-slate-500">Loading settings...</p>
          ) : (
            <>
              {!hasSaved && source === "profile_fallback" && (
                <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-700">
                  Using fallback inferred from your profile year level. Save to make this your canonical syllabus.
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-slate-500 mb-2">Curriculum</label>
                <select
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  value={selectedCurriculumId ?? ""}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) {
                      setSelectedCurriculumId(null);
                      setSelectedYearLevelId(null);
                      setSelectedStreamId(null);
                      setYearLevels([]);
                      setStreams([]);
                      return;
                    }
                    void onCurriculumChange(Number(v));
                  }}
                >
                  <option value="">Select curriculum</option>
                  {curricula.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}{c.code ? ` (${c.code})` : ""}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-500 mb-2">Stage / Year Level</label>
                <select
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  value={selectedYearLevelId ?? ""}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (!v) {
                      setSelectedYearLevelId(null);
                      setSelectedStreamId(null);
                      setStreams([]);
                      return;
                    }
                    void onYearLevelChange(Number(v));
                  }}
                  disabled={!selectedCurriculumId}
                >
                  <option value="">Select stage/year level</option>
                  {yearLevels.map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-500 mb-2">Stream / Course</label>
                <select
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm"
                  value={selectedStreamId ?? ""}
                  onChange={(e) => setSelectedStreamId(e.target.value ? Number(e.target.value) : null)}
                  disabled={!selectedYearLevelId || streams.length === 0}
                >
                  <option value="">
                    {streams.length ? "Select stream/course" : "No stream available"}
                  </option>
                  {streams.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="pt-2">
                <button
                  onClick={saveSettings}
                  disabled={!canSave || saving}
                  className="rounded-lg bg-[#3DADFF] hover:bg-[#2698f5] text-white px-4 py-2 text-sm font-semibold disabled:opacity-50"
                >
                  {saving ? "Saving..." : "Save Syllabus Settings"}
                </button>
              </div>
            </>
          )}

          {message && (
            <div className="text-sm text-slate-600">{message}</div>
          )}
        </div>
      </div>
    </div>
  );
};

export default SyllabusSettingsView;
