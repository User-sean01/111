import React, { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

// Compute a simple arithmetic mean and safely handle empty arrays.
const average = (values: number[]) => {
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
};

// Get color based on mastery level
const getMasteryColor = (ratio: number): { fill: string; stroke: string; text: string; bg: string } => {
  const pct = clamp01(ratio) * 100;
  if (pct === 0) {
    return { fill: "#e2e8f0", stroke: "#cbd5e1", text: "text-slate-500", bg: "bg-slate-100" };
  } else if (pct < 30) {
    return { fill: "#fca5a5", stroke: "#f87171", text: "text-red-600", bg: "bg-red-50" };
  } else if (pct < 60) {
    return { fill: "#fcd34d", stroke: "#f59e0b", text: "text-amber-600", bg: "bg-amber-50" };
  } else if (pct < 80) {
    return { fill: "#38bdf8", stroke: "#0ea5e9", text: "text-sky-600", bg: "bg-sky-50" };
  } else {
    return { fill: "#4ade80", stroke: "#22c55e", text: "text-green-600", bg: "bg-green-50" };
  }
};

// Get mastery status label
const getMasteryStatus = (ratio: number): string => {
  const pct = clamp01(ratio) * 100;
  if (pct === 0) return "Not Started";
  if (pct < 30) return "Beginning";
  if (pct < 60) return "Developing";
  if (pct < 80) return "Progressing";
  return "Mastered";
};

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
  const clipId = `clip-${label ?? "x"}-${Math.random().toString(36).substr(2, 9)}`;
  const colors = getMasteryColor(ratio);

  return (
    <motion.button
      whileHover={{ scale: 1.04 }}
      whileTap={{ scale: 0.98 }}
      onClick={onClick}
      className={`relative inline-flex flex-col items-center justify-center rounded-full focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-sky-400 ${className}`}
      style={{ width: size, height: size + 24 }}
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
        <circle cx={r} cy={r} r={r - 2} fill="#f8fafc" clipPath={`url(#${clipId})`} />
        <rect
          x={0}
          y={y}
          width={size}
          height={fillHeight}
          fill={colors.fill}
          clipPath={`url(#${clipId})`}
        />
        <circle cx={r} cy={r} r={r - 2} fill="transparent" stroke={colors.stroke} strokeWidth="3" />
      </svg>
      <div className="absolute flex flex-col items-center justify-center" style={{ top: 0, width: size, height: size }}>
        <div className={`text-xl font-semibold drop-shadow-sm ${colors.text}`}>{pct}%</div>
      </div>
      {subLabel && (
        <div className="mt-1 text-xs text-center text-slate-700 font-medium max-w-[140px] truncate" title={subLabel}>
          {subLabel}
        </div>
      )}
    </motion.button>
  );
}

// Mastery progress bar for content points
function MasteryBar({ ratio, size = "md" }: { ratio: number; size?: "sm" | "md" }) {
  const pct = Math.round(clamp01(ratio) * 100);
  const colors = getMasteryColor(ratio);
  const height = size === "sm" ? "h-1.5" : "h-2";

  return (
    <div className="flex items-center gap-2">
      <div className={`flex-1 ${height} bg-slate-200 rounded-full overflow-hidden`}>
        <div
          className={`${height} rounded-full transition-all duration-300`}
          style={{ width: `${pct}%`, backgroundColor: colors.fill }}
        />
      </div>
      <span className={`text-xs font-medium ${colors.text} min-w-[36px] text-right`}>{pct}%</span>
    </div>
  );
}

type ContentPointNode = {
  label: string;
  mastery: number;
};

type SubSubtopicNode = {
  id: number;
  name: string;
  mastery: number;
  content_points: ContentPointNode[];
};

