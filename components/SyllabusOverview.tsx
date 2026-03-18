import React, { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

type BubbleProps = {
  size?: number;
  ratio?: number;
  onClick?: () => void;
  label?: string;
  subLabel?: string;
  className?: string;
};

function Bubble({
  size = 160,
  ratio = 0.0,
  onClick,
  label,
  subLabel,
  className = "",
}: BubbleProps) {
  const r = size / 2;
  const pct = Math.round(clamp01(ratio) * 100);
  const fillHeight = clamp01(ratio) * size;
  const y = size - fillHeight;
  const clipId = `clip-${label ?? "x"}`;

  return (
    <motion.button
      whileHover={{ scale: 1.04 }}
      whileTap={{ scale: 0.98 }}
      onClick={onClick}
      className={`relative inline-flex items-center justify-center rounded-full focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-sky-400 ${className}`}
      style={{ width: size, height: size }}
      aria-label={label ?? `bubble ${pct}%`}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="drop-shadow-md">
        <circle cx={r} cy={r} r={r - 2} fill="white" stroke="#e5e7eb" strokeWidth="3" />
        <ellipse
          cx={r - size * 0.18}
          cy={r - size * 0.18}
          rx={size * 0.22}
          ry={size * 0.18}
          fill="rgba(255,255,255,0.6)"
        />
        <clipPath id={clipId}>
          <circle cx={r} cy={r} r={r - 2} />
        </clipPath>
        <circle cx={r} cy={r} r={r - 2} fill="#f0f9ff" clipPath={`url(#${clipId})`} />
        <rect
          x={0}
          y={y}
          width={size}
          height={fillHeight}
          fill="#38bdf8"
          clipPath={`url(#${clipId})`}
        />
        <circle cx={r} cy={r} r={r - 2} fill="transparent" stroke="#93c5fd" strokeWidth="3" />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="text-xl font-semibold text-sky-700 drop-shadow-sm">{pct}%</div>
        {subLabel && <div className="mt-1 text-sm text-slate-600">{subLabel}</div>}
      </div>
    </motion.button>
  );
}

type ContentPointNode = {
  label: string;
  mastery: number;
};

type SubtopicNode = {
  id: number;
  name: string;
  mastery: number;
  content_points: ContentPointNode[];
};

type TopicNode = {
  id: number;
  name: string;
  mastery: number;
  subtopics: SubtopicNode[];
};

type StreamTreeResponse = {
  ok: boolean;
  context: {
    display_label?: string;
    stream_name?: string;
    year_level_name?: string;
  } | null;
  topics: TopicNode[];
};

const SyllabusOverview: React.FC = () => {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tree, setTree] = useState<StreamTreeResponse | null>(null);
  const [activeTopicId, setActiveTopicId] = useState<number | null>(null);
  const [activeSubtopicId, setActiveSubtopicId] = useState<number | null>(null);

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

  async function loadTree() {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/syllabus/stream-tree`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (!res.ok || !data?.ok) {
        setTree(null);
        setError(data?.detail || "Failed to load syllabus overview.");
        return;
      }

      const rawTopics = Array.isArray(data?.topics) ? data.topics : [];
      const normalizedTopics: TopicNode[] = rawTopics.map((topic: any) => {
        const rawSubtopics = Array.isArray(topic?.subtopics) ? topic.subtopics : [];
        const subtopics: SubtopicNode[] = rawSubtopics.map((sub: any) => {
          const rawPoints = Array.isArray(sub?.content_points) ? sub.content_points : [];
          const contentPoints: ContentPointNode[] = rawPoints.map((cp: any) => {
            if (typeof cp === "string") {
              return { label: cp || "N/A", mastery: 0 };
            }
            return {
              label: String(cp?.label || "N/A"),
              mastery: clamp01(Number(cp?.mastery ?? 0)),
            };
          });
          const subtopicMastery =
            typeof sub?.mastery === "number"
              ? clamp01(sub.mastery)
              : contentPoints.length
                ? clamp01(contentPoints.reduce((sum, p) => sum + p.mastery, 0) / contentPoints.length)
                : 0;
          return {
            id: Number(sub?.id),
            name: String(sub?.name || "N/A"),
            mastery: subtopicMastery,
            content_points: contentPoints.length ? contentPoints : [{ label: "N/A", mastery: 0 }],
          };
        });

        const topicMastery =
          typeof topic?.mastery === "number"
            ? clamp01(topic.mastery)
            : subtopics.length
              ? clamp01(subtopics.reduce((sum, s) => sum + s.mastery, 0) / subtopics.length)
              : 0;

        return {
          id: Number(topic?.id),
          name: String(topic?.name || "N/A"),
          mastery: topicMastery,
          subtopics,
        };
      });

      setTree({
        ok: true,
        context: data?.context || null,
        topics: normalizedTopics,
      });
    } catch {
      setTree(null);
      setError("Failed to load syllabus overview.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token) void loadTree();
  }, [token]);

  useEffect(() => {
    function onUpdated() {
      setActiveTopicId(null);
      setActiveSubtopicId(null);
      void loadTree();
    }
    window.addEventListener("syllabus-settings-updated", onUpdated as any);
    return () => window.removeEventListener("syllabus-settings-updated", onUpdated as any);
  }, [token]);

  const topics = tree?.topics || [];
  const activeTopic = useMemo(
    () => topics.find((t) => t.id === activeTopicId) || null,
    [topics, activeTopicId]
  );
  const activeSubtopic = useMemo(
    () => activeTopic?.subtopics.find((s) => s.id === activeSubtopicId) || null,
    [activeTopic, activeSubtopicId]
  );

  const title = useMemo(() => {
    const contextLabel = tree?.context?.display_label || "Syllabus";
    if (!activeTopic) return contextLabel;
    if (!activeSubtopic) return `${activeTopic.name} — Subtopics`;
    return `${activeTopic.name} — ${activeSubtopic.name} — Content Points`;
  }, [tree, activeTopic, activeSubtopic]);

  const handleReturn = () => {
    if (activeSubtopic) {
      setActiveSubtopicId(null);
      return;
    }
    setActiveTopicId(null);
  };

  if (!token) return <p className="text-sm text-slate-500">Please login to view syllabus overview.</p>;
  if (loading) return <p className="text-sm text-slate-500">Loading syllabus...</p>;
  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!tree?.context || topics.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        No syllabus data available yet. Go to Syllabus Settings and save your selection.
      </p>
    );
  }

  return (
    <div className="w-full text-slate-800">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-6">
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{title}</h1>
        {(activeTopicId !== null || activeSubtopicId !== null) && (
          <button
            onClick={handleReturn}
            className="rounded-xl bg-slate-200 px-3 py-2 font-medium shadow hover:shadow-md active:scale-95"
          >
            Return
          </button>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-12">
        <AnimatePresence mode="wait">
          {!activeTopic ? (
            <motion.section
              key="topic-view"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                {topics.map((topic) => (
                  <Bubble
                    key={topic.id}
                    size={160}
                    ratio={topic.mastery}
                    onClick={() => setActiveTopicId(topic.id)}
                    label={`topic-${topic.id}`}
                    subLabel={topic.name}
                    className="bg-white"
                  />
                ))}
              </div>
            </motion.section>
          ) : !activeSubtopic ? (
            <motion.section
              key="subtopic-view"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                <div className="mb-4">
                  <h2 className="text-lg font-semibold text-slate-800">Subtopics</h2>
                  <p className="text-xs text-slate-500">Progress by subtopic inside {activeTopic.name}</p>
                </div>
                <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                  {activeTopic.subtopics.map((sub) => (
                    <Bubble
                      key={sub.id}
                      size={140}
                      ratio={sub.mastery}
                      onClick={() => setActiveSubtopicId(sub.id)}
                      label={`subtopic-${sub.id}`}
                      subLabel={sub.name}
                      className="bg-white"
                    />
                  ))}
                </div>
              </div>
            </motion.section>
          ) : (
            <motion.section
              key="content-point-view"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                <div className="mb-4">
                  <h2 className="text-lg font-semibold text-slate-800">Content Points</h2>
                  <p className="text-xs text-slate-500">Progress by content point inside {activeSubtopic.name}</p>
                </div>
                <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                  {activeSubtopic.content_points.map((point, idx) => (
                    <div key={idx} className="flex flex-col items-center">
                      <Bubble
                        size={140}
                        ratio={clamp01(point.mastery)}
                        label={`content-point-${activeSubtopic.id}-${idx}`}
                        className="bg-white"
                      />
                      <div className="mt-2 max-w-[160px] break-words px-1 text-center text-xs text-slate-700 sm:text-sm">
                        {point.label || "N/A"}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </motion.section>
          )}
        </AnimatePresence>
      </main>
    </div>
  );
};

export default SyllabusOverview;
