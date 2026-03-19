import React, { useEffect, useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

// Compute a simple arithmetic mean and safely handle empty arrays.
const average = (values: number[]) => {
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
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
    function onUpdated() {
      setActivePath([]);
      void loadTree();
    }
    window.addEventListener("syllabus-settings-updated", onUpdated as any);
    return () => window.removeEventListener("syllabus-settings-updated", onUpdated as any);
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
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-6">
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{title}</h1>
        {activePath.length > 0 && (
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
          {!showContentCard ? (
            <motion.section
              key={`node-view-${activePath.join("/") || "root"}`}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
            >
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm md:p-6">
                <div className="mb-4">
                  <h2 className="text-lg font-semibold text-slate-800">Syllabus Levels</h2>
                  <p className="text-xs text-slate-500">Select a node to drill down to content points.</p>
                </div>
                <div className="grid grid-cols-2 place-items-center gap-6 sm:grid-cols-3 md:grid-cols-4">
                  {navigationState.currentNodes.map((node) => (
                    <Bubble
                      key={node.id}
                      size={160}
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
                <div className="mb-4">
                  <h2 className="text-lg font-semibold text-slate-800">Content Points</h2>
                  <p className="text-xs text-slate-500">
                    {navigationState.activeNode ? `Showing all content points for ${navigationState.activeNode.name}.` : ""}
                  </p>
                </div>
                <div className="space-y-3">
                  {(navigationState.activeNode?.contentPoints || []).map((point, idx) => (
                    <div key={`${navigationState.activeNode?.id || "cp"}-${idx}`} className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                      <div className="text-sm text-slate-800">{point.label || "N/A"}</div>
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