type SubtopicNode = {
  id: number;
  name: string;
  mastery: number;
  content_points: ContentPointNode[];
  subsubtopics: SubSubtopicNode[];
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

type DisplayNode = {
  id: string;
  name: string;
  mastery: number;
  children: DisplayNode[];
  contentPoints: ContentPointNode[];
};

// Normalize API content points so rendering always gets objects with label/mastery.
const normalizeContentPoints = (rawPoints: any[]): ContentPointNode[] => {
  const points: ContentPointNode[] = (rawPoints || []).map((cp: any) => {
    if (typeof cp === "string") {
      return { label: cp || "N/A", mastery: 0 };
    }
    return {
      label: String(cp?.label || "N/A"),
      mastery: clamp01(Number(cp?.mastery ?? 0)),
    };
  });
  return points.length ? points : [{ label: "N/A", mastery: 0 }];
};

// Reuse an existing node by id or create a new one in place.
const getOrCreateNode = (children: DisplayNode[], id: string, name: string, mastery = 0): DisplayNode => {
  const existing = children.find((node) => node.id === id);
  if (existing) {
    existing.mastery = clamp01(Math.max(existing.mastery, mastery));
    return existing;
  }
  const node: DisplayNode = {
    id,
    name: name || "N/A",
    mastery: clamp01(mastery),
    children: [],
    contentPoints: [],
  };
  children.push(node);
  return node;
};

// Convert the DB topic/subtopic/subsubtopic payload into one display tree.
const buildDisplayTree = (topics: TopicNode[]): DisplayNode[] => {
  const roots: DisplayNode[] = [];

  for (const topic of topics) {
    const topicNode = getOrCreateNode(
      roots,
      `topic:${topic.id}`,
      String(topic.name || "N/A"),
      clamp01(Number(topic.mastery ?? 0))
    );

    const rawSubtopics = Array.isArray(topic.subtopics) ? topic.subtopics : [];
    for (const subtopic of rawSubtopics) {
      const subtopicNode = getOrCreateNode(
        topicNode.children,
        `subtopic:${subtopic.id}`,
        String(subtopic.name || "N/A"),
        clamp01(Number(subtopic.mastery ?? 0))
      );

      const rawSubsubtopics = Array.isArray(subtopic.subsubtopics) ? subtopic.subsubtopics : [];
      if (rawSubsubtopics.length > 0) {
        for (const subsubtopic of rawSubsubtopics) {
          const subsubtopicNode = getOrCreateNode(
            subtopicNode.children,
            `subsubtopic:${subsubtopic.id}`,
            String(subsubtopic.name || "N/A"),
            clamp01(Number(subsubtopic.mastery ?? 0))
          );
          subsubtopicNode.contentPoints = normalizeContentPoints(subsubtopic.content_points || []);
        }
      } else {
        subtopicNode.contentPoints = normalizeContentPoints(subtopic.content_points || []);
      }
    }
  }

  // Roll up mastery from leaves to parents for the bubble percentages.
  const applyMastery = (node: DisplayNode): number => {
    if (node.children.length > 0) {
      node.mastery = clamp01(average(node.children.map(applyMastery)));
      return node.mastery;
    }
    if (node.contentPoints.length > 0) {
      node.mastery = clamp01(average(node.contentPoints.map((point) => clamp01(point.mastery))));
      return node.mastery;
    }
    node.mastery = clamp01(node.mastery);
    return node.mastery;
  };

  roots.forEach(applyMastery);
  return roots;
};

const SyllabusOverview: React.FC = () => {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tree, setTree] = useState<StreamTreeResponse | null>(null);
  const [activePath, setActivePath] = useState<string[]>([]);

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
          const rawSubsubtopics = Array.isArray(sub?.subsubtopics) ? sub.subsubtopics : [];
          const subsubtopics: SubSubtopicNode[] = rawSubsubtopics.map((sst: any) => ({
            id: Number(sst?.id),
            name: String(sst?.name || "N/A"),
            mastery: clamp01(Number(sst?.mastery ?? 0)),
            content_points: normalizeContentPoints(Array.isArray(sst?.content_points) ? sst.content_points : []),
          }));

          const normalizedFlatPoints = normalizeContentPoints(
            Array.isArray(sub?.content_points) ? sub.content_points : []
          );

          const subtopicMastery =
            typeof sub?.mastery === "number"
              ? clamp01(sub.mastery)
              : subsubtopics.length
                ? clamp01(average(subsubtopics.map((node) => node.mastery)))
                : clamp01(average(normalizedFlatPoints.map((point) => point.mastery)));

          return {
            id: Number(sub?.id),
            name: String(sub?.name || "N/A"),
            mastery: subtopicMastery,
            content_points: normalizedFlatPoints,
            subsubtopics,
          };
        });

        const topicMastery =
          typeof topic?.mastery === "number"
            ? clamp01(topic.mastery)
            : subtopics.length
              ? clamp01(average(subtopics.map((sub) => sub.mastery)))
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
    function onSettingsUpdated() {
      setActivePath([]);
      void loadTree();
    }
    function onDataUpdated() {
      // Refresh mastery data without resetting navigation
      void loadTree();
    }
    window.addEventListener("syllabus-settings-updated", onSettingsUpdated as any);
    window.addEventListener("learning-data-updated", onDataUpdated as any);
    window.addEventListener("practice-history-updated", onDataUpdated as any);
    return () => {
      window.removeEventListener("syllabus-settings-updated", onSettingsUpdated as any);
      window.removeEventListener("learning-data-updated", onDataUpdated as any);
      window.removeEventListener("practice-history-updated", onDataUpdated as any);
    };
  }, [token]);

  const rootNodes = useMemo(() => buildDisplayTree(tree?.topics || []), [tree]);

  const navigationState = useMemo(() => {
    let currentNodes = rootNodes;
    const breadcrumbs: DisplayNode[] = [];

    for (const nodeId of activePath) {
      const nextNode = currentNodes.find((node) => node.id === nodeId);
      if (!nextNode) break;
      breadcrumbs.push(nextNode);
      currentNodes = nextNode.children;
    }

    const activeNode = breadcrumbs.length ? breadcrumbs[breadcrumbs.length - 1] : null;
    return { currentNodes, breadcrumbs, activeNode };
  }, [rootNodes, activePath]);

  const showContentCard = !!navigationState.activeNode && navigationState.activeNode.children.length === 0;

  const title = useMemo(() => {
    const contextLabel = tree?.context?.display_label || "Syllabus";
    if (!navigationState.breadcrumbs.length) return contextLabel;
    const trail = navigationState.breadcrumbs.map((node) => node.name).join(" — ");
    return `${contextLabel} — ${trail}`;
  }, [tree, navigationState.breadcrumbs]);

  const handleReturn = () => {
    setActivePath((prev) => prev.slice(0, -1));
  };

  // Calculate overall mastery for the current view (must be before any conditional returns)
  const overallMastery = useMemo(() => {
    if (rootNodes.length === 0) return 0;
    return average(rootNodes.map((node) => node.mastery));
  }, [rootNodes]);

  // Determine if we're at root level (showing strands)
  const isAtRoot = activePath.length === 0;
  const levelLabel = isAtRoot ? "Strands" : (
    activePath.length === 1 ? "Topics" : "Subtopics"
  );

  if (!token) return <p className="text-sm text-slate-500">Please login to view syllabus overview.</p>;
  if (loading) return <p className="text-sm text-slate-500">Loading syllabus...</p>;
  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!tree?.context || rootNodes.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        No syllabus data available yet. Go to Syllabus Settings and save your selection.
      </p>
    );
  }

  return (
    <div className="w-full text-slate-800">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
        <div className="flex-1">
          <h1 className="text-xl font-bold tracking-tight md:text-2xl">{title}</h1>
          {isAtRoot && (
            <div className="mt-2 flex items-center gap-3">
              <span className="text-sm text-slate-500">Overall Progress:</span>
              <div className="w-32">
                <MasteryBar ratio={overallMastery} size="sm" />
              </div>
              <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${getMasteryColor(overallMastery).bg} ${getMasteryColor(overallMastery).text}`}>
                {getMasteryStatus(overallMastery)}
              </span>
            </div>
          )}
        </div>
        {activePath.length > 0 && (
          <button
            onClick={handleReturn}
            className="rounded-xl bg-slate-200 px-3 py-2 font-medium shadow hover:shadow-md active:scale-95 flex items-center gap-1"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
            Back
          </button>
        )}
      </header>

      <main className="mx-auto max-w-6xl px-4 pb-8">
        <AnimatePresence mode="wait">
          {!showContentCard ? (
            <motion.section
              key={`node-view-${activePath.join("/") || "root"}`}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                <div className="mb-5 flex items-center justify-between">
                  <div>
                    <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                      {isAtRoot && (
                        <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-sky-100 text-sky-600">
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                          </svg>
                        </span>
                      )}
                      {levelLabel}
                    </h2>
                    <p className="text-xs text-slate-500 mt-1">
                      {isAtRoot
                        ? "Select a strand to explore topics and track your mastery."
                        : "Select a topic to view content points."}
                    </p>
                  </div>
                  <div className="text-right">
                    <span className="text-xs text-slate-400">
                      {navigationState.currentNodes.length} {navigationState.currentNodes.length === 1 ? 'item' : 'items'}
                    </span>
                  </div>
                </div>

                {/* Mastery Legend */}
                {isAtRoot && (
                  <div className="mb-5 flex flex-wrap gap-3 text-xs">
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-3 rounded-full bg-slate-200"></span>
                      Not Started
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-3 rounded-full bg-red-300"></span>
                      Beginning (&lt;30%)
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-3 rounded-full bg-amber-300"></span>
                      Developing (30-59%)
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-3 rounded-full bg-sky-400"></span>
                      Progressing (60-79%)
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-3 rounded-full bg-green-400"></span>
                      Mastered (80%+)
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
                  {navigationState.currentNodes.map((node) => (
                    <Bubble
                      key={node.id}
                      size={140}
                      ratio={node.mastery}
                      onClick={() => setActivePath((prev) => [...prev, node.id])}
                      label={node.id}
                      subLabel={node.name}
                      className="bg-white"
                    />
                  ))}
                </div>
              </div>
            </motion.section>
          ) : (
            <motion.section
              key={`content-card-${navigationState.activeNode?.id || "none"}`}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                <div className="mb-5">
                  <div className="flex items-center justify-between">
                    <h2 className="text-lg font-semibold text-slate-800 flex items-center gap-2">
                      <span className="inline-flex items-center justify-center w-6 h-6 rounded-full bg-emerald-100 text-emerald-600">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                        </svg>
                      </span>
                      Content Points
                    </h2>
                    {navigationState.activeNode && (
                      <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${getMasteryColor(navigationState.activeNode.mastery).bg} ${getMasteryColor(navigationState.activeNode.mastery).text}`}>
                        {getMasteryStatus(navigationState.activeNode.mastery)}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    {navigationState.activeNode ? `Learning objectives for "${navigationState.activeNode.name}"` : ""}
                  </p>
                  {navigationState.activeNode && (
                    <div className="mt-3">
                      <MasteryBar ratio={navigationState.activeNode.mastery} />
                    </div>
                  )}
                </div>
                <div className="space-y-3">
                  {(navigationState.activeNode?.contentPoints || []).map((point, idx) => {
                    const colors = getMasteryColor(point.mastery);
                    return (
                      <div
                        key={`${navigationState.activeNode?.id || "cp"}-${idx}`}
                        className={`rounded-xl border p-4 transition-colors ${colors.bg} border-slate-200`}
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex-1">
                            <div className="text-sm text-slate-800 font-medium">{point.label || "N/A"}</div>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className={`text-xs font-semibold ${colors.text}`}>
                              {Math.round(clamp01(point.mastery) * 100)}%
                            </span>
                            <div
                              className="w-3 h-3 rounded-full"
                              style={{ backgroundColor: colors.fill }}
                            />
                          </div>
                        </div>
                        <div className="mt-2">
                          <MasteryBar ratio={point.mastery} size="sm" />
                        </div>
                      </div>
                    );
                  })}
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
