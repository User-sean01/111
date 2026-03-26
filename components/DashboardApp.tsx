import React, { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

// Clamp a numeric value into [0, 1]
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

// Generate a random ratio in [0, 1] rounded to nearest percent (kept for potential future use)
const randRatio = () => Math.round(Math.random() * 100) / 100;

type BubbleProps = {
  size?: number;
  ratio?: number;
  onClick?: () => void;
  label?: string;
  subLabel?: string;
  className?: string;
};

// Single bubble with a vertical "liquid" fill based on mastery ratio
function Bubble({
  size = 160,
  ratio = 0.6,
  onClick,
  label,
  subLabel,
  className = "",
}: BubbleProps) {
  const r = size / 2;
  const id = useMemo(() => Math.random().toString(36).slice(2), []);
  const pct = Math.round(clamp01(ratio) * 100);
  const fillHeight = clamp01(ratio) * size;
  const y = size - fillHeight; // fill from bottom up

  return (
    <motion.button
      whileHover={{ scale: 1.04 }}
      whileTap={{ scale: 0.98 }}
      onClick={onClick}
      className={`relative inline-flex items-center justify-center rounded-full focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-sky-400 ${className}`}
      style={{ width: size, height: size }}
      aria-label={label ?? `bubble ${pct}%`}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="drop-shadow-md"
      >
        {/* Outer circle */}
        <circle
          cx={r}
          cy={r}
          r={r - 2}
          fill="white"
          stroke="#e5e7eb"
          strokeWidth="3"
        />

        {/* Gloss highlight */}
        <ellipse
          cx={r - size * 0.18}
          cy={r - size * 0.18}
          rx={size * 0.22}
          ry={size * 0.18}
          fill="rgba(255,255,255,0.6)"
        />

        {/* ClipPath so fill stays inside the circle */}
        <clipPath id={`clip-${id}`}>
          <circle cx={r} cy={r} r={r - 2} />
        </clipPath>

        {/* Background tint */}
        <circle
          cx={r}
          cy={r}
          r={r - 2}
          fill="#f0f9ff"
          clipPath={`url(#clip-${id})`}
        />

        {/* Filled portion from bottom */}
        <rect
          x={0}
          y={y}
          width={size}
          height={fillHeight}
          fill="#38bdf8"
          clipPath={`url(#clip-${id})`}
        />

        {/* Border on top so the edge stays crisp */}
        <circle
          cx={r}
          cy={r}
          r={r - 2}
          fill="transparent"
          stroke="#93c5fd"
          strokeWidth="3"
        />
      </svg>

      {/* Percentage label + optional text */}
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="text-xl font-semibold text-sky-700 drop-shadow-sm">
          {pct}%
        </div>
        {subLabel && (
          <div className="mt-1 text-sm text-slate-600">{subLabel}</div>
        )}
      </div>
    </motion.button>
  );
}

const questionTypeLabels = [
  "Algebra",
  "Measurement",
  "Number",
  "Probability",
  "Space",
  "Statistics",
];

const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

// Placeholder/example learning objectives (currently unused but kept for future use)
const learningObjectivesData = [
  ["Understands variables", "Solves linear equations", "Works with polynomials"],
  ["Converts units", "Calculates area and volume", "Understands precision"],
  ["Works with fractions and decimals", "Understands ratios", "Knows number properties"],
  ["Calculates simple probabilities", "Understands sample spaces", "Interprets probability models"],
  ["Understands 2D and 3D shapes", "Knows geometric transformations", "Uses coordinate geometry"],
  ["Calculates mean, median, mode", "Interprets charts and graphs", "Understands data distribution"],
];

type DashboardAppProps = {
  profile: any;
  modules?: any[];
};

export default function DashboardApp({ profile, modules }: DashboardAppProps) {
  // Map the predefined labels -> matched module object from backend
  const moduleMatchByIndex = useMemo(() => {
    const labels = questionTypeLabels.map((lbl) => lbl.toLowerCase());
    const list = modules ?? [];
    return labels.map(
      (lbl) =>
        list.find(
          (m: any) =>
            typeof m?.module_name === "string" &&
            m.module_name.toLowerCase().includes(lbl),
        ) || null,
    );
  }, [modules]);

  // Derive mastery ratio for each question type from the matched module (0..1)
  const questionRatios = useMemo(
    () =>
      moduleMatchByIndex.map((m: any) => {
        const r = m?.mastery;
        return typeof r === "number" && isFinite(r) ? clamp01(r) : 0;
      }),
    [moduleMatchByIndex],
  );

  // Only show bubbles for labels that actually exist in the modules list
  const visibleIndices = useMemo(
    () =>
      moduleMatchByIndex
        .map((m, i) => (m ? i : -1))
        .filter((i) => i >= 0),
    [moduleMatchByIndex],
  );

  const [activeQuestion, setActiveQuestion] = useState<number | null>(null); // null = year overview, 0..5 = index in questionTypeLabels

  // Topic-level state for the active module
  const [topics, setTopics] = useState<
    Array<{ topic: string; mastery: number }>
  >([]);
  const [rawConcepts, setRawConcepts] = useState<
    Array<{
      concept_code: string;
      topic: string;
      learning_objective: string;
      mastery: number;
    }>
  >([]);
  const [activeTopic, setActiveTopic] = useState<string | null>(null);
  const [loadingTopics, setLoadingTopics] = useState(false);
  const [errorTopics, setErrorTopics] = useState<string | null>(null);
  const [token, setToken] = useState(localStorage.getItem("token") || "");

  // Keep token in sync if it changes in localStorage (e.g. login/logout in another tab)
  useEffect(() => {
    function syncToken() {
      const t = localStorage.getItem("token") || "";
      if (t !== token) setToken(t);
    }
    window.addEventListener("storage", syncToken);
    return () => window.removeEventListener("storage", syncToken);
  }, [token]);

  // Load topics and concept mastery for a given question type index
  async function loadTopicsForIndex(index: number) {
    try {
      setLoadingTopics(true);
      setErrorTopics(null);
      setTopics([]);

      const mod = moduleMatchByIndex[index] as any;
      const moduleId = mod?.module_id;
      if (!moduleId) {
        setLoadingTopics(false);
        return;
      }

      const r = await fetch(
        `${API_BASE}/dashboard/concepts?module_id=${moduleId}`,
        {
          headers: { Authorization: `Bearer ${token}` },
        },
      );
      const d = await r.json();
      const items = Array.isArray(d.items) ? d.items : [];

      // Normalize and store concept-level records
      const normalized = items.map((c: any) => ({
        concept_code: String(c?.concept_code ?? ""),
        topic: String(c?.topic ?? ""),
        learning_objective: String(c?.learning_objective ?? ""),
        mastery: Number(c?.mastery ?? 0),
      }));
      setRawConcepts(normalized);

      // Aggregate by topic and compute average mastery for each topic
      const map = new Map<string, { sum: number; count: number }>();
      items.forEach((c: any) => {
        const t = (c?.topic || "").toString();
        const m = Number(c?.mastery);
        if (!isFinite(m)) return;
        const rec = map.get(t) || { sum: 0, count: 0 };
        rec.sum += m;
        rec.count += 1;
        map.set(t, rec);
      });

      const arr = Array.from(map.entries()).map(([topic, { sum, count }]) => ({
        topic,
        mastery: count ? clamp01(sum / count) : 0,
      }));

      // Sort topics by mastery descending
      arr.sort((a, b) => b.mastery - a.mastery);
      setTopics(arr);
    } catch (e: any) {
      setErrorTopics(e?.message || "Failed to load topics");
    } finally {
      setLoadingTopics(false);
    }
  }

  const handleBubbleClick = (index: number) => {
    setActiveQuestion(index);
    void loadTopicsForIndex(index);
  };

  const handleReturn = () => {
    // If currently drilling into a single topic, just go back to topic list
    if (activeTopic) {
      setActiveTopic(null);
      return;
    }
    // Otherwise, return to the year-level overview
    setActiveQuestion(null);
    setTopics([]);
    setRawConcepts([]);
    setErrorTopics(null);
  };

  // Whenever the active question category changes, re-load topics (for the logged-in user)
  useEffect(() => {
    if (activeQuestion !== null && token) {
      void loadTopicsForIndex(activeQuestion);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeQuestion, moduleMatchByIndex, token]);

  // Refresh topics automatically when new learning data is recorded (e.g. after practice)
  useEffect(() => {
    function onUpdated() {
      if (activeQuestion !== null) {
        void loadTopicsForIndex(activeQuestion);
      }
    }
    window.addEventListener("learning-data-updated", onUpdated as any);
    return () =>
      window.removeEventListener("learning-data-updated", onUpdated as any);
  }, [activeQuestion, moduleMatchByIndex]);

  const gradeLabel = profile?.grade_level || 7;

  return (
    <div className="w-full text-slate-800">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-6">
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
          {activeQuestion === null
            ? `Year ${gradeLabel}`
            : activeTopic
              ? `${questionTypeLabels[activeQuestion]} — ${activeTopic} — Objectives`
              : `${questionTypeLabels[activeQuestion]} — Topics`}
        </h1>
        <div className="flex gap-2">
          {activeQuestion !== null && (
            <button
              onClick={handleReturn}
              className="rounded-xl bg-slate-200 px-3 py-2 font-medium shadow hover:shadow-md active:scale-95"
            >
              Return
            </button>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-12">
        <AnimatePresence mode="wait">
          {activeQuestion === null ? (
            // Year-level overview: bubbles by broad question type
            <motion.section
              key="grade-view"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                {visibleIndices.map((idx) => (
                  <div key={idx}>
                    <Bubble
                      size={160}
                      ratio={questionRatios[idx]}
                      onClick={() => handleBubbleClick(idx)}
                      label={`question type bubble ${idx + 1}`}
                      subLabel={questionTypeLabels[idx]}
                      className="bg-white"
                    />
                  </div>
                ))}
              </div>
            </motion.section>
          ) : (
            // Drill-down view: topics or objectives under a question type
            <motion.section
              key={activeTopic ? "objectives-view" : "topics-view"}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                {!activeTopic ? (
                  // Topic-level view
                  <>
                    <div className="mb-4">
                      <h2 className="text-lg font-semibold text-slate-800">
                        Topics
                      </h2>
                      <p className="text-xs text-slate-500">
                        Progress by topic inside{" "}
                        {questionTypeLabels[activeQuestion as number]}
                      </p >
                    </div>
                    {loadingTopics ? (
                      <p className="text-sm text-slate-500">
                        Loading topics…
                      </p >
                    ) : errorTopics ? (
                      <p className="text-sm text-red-600">{errorTopics}</p >
                    ) : topics.length === 0 ? (
                      <p className="text-sm text-slate-500">
                        No topics found.
                      </p >
                    ) : (
                      <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                        {topics.map((t, idx) => (
                          <div key={idx}>
                            <Bubble
                              size={140}
                              ratio={t.mastery}
                              subLabel={t.topic}
                              className="bg-white"
                              onClick={() => setActiveTopic(t.topic)}
                            />
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  // Objective-level view under a selected topic
                  <>
                    <div className="mb-4">
                      <h2 className="text-lg font-semibold text-slate-800">
                        Objectives
                      </h2>
                      <p className="text-xs text-slate-500">
                        Mastery of concepts under “{activeTopic}”
                      </p >
                    </div>
                    <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                      {rawConcepts
                        .filter((c) => c.topic === activeTopic)
                        .map((c, idx) => {
                          const labelText =
                            c.learning_objective || c.concept_code;
                          return (
                            <div
                              key={idx}
                              className="flex flex-col items-center"
                            >
                              <Bubble
                                size={140}
                                ratio={clamp01(c.mastery)}
                                className="bg-white"
                              />
                              <div className="mt-2 max-w-[160px] break-words px-1 text-center text-xs text-slate-700 sm:text-sm">
                                {labelText}
                              </div>
                            </div>
                          );
                        })}
                    </div>
                  </>
                )}
              </div>
            </motion.section>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
}