import React, { useEffect, useState, useMemo } from "react";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  CartesianGrid,
  BarChart,
  XAxis,
  YAxis,
  Bar,
  Legend,
} from "recharts";
import {
  Edit3,
  Save,
  User,
  BarChart3,
  Settings,
  Trophy,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Type,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { TrendingUp } from "lucide-react";
import DashboardApp from "./DashboardApp";
import LoginCalendar from "@/components/LoginCalendar"

// ====================
// Base Config
// ====================
const API_BASE = (import.meta as any).env?.VITE_API_BASE || "/api";
const PIE_COLORS = ["#3DADFF", "#F24822"];
// ====================
// Motivational Messages
// ====================
type Motivation = { title: string; subtitle: string };

const MESSAGES: Motivation[] = [
  {
    title: "You’re doing great!",
    subtitle: "Stay consistent and keep up your excellent progress in math learning."
  },
  {
    title: "Keep it up! 🚀",
    subtitle: "Every problem you solve makes you stronger. You're improving every day!"
  },
  {
    title: "Amazing effort! 🌟",
    subtitle: "Your dedication is paying off — math mastery takes time and you're on the right track."
  },
  {
    title: "You're growing fast! 📈",
    subtitle: "Small steps every day lead to big achievements. Keep going!"
  },
  {
    title: "Great progress! 💪",
    subtitle: "Learning isn't always easy, but you're doing it. Stay focused and keep believing in yourself!"
  },
  {
    title: "Math champion in the making 👑",
    subtitle: "Your discipline and curiosity are your superpowers — keep exploring!"
  },
  {
    title: "Proud of you! 🎉",
    subtitle: "Your hard work shows. Stay motivated and keep shining!"
  }
];

// ====================
// Main Component
// ====================
const DashboardView: React.FC = () => {
  const [activeTab, setActiveTab] = useState<"overview" | "user" | "achievements">("overview");
  const [userSubTab, setUserSubTab] = useState<"profile" | "settings">("profile");
  const [motivation, setMotivation] = useState<Motivation>(MESSAGES[0]);
  const [themeColor, setThemeColor] = useState(localStorage.getItem("themeColor") || "blue");
  const [profile, setProfile] = useState<any | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [edit, setEdit] = useState<any>({
    username: "",
    email: "",
    school: "",
    age: "",
    grade_level: null,
  });
  const [curriculum, setCurriculum] = useState("AC");
  const [modules, setModules] = useState<any[]>([]);
  const [overallAccuracy, setOverallAccuracy] = useState<number | null>(null);
  const [expandedModule, setExpandedModule] = useState<number | null>(null);
  const [moduleConcepts, setModuleConcepts] = useState<Record<number, any[]>>({});
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [loginDates, setLoginDates] = useState<Set<string>>(new Set());
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  // Avatar
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  useEffect(() => {
     const stored = localStorage.getItem("token");
     if (stored !== token) setToken(stored || "");
  }, []);
  useEffect(() => {
    const saved = localStorage.getItem("user_avatar");
    if (saved) setAvatarUrl(saved);
  }, []);
  const handleAvatarUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = () => {
        const imageData = reader.result as string;
        setAvatarUrl(imageData);
        localStorage.setItem("user_avatar", imageData);
      };
      reader.readAsDataURL(file);
    }
  };
  // Pick a random motivational message on every refresh
  useEffect(() => {
    const idx = Math.floor(Math.random() * MESSAGES.length);
    setMotivation(MESSAGES[idx]);
  }, []);
  
  useEffect(() => {
    function syncToken() {
      const newToken = localStorage.getItem("token") || "";
      if (newToken !== token) {
        setToken(newToken);
      }
    }

    window.addEventListener("storage", syncToken);
    window.addEventListener("auth-token-updated", syncToken as any);
    return () => {
      window.removeEventListener("storage", syncToken);
      window.removeEventListener("auth-token-updated", syncToken as any);
    };
  }, [token]);


  // Load Profile
  async function reloadProfile() {
    try {
      const r = await fetch(`${API_BASE}/profile`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const d = await r.json();
      if (d.ok) {
        setProfile(d.profile);
        setEdit({
          username: d.profile?.username || "",
          email: d.profile?.email || "",
          school: d.profile?.school || "",
          age: d.profile?.age ?? "",
          grade_level: d.profile?.grade_level ?? null,
        });
        setCurriculum(d.profile?.curriculum || "AC");
        if (d.profile?.grade_level)
          void fetchLearningData(d.profile.grade_level, d.profile.curriculum || curriculum);
      }
    } catch (e) {
      console.error("loadProfile failed", e);
    }
  }
  useEffect(() => { if (token) void reloadProfile(); }, [token]);
  
  useEffect(() => {
      async function loadLoginDates() {
        try {
          const r = await fetch(`${API_BASE}/dashboard/logins`, {
            headers: { Authorization: `Bearer ${token}` }
          });
          const d = await r.json();
          if (d.ok && Array.isArray(d.dates)) {
            const normalized = d.dates
              .map((s: string) => new Date(s + "T00:00:00"))
              .map(dt => dt.toLocaleDateString("en-CA")); // 'YYYY-MM-DD'
            setLoginDates(new Set(normalized));
          }
        } catch (e) {
          console.error("Failed to load login dates", e);
        }
      }

      if (token) loadLoginDates();
    }, [token]);

  // Save Profile
  async function saveProfile() {
    try {
      const payload = {
        username: edit.username || null,
        email: edit.email || null,
        school: edit.school || null,
        age: edit.age ? Number(edit.age) : null,
        grade_level: edit.grade_level ? Number(edit.grade_level) : null,
        curriculum: curriculum || null,
      };

      const r = await fetch(`${API_BASE}/profile`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });
      const d = await r.json();
      if (d.ok) {
        const updated = { ...profile, ...payload };
        setProfile(updated);
        setEditMode(false);
        if (updated.grade_level)
          void fetchLearningData(updated.grade_level, updated.curriculum || curriculum);
        try { window.dispatchEvent(new Event('profile-updated')); } catch {}
        try { sessionStorage.removeItem('practice_cache_v1'); } catch {}
        try { window.location.reload(); } catch {}
      }
    } catch (e) {
      console.error("Failed to save profile:", e);
    }
  }

  // Listen profile-updated event from ProfileDialog or other places to reload immediately
  useEffect(() => {
    function onProfileUpdated() { if (token) void reloadProfile(); }
    window.addEventListener('profile-updated', onProfileUpdated as any);
    return () => window.removeEventListener('profile-updated', onProfileUpdated as any);
  }, [token]);

  // Load Learning Data
  async function fetchLearningData(gradeLevel: number, curriculumCode: string) {
    try {
      const r = await fetch(
        `${API_BASE}/dashboard/modules?year=${gradeLevel}&curriculum=${encodeURIComponent(curriculumCode)}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      const d = await r.json();
      const items = d.items || [];
      setModules(items);
      if (typeof d.mastery !== "undefined" && d.mastery !== null) {
        setOverallAccuracy(Math.round(Number(d.mastery) * 100));
        return;
      }
      if (items.length > 0) {
        const avg = items.reduce((sum: number, m: any) => sum + (Number(m.mastery) || 0), 0) / items.length;
        setOverallAccuracy(Math.round(avg * 100));
      } else {
        setOverallAccuracy(null);
      }
    } catch (e) {
      console.error("Failed to load learning data:", e);
    }
  }

  // Load Achievements (from backend)
  async function loadAchievements() {
    if (!token) return;
    try {
      const r = await fetch(`${API_BASE}/achievements`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const d = await r.json();
      if (d && d.ok && Array.isArray(d.items)) {
        setAchievements(d.items as Achievement[]);
      }
    } catch (e) {
      console.error("Failed to load achievements:", e);
    }
  }

  // Live refresh hooks: update modules and achievements on updates/focus/visibility
  useEffect(() => {
    function refreshLearning() {
      const grade = profile?.grade_level;
      const cur = profile?.curriculum || curriculum;
      if (grade) void fetchLearningData(grade, cur);
    }
    function refreshAchievements() {
      void loadAchievements();
    }
    const onLearning = () => { refreshLearning(); refreshAchievements(); };
    const onPractice = () => { refreshAchievements(); };
    const onChat = () => { refreshAchievements(); };
    const onFocus = () => { refreshLearning(); refreshAchievements(); };
    const onVisible = () => {
      if (document.visibilityState === "visible") { refreshLearning(); refreshAchievements(); }
    };
    window.addEventListener("learning-data-updated", onLearning as EventListener);
    window.addEventListener("practice-history-updated", onPractice as EventListener);
    window.addEventListener("chat-history-updated", onChat as EventListener);
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener("learning-data-updated", onLearning as EventListener);
      window.removeEventListener("practice-history-updated", onPractice as EventListener);
      window.removeEventListener("chat-history-updated", onChat as EventListener);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [profile?.grade_level, profile?.curriculum, curriculum, token]);

  // Initial achievements load when token ready
  useEffect(() => {
    if (token) void loadAchievements();
  }, [token]);

  // Expand Module
  async function toggleModuleDetails(moduleId: number) {
    if (expandedModule === moduleId) {
      setExpandedModule(null);
      return;
    }
    setExpandedModule(moduleId);
    if (moduleConcepts[moduleId]) return;

    try {
      const r = await fetch(`${API_BASE}/dashboard/concepts?module_id=${moduleId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const d = await r.json();
      setModuleConcepts((prev) => ({ ...prev, [moduleId]: d.items || [] }));
    } catch (e) {
      console.error("Failed to load concepts:", e);
    }
  }

  const pieData =
    overallAccuracy == null
      ? [
          { name: "Correct", value: 0 },
          { name: "Incorrect", value: 100 },
        ]
      : [
          { name: "Correct", value: overallAccuracy },
          { name: "Incorrect", value: 100 - overallAccuracy },
        ];

  const pageVariants = {
    initial: { opacity: 0, x: 40 },
    animate: { opacity: 1, x: 0 },
    exit: { opacity: 0, x: -40 },
  };

  return (
    <div
      className="min-h-screen overflow-y-auto text-slate-800 p-8 space-y-8 transition-all duration-700"
      style={{
        backgroundImage:
          themeColor === "blue"
            ? "linear-gradient(to bottom right, #EAF6FF, #F7FAFC, #ffffff)"
            : themeColor === "green"
            ? "linear-gradient(to bottom right, #E8FDF5, #F9FFFA, #ffffff)"
            : "linear-gradient(to bottom right, #F5E8FF, #FBF8FF, #ffffff)",
      }}
    >
      {/* Header */}
    <header className="px-5 py-5 border-b border-white/40 bg-white/40 backdrop-blur-xl shadow rounded-2xl flex justify-between items-center">
      {/* Left: welcome message */}
      <h1 className="text-lg font-bold text-slate-900">
         <span className="text-[#3DADFF]">Welcome back, </span>
         {profile?.username || "Student"} 👋
      </h1>

      {/* Right: user info + avatar */}
      <div className="flex items-center gap-4">
         {/* Username + email */}
         <div className="hidden sm:flex flex-col text-right">
            <span className="text-sm font-semibold text-slate-800">
              {profile?.username || "Student"}
            </span>
            <span className="text-xs text-slate-500">
              {profile?.email || "—"}
            </span>
         </div>
         {/* Avatar upload */}
         <label
            htmlFor="avatar-upload"
            className="relative w-11 h-11 rounded-full bg-white/70 backdrop-blur flex items-center justify-center border border-white/60 shadow-[0_10px_30px_rgba(0,0,0,0.07)] cursor-pointer overflow-hidden group"
            title="Click to change avatar"
         >
            {avatarUrl ? (
              <img
                src={avatarUrl}
                alt="Avatar"
                className="w-full h-full object-cover rounded-full transition-transform duration-200 group-hover:scale-105"
              />
            ) : (
              <User className="w-5 h-5 text-[#3DADFF]" />
        )}
        <input
            id="avatar-upload"
            type="file"
            accept="image/*"
            className="hidden"
            onChange={handleAvatarUpload}
        />
        <div className="absolute -bottom-1 -right-1 w-4 h-4 rounded-full bg-gradient-to-br from-[#3DADFF] to-[#7CCFFF] border border-white shadow" />
       </label>
      </div>
    </header>

      {/* Hero Banner */}
      <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="rounded-2xl bg-gradient-to-r from-[#3DADFF] via-[#66C2FF] to-[#A8E0FF] text-white shadow px-6 py-5 flex justify-between items-center"
      >
        <div>
          <h2 className="text-base font-semibold">{motivation.title}</h2>
          <p className="text-xs text-white/90">
             {motivation.subtitle}
          </p>
        </div>
        <motion.div
           animate={{ y: [-2, 2, -2] }}
           transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
      >
         <TrendingUp className="w-10 h-10 text-white/90 drop-shadow-lg" strokeWidth={2.2} />
      </motion.div>
    </motion.section>

      {/* Tabs */}
      <div className="flex gap-3">
        <Tab label="Learning Overview" icon={<BarChart3 className="w-4 h-4" />} active={activeTab === "overview"} onClick={() => setActiveTab("overview")} />
        <Tab label="Achievements" icon={<Trophy className="w-4 h-4" />} active={activeTab === "achievements"} onClick={() => setActiveTab("achievements")} />
        <TabDropdown
          label="User Menu"
          icon={<User className="w-4 h-4" />}
          options={[
            { key: "profile", label: "My Profile" },
            { key: "settings", label: "Settings" },
          ]}
          activeKey={userSubTab}
          onSelect={(key) => {
            setActiveTab("user");
            setUserSubTab(key as any);
          }}
        />
      </div>

      {/* Animated Pages */}
      <AnimatePresence mode="wait">
        {activeTab === "overview" && (
          <motion.div key="overview" variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.4 }}>
            <OverviewSection 
               modules={modules}
               profile={profile}
               loginDates={loginDates}
            />
    
          </motion.div>
        )}
        {activeTab === "achievements" && (
          <motion.div key="achievements" variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.4 }}>
            <AchievementsSection achievements={achievements} />
          </motion.div>
        )}
        {activeTab === "user" && (
          <motion.div key={userSubTab} variants={pageVariants} initial="initial" animate="animate" exit="exit" transition={{ duration: 0.4 }}>
            {userSubTab === "profile" ? (
              <ProfileSection {...{ profile, editMode, edit, setEditMode, setEdit, curriculum, setCurriculum, saveProfile }} />
            ) : (
              <SettingsSection themeColor={themeColor} setThemeColor={setThemeColor} />
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

// ====================
// Reusable Tabs
// ====================
const Tab = ({ label, icon, active, onClick }: any) => (
  <button
    onClick={onClick}
    className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition ${
      active ? "bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF] text-white shadow" : "bg-white/70 text-slate-700 border border-white/60 hover:bg-white"
    }`}
  >
    {icon}
    {label}
  </button>
);

const TabDropdown = ({ label, icon, options, activeKey, onSelect }: any) => {
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-white/70 text-slate-700 border border-white/60 hover:bg-white"
      >
        {icon}
        {label}
        {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
      </button>
      {open && (
        <div className="absolute mt-2 bg-white/90 backdrop-blur border border-white/60 shadow rounded-lg z-20 min-w-[140px]">
          {options.map((opt: any) => (
            <div
              key={opt.key}
              onClick={() => {
                onSelect(opt.key);
                setOpen(false);
              }}
              className={`px-3 py-2 text-sm cursor-pointer ${
                activeKey === opt.key ? "bg-[#E6F3FF] text-[#3DADFF]" : "hover:bg-slate-100"
              }`}
            >
              {opt.label}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

// ====================
// Achievement Data Types & Mock Data
// ====================
type Achievement = {
  id: string;
  name: string;
  description: string;
  type: 'normal' | 'hidden';
  achieved: boolean;
  icon?: string; // emoji or icon name (optional, will be replaced with images)
  color: string; // color when achieved
  category: string;
  achievedDate?: string;
  imageUrl?: string; // for future image implementation
  level?: number; // for achievements with different completion levels (1%, 50%, 100%)
  baseId?: string; // for grouping achievements with same base (e.g., "done_and_dusted")
  currentLevel?: number; // current progress level for dynamic image selection
};

const MOCK_ACHIEVEMENTS: Achievement[] = [
  // Done and Dust-ed (module completion) - single achievement with dynamic image
  {
    id: 'done_and_dusted',
    name: 'Done and Dust-ed',
    description: 'Complete modules - Next milestone: 50% completion, Ultimate goal: 100% completion',
    type: 'normal',
    achieved: false,
    color: 'from-green-400 to-green-600',
    category: 'Module',
    baseId: 'done_and_dusted',
    currentLevel: 1 // 1% level - very easy to achieve by completing one module
  },
  // Level Cleared (topic completion) - single achievement with dynamic image
  {
    id: 'level_cleared',
    name: 'Level Cleared',
    description: 'Complete topics - Next milestone: 50% completion, Ultimate goal: 100% completion',
    type: 'normal',
    achieved: false,
    color: 'from-blue-400 to-blue-600',
    category: 'Topic',
    baseId: 'level_cleared',
    currentLevel: 1 // 1% level - very easy to achieve by completing one topic
  },
  // Zero to Hero (object completion) - single achievement with dynamic image
  {
    id: 'zero_to_hero',
    name: 'Zero to Hero',
    description: 'Complete objects - Next milestone: 50% completion, Ultimate goal: 100% completion',
    type: 'normal',
    achieved: false,
    color: 'from-purple-400 to-purple-600',
    category: 'Object',
    baseId: 'zero_to_hero',
    currentLevel: 1 // 1% level - very easy to achieve by completing one object
  },
  // Ask the Algebro (AI conversation) - progression achievement with levels
  {
    id: 'ask_the_algebro',
    name: 'Ask the Algebro',
    description: 'Have conversations with AI - Next milestone: 20 conversations',
    type: 'normal',
    achieved: false,
    color: 'from-indigo-400 to-indigo-600',
    category: 'AI Chat',
    baseId: 'ask_the_algebro',
    currentLevel: 1
  },
  // Single achievements
  {
    id: 'daily_driver',
    name: 'Daily Driver',
    description: 'Login 5 days within 7 days',
    type: 'normal',
    achieved: false,
    color: 'from-orange-400 to-orange-600',
    category: 'Consistency'
  },
  {
    id: 'count_me_in',
    name: 'Count me in',
    description: 'Complete your first login',
    type: 'normal',
    achieved: false,
    color: 'from-yellow-400 to-yellow-600',
    category: 'Getting Started'
  },
  // Decimal Point Perfect (100% accuracy achievement)
  {
    id: 'decimal_point_perfect',
    name: 'Decimal Point Perfect',
    description: 'Perfect mastery - Achieve 100% accuracy in practice',
    type: 'normal',
    achieved: false,
    color: 'from-emerald-400 to-emerald-600',
    category: 'Practice'
  },
  // Not Obtuse Anymore (high accuracy achievement)  
  {
    id: 'not_obtuse_anymore',
    name: 'Not Obtuse Anymore',
    description: 'Good progress - Achieve high accuracy in practice',
    type: 'normal',
    achieved: false,
    color: 'from-teal-400 to-teal-600',
    category: 'Practice'
  },
  // Hidden achievements
  {
    id: 'the_outlier',
    name: 'The Outlier',
    description: 'Challenge worksheet not for your year level (Hidden Achievement)',
    type: 'hidden',
    achieved: false,
    color: 'from-red-400 to-red-600',
    category: 'Special'
  },
  {
    id: 'the_bounce_back',
    name: 'The Bounce Back',
    description: 'Return to learning after days away (Hidden Achievement)',
    type: 'hidden',
    achieved: false,
    color: 'from-cyan-400 to-cyan-600',
    category: 'Special'
  },
  // Almost There (accuracy achievement - specific state) 
  {
    id: 'almost_there',
    name: 'Almost There',
    description: 'Good progress - Achieve >50% accuracy in practice (Hidden Achievement)',
    type: 'hidden',
    achieved: false,
    color: 'from-amber-400 to-amber-600',
    category: 'Special'
  },
  // Factor Zero (accuracy achievement - specific state)
  {
    id: 'factor_zero',
    name: 'Factor Zero',
    description: 'Just getting started - Begin practicing with 0% accuracy (Hidden Achievement)',
    type: 'hidden',
    achieved: false,
    color: 'from-slate-400 to-slate-600',
    category: 'Special'
  },
  // Master of the Universe (ultimate achievement - complete all achievements)
  {
    id: 'master_of_the_universe',
    name: 'Master of the Universe',
    description: 'Complete all achievements (including normal and hidden)',
    type: 'normal',
    achieved: false,
    color: 'from-violet-400 to-purple-600',
    category: 'Ultimate'
  }
];

// ====================
// Achievement Celebration Animation Component
// ====================
function AchievementCelebration({ 
  achievement, 
  onComplete 
}: { 
  achievement: Achievement | null; 
  onComplete: () => void; 
}) {
  if (!achievement) return null;

  // Get simplified description without progress conditions
  const getSimpleDescription = (achievement: Achievement) => {
    let description = achievement.description.replace(' (Hidden Achievement)', '');
    
    // For hidden achievements, show a generic message
    if (achievement.type === 'hidden') {
      return 'Hidden achievement unlocked!';
    }
    
    // Remove progress conditions for completion-based achievements
    if (achievement.baseId) {
      switch (achievement.baseId) {
        case 'done_and_dusted':
          return 'Complete modules';
        case 'level_cleared':
          return 'Complete topics';
        case 'zero_to_hero':
          return 'Complete objects';
        case 'ask_the_algebro':
          return 'Have conversations with AI';
        default:
          return description.split(' - ')[0]; // Take only the part before " - "
      }
    }
    
    return description;
  };

  // Get image path for level-based achievements (same logic as in other components)
  const getImagePath = (achievement: Achievement) => {
    const basePath = '/images/achievement_icon/';
    
    if (achievement.baseId && achievement.currentLevel) {
      // For completion achievements with levels, show _0.png if not achieved, level-specific if achieved
      if (achievement.achieved) {
        return `${basePath}${achievement.name}_${achievement.currentLevel}.png`;
      } else {
        return `${basePath}${achievement.name}_0.png`;
      }
    }
    
    // For regular achievements, use achieved state (1 for achieved, 0 for not achieved)
    const achievedState = achievement.achieved ? '1' : '0';
    return `${basePath}${achievement.name}_${achievedState}.png`;
  };

  // Confetti particles
  const confettiCount = 50;
  const confettiParticles = Array.from({ length: confettiCount }, (_, i) => i);

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 z-[100] flex items-center justify-center bg-black/30 backdrop-blur-sm"
        onAnimationComplete={() => {
          setTimeout(onComplete, 3000); // Auto close after 3 seconds
        }}
      >
        {/* Confetti/Fireworks Effect */}
        {confettiParticles.map((particle) => (
          <motion.div
            key={particle}
            initial={{
              x: 0,
              y: 0,
              scale: 0,
              opacity: 1,
            }}
            animate={{
              x: (Math.random() - 0.5) * 800,
              y: (Math.random() - 0.5) * 600,
              scale: Math.random() * 2 + 0.5,
              opacity: 0,
              rotate: Math.random() * 360,
            }}
            transition={{
              duration: 2,
              delay: Math.random() * 0.5,
              ease: "easeOut",
            }}
            className="absolute w-3 h-3 rounded-full"
            style={{
              backgroundColor: `hsl(${Math.random() * 360}, 70%, 60%)`,
              left: '50%',
              top: '50%',
            }}
          />
        ))}

        {/* Central Achievement Icon - doubled size again (from 32 to 64) */}
        <motion.div
          initial={{ scale: 0, rotate: -180 }}
          animate={{ scale: 1, rotate: 0 }}
          transition={{
            type: "spring",
            stiffness: 200,
            damping: 15,
            duration: 0.8,
          }}
          className="relative z-10 flex flex-col items-center"
        >
          <div className="w-64 h-64 flex items-center justify-center">
            <img 
              src={getImagePath(achievement)}
              alt={achievement.name}
              className="w-full h-full object-contain"
              onError={(e) => {
                const target = e.target as HTMLElement;
                target.style.display = 'none';
                const parent = target.parentElement!;
                const fallback = document.createElement('div');
                fallback.className = 'w-40 h-40 bg-white/20 rounded-lg flex items-center justify-center';
                fallback.innerHTML = `<span class="text-slate-600 font-bold text-4xl">${achievement.name.charAt(0)}</span>`;
                parent.appendChild(fallback);
              }}
            />
          </div>

          {/* Achievement Text */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5, duration: 0.5 }}
            className="text-center mt-6"
          >
            <div className="bg-white/90 backdrop-blur-md rounded-xl p-4 shadow-lg">
              <h3 className="text-xl font-bold text-slate-800 mb-2">🎉 Achievement Unlocked!</h3>
              <p className="text-lg font-semibold text-slate-700">{achievement.name}</p>
              <p className="text-sm text-slate-600 mt-1">{getSimpleDescription(achievement)}</p>
            </div>
          </motion.div>
        </motion.div>

        {/* Sparkle effects */}
        {[...Array(8)].map((_, i) => (
          <motion.div
            key={`sparkle-${i}`}
            initial={{ scale: 0, opacity: 1 }}
            animate={{
              scale: [0, 1, 0],
              opacity: [0, 1, 0],
            }}
            transition={{
              duration: 1.5,
              delay: i * 0.2,
              repeat: Infinity,
              repeatDelay: 2,
            }}
            className="absolute w-2 h-2 bg-yellow-400 rounded-full"
            style={{
              left: `${45 + Math.cos((i * Math.PI) / 4) * 150}%`,
              top: `${45 + Math.sin((i * Math.PI) / 4) * 150}%`,
            }}
          />
        ))}
      </motion.div>
    </AnimatePresence>
  );
}

// ====================
// Achievements Section
// ====================
function AchievementsSection({ achievements }: { achievements: Achievement[] }) {
  const [selectedAchievement, setSelectedAchievement] = useState<Achievement | null>(null);
  const [expandedView, setExpandedView] = useState(false);
  const [celebratingAchievement, setCelebratingAchievement] = useState<Achievement | null>(null);

  // Prefer backend items; fallback to mock if empty
  const visibleAchievements = (Array.isArray(achievements) && achievements.length ? achievements : MOCK_ACHIEVEMENTS);

  const achievedCount = visibleAchievements.filter(a => a.achieved).length;
  // Include all achievements (both normal and hidden) in total count
  const totalCount = visibleAchievements.length;

  // Detect newly unlocked achievements to trigger celebration
  const prevAchRef = React.useRef<Map<string, boolean>>(new Map());
  const firstLoadRef = React.useRef(true);
  useEffect(() => {
    const map = prevAchRef.current;
    if (firstLoadRef.current) {
      map.clear();
      visibleAchievements.forEach(a => map.set(a.id, !!a.achieved));
      firstLoadRef.current = false;
      return;
    }
    let newly: Achievement | null = null;
    for (const a of visibleAchievements) {
      const prev = map.get(a.id);
      if (a.achieved && prev === false) { newly = a; break; }
    }
    visibleAchievements.forEach(a => map.set(a.id, !!a.achieved));
    if (newly) setCelebratingAchievement(newly);
  }, [achievements]);

  return (
    <motion.section 
      initial={{ opacity: 0, y: 10 }} 
      animate={{ opacity: 1, y: 0 }} 
      transition={{ duration: 0.25 }} 
      className="rounded-2xl bg-white/60 border border-white/50 backdrop-blur-xl p-6 shadow space-y-6"
    >
      {/* Header */}
      <div className="flex justify-between items-center">
        <div className="flex items-center gap-3">
          <Trophy className="w-6 h-6 text-[#3DADFF]" />
          <div>
            <h3 className="text-lg font-semibold text-slate-800">Achievements</h3>
            <p className="text-sm text-slate-500">{achievedCount} of {totalCount} unlocked</p>
          </div>
        </div>
        <button
          onClick={() => setExpandedView(!expandedView)}
          className="flex items-center gap-2 px-4 py-2 rounded-lg bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF] text-white text-sm font-medium hover:scale-105 transition-transform"
        >
          {expandedView ? 'Collapse' : 'View All'}
          {expandedView ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
      </div>

      {/* Progress Bar */}
      <div className="space-y-2">
        <div className="flex justify-between text-sm">
          <span className="text-slate-600">Progress</span>
          <span className="text-slate-800 font-medium">{Math.round((achievedCount / totalCount) * 100)}%</span>
        </div>
        <div className="w-full h-3 bg-slate-200 rounded-full overflow-hidden">
          <motion.div 
            className="h-full bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF]"
            initial={{ width: 0 }}
            animate={{ width: `${(achievedCount / totalCount) * 100}%` }}
            transition={{ duration: 1, delay: 0.3 }}
          />
        </div>
      </div>

      {!expandedView ? (
        /* Compact Preview */
        <div className="space-y-4">
          <h4 className="text-sm font-semibold text-slate-700">Recent Achievements</h4>
          <div className="grid grid-cols-6 gap-6">
            {visibleAchievements.slice(0, 6).map((achievement) => (
              <AchievementBadge 
                key={achievement.id}
                achievement={achievement}
                onClick={() => setSelectedAchievement(achievement)}
                size="small"
              />
            ))}
          </div>
          {visibleAchievements.length > 6 && (
            <p className="text-xs text-slate-500 text-center">
              +{visibleAchievements.length - 6} more achievements available
            </p>
          )}
        </div>
      ) : (
        /* Expanded View */
        <div className="space-y-6">
          <h4 className="text-sm font-semibold text-slate-700">All Achievements</h4>
          <div className="grid grid-cols-6 gap-8">
            {visibleAchievements.map((achievement) => (
              <AchievementBadge 
                key={achievement.id}
                achievement={achievement}
                onClick={() => setSelectedAchievement(achievement)}
                size="large"
              />
            ))}
          </div>
        </div>
      )}

      {/* Achievement Detail Modal */}
      <AnimatePresence>
        {selectedAchievement && (
          <AchievementModal 
            achievement={selectedAchievement}
            onClose={() => setSelectedAchievement(null)}
          />
        )}
      </AnimatePresence>

      {/* Achievement Celebration Animation */}
      <AchievementCelebration 
        achievement={celebratingAchievement}
        onComplete={() => setCelebratingAchievement(null)}
      />
    </motion.section>
  );
}

// ====================
// Achievement Badge Component
// ====================
function AchievementBadge({ 
  achievement, 
  onClick, 
  size = 'small' 
}: { 
  achievement: Achievement; 
  onClick: () => void; 
  size: 'small' | 'large';
}) {
  const isSmall = size === 'small';
  const badgeSize = isSmall ? 'w-32 h-32' : 'w-40 h-40'; // 放大两倍 (从16->32, 20->40)
  
  // Generate image path for level-based achievements
  const getImagePath = (achievement: Achievement) => {
    const basePath = '/images/achievement_icon/';
    
    if (achievement.baseId && achievement.currentLevel) {
      // For completion achievements with levels, show _0.png if not achieved, level-specific if achieved
      if (achievement.achieved) {
        return `${basePath}${achievement.name}_${achievement.currentLevel}.png`;
      } else {
        return `${basePath}${achievement.name}_0.png`;
      }
    }
    
    // For regular achievements, use achieved state (1 for achieved, 0 for not achieved)
    const achievedState = achievement.achieved ? '1' : '0';
    return `${basePath}${achievement.name}_${achievedState}.png`;
  };
  
  return (
    <motion.div
      whileHover={{ scale: 1.05 }}
      whileTap={{ scale: 0.95 }}
      className={`relative cursor-pointer flex flex-col items-center ${isSmall ? 'p-1' : 'p-2'}`}
      onClick={onClick}
    >
      <div className={`${badgeSize} flex items-center justify-center transition-all duration-300`}>
        {/* Hidden achievement display logic */}
        {achievement.type === 'hidden' && !achievement.achieved ? (
          // Unachieved hidden: circular frame with question mark (half size)
          <div className={`${isSmall ? 'w-16 h-16' : 'w-20 h-20'} rounded-full flex items-center justify-center bg-slate-400`}>
            <span className={`text-white font-bold ${isSmall ? 'text-lg' : 'text-xl'}`}>
              ?
            </span>
          </div>
        ) : achievement.type === 'hidden' && achievement.achieved ? (
          // Achieved hidden: square frame with image
          <div className="w-full h-full rounded-lg overflow-hidden">
            <img 
              src={getImagePath(achievement)} 
              alt={achievement.name}
              className="w-full h-full object-contain"
              onError={(e) => {
                // Fallback to placeholder if image fails to load
                e.currentTarget.style.display = 'none';
                const placeholder = e.currentTarget.nextElementSibling as HTMLElement;
                if (placeholder) placeholder.style.display = 'flex';
              }}
            />
            
            {/* Fallback placeholder for hidden achieved */}
            <div 
              className={`${isSmall ? 'w-20 h-20' : 'w-24 h-24'} bg-white/20 rounded-lg flex items-center justify-center`}
              style={{ display: 'none' }}
            >
              <span className={`text-slate-600 font-bold ${isSmall ? 'text-base' : 'text-lg'}`}>
                {achievement.name.charAt(0)}
              </span>
            </div>
          </div>
        ) : (
          // Normal achievements: no frame, just image
          <>
            <img 
              src={getImagePath(achievement)} 
              alt={achievement.name}
              className={`w-full h-full object-contain ${achievement.achieved ? 'filter-none' : 'grayscale opacity-50'}`}
              onError={(e) => {
                // Fallback to placeholder if image fails to load
                e.currentTarget.style.display = 'none';
                const placeholder = e.currentTarget.nextElementSibling as HTMLElement;
                if (placeholder) placeholder.style.display = 'flex';
              }}
            />
            
            {/* Fallback placeholder for normal achievements */}
            <div 
              className={`${isSmall ? 'w-20 h-20' : 'w-24 h-24'} bg-white/20 rounded-lg flex items-center justify-center`}
              style={{ display: 'none' }}
            >
              <span className={`text-slate-600 font-bold ${isSmall ? 'text-base' : 'text-lg'}`}>
                {achievement.name.charAt(0)}
              </span>
            </div>
          </>
        )}
      </div>
      
      {/* Removed hidden achievement crystal ball indicator - no longer needed */}
      
      {!isSmall && (
        <p className="text-xs text-center mt-2 text-slate-700 font-medium" style={{
          display: '-webkit-box',
          WebkitLineClamp: 2,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden'
        }}>
          {achievement.name}
        </p>
      )}
    </motion.div>
  );
}

// ====================
// Achievement Detail Modal
// ====================
function AchievementModal({ achievement, onClose }: { achievement: Achievement; onClose: () => void }) {
  // Generate image path for level-based achievements
  const getImagePath = (achievement: Achievement) => {
    const basePath = '/images/achievement_icon/';
    
    if (achievement.baseId && achievement.currentLevel) {
      // For completion achievements with levels, show _0.png if not achieved, level-specific if achieved
      if (achievement.achieved) {
        return `${basePath}${achievement.name}_${achievement.currentLevel}.png`;
      } else {
        return `${basePath}${achievement.name}_0.png`;
      }
    }
    
    // For regular achievements, use achieved state (1 for achieved, 0 for not achieved)
    const achievedState = achievement.achieved ? '1' : '0';
    return `${basePath}${achievement.name}_${achievedState}.png`;
  };

  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <motion.div
        initial={{ scale: 0.8, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        exit={{ scale: 0.8, opacity: 0 }}
        className="bg-white/90 backdrop-blur-xl rounded-2xl p-8 max-w-sm w-full shadow-2xl border border-white/60"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Close button */}
        <div className="flex justify-end mb-4">
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-slate-600 transition-colors"
          >
            <span className="text-xl">×</span>
          </button>
        </div>

        {/* Centered Achievement Icon - quadrupled size (40->80) */}
        <div className="flex justify-center mb-6">
          <div className="w-80 h-80 flex items-center justify-center">
            {/* Hidden achievement display logic */}
            {achievement.type === 'hidden' && !achievement.achieved ? (
              // Unachieved hidden: circular frame with question mark (half size)
              <div className="w-40 h-40 rounded-full flex items-center justify-center bg-slate-400">
                <span className="text-white font-bold text-3xl">?</span>
              </div>
            ) : achievement.type === 'hidden' && achievement.achieved ? (
              // Achieved hidden: square frame with image
              <div className="w-full h-full rounded-lg overflow-hidden">
                <img 
                  src={getImagePath(achievement)} 
                  alt={achievement.name}
                  className="w-full h-full object-contain"
                  onError={(e) => {
                    // Fallback to placeholder if image fails to load
                    e.currentTarget.style.display = 'none';
                    const placeholder = e.currentTarget.nextElementSibling as HTMLElement;
                    if (placeholder) placeholder.style.display = 'flex';
                  }}
                />
                
                {/* Fallback placeholder for hidden achieved */}
                <div 
                  className="w-48 h-48 bg-white/20 rounded-lg flex items-center justify-center"
                  style={{ display: 'none' }}
                >
                  <span className="text-slate-600 font-bold text-5xl">
                    {achievement.name.charAt(0)}
                  </span>
                </div>
              </div>
            ) : (
              // Normal achievements: no frame, just image
              <>
                <img 
                  src={getImagePath(achievement)} 
                  alt={achievement.name}
                  className={`w-full h-full object-contain ${achievement.achieved ? 'filter-none' : 'grayscale opacity-50'}`}
                  onError={(e) => {
                    // Fallback to placeholder if image fails to load
                    e.currentTarget.style.display = 'none';
                    const placeholder = e.currentTarget.nextElementSibling as HTMLElement;
                    if (placeholder) placeholder.style.display = 'flex';
                  }}
                />
                
                {/* Fallback placeholder for normal achievements */}
                <div 
                  className="w-48 h-48 bg-white/20 rounded-lg flex items-center justify-center"
                  style={{ display: 'none' }}
                >
                  <span className="text-slate-600 font-bold text-5xl">
                    {achievement.name.charAt(0)}
                  </span>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Achievement Name - always show for hidden achievements */}
        <h3 className="text-xl font-bold text-slate-800 text-center mb-4">
          {achievement.name}
        </h3>

        {/* Two-line Description */}
        <div className="text-center space-y-2">
          {/* Line 1: Achievement Condition - hide for unachieved hidden achievements */}
          <p className="text-slate-600 text-sm">
            {achievement.type === 'hidden' && !achievement.achieved 
              ? 'Hidden achievement - complete to reveal conditions' 
              : achievement.description.replace(' (Hidden Achievement)', '')
            }
          </p>
          
          {/* Line 2: Status and Date - always show status */}
          <p className={`text-sm font-medium ${
            achievement.achieved ? 'text-green-600' : 'text-slate-500'
          }`}>
            {achievement.achieved 
              ? `Achieved on ${achievement.achievedDate ? new Date(achievement.achievedDate).toLocaleString('en-US', { year: 'numeric', month: 'short', day: '2-digit' }) : 'Unknown date'}`
              : 'Not yet achieved'
            }
          </p>
        </div>
      </motion.div>
    </motion.div>
  );
}

// ====================
// Profile Section
// ====================
function ProfileSection({ profile, editMode, edit, setEditMode, setEdit, curriculum, setCurriculum, saveProfile }: any) {
  return (
    <motion.section initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className="rounded-2xl bg-white/60 border border-white/50 backdrop-blur-xl p-6 shadow">
      <div className="flex justify-between mb-4 items-center">
        <h3 className="text-base font-semibold text-slate-800 flex items-center gap-2">
          <User className="w-5 h-5 text-[#3DADFF]" /> My Profile
        </h3>
        {!editMode ? (
          <button onClick={() => setEditMode(true)} className="flex items-center gap-2 rounded-lg bg-white/70 hover:bg-white text-slate-700 border border-white/80 shadow px-3 py-2 text-xs font-medium">
            <Edit3 className="w-4 h-4 text-[#3DADFF]" /> Edit
          </button>
        ) : (
          <button onClick={saveProfile} className="flex items-center gap-2 rounded-lg bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF] text-white shadow px-3 py-2 text-xs font-semibold hover:scale-[1.02] transition">
            <Save className="w-4 h-4" /> Save
          </button>
        )}
      </div>

      {!editMode ? (
        <div className="grid gap-y-4 gap-x-8 sm:grid-cols-2 text-[14px] text-slate-700">
          <ProfileField label="Name" value={profile?.username || "—"} />
          <ProfileField label="Email" value={profile?.email || "—"} />
          <ProfileField label="School" value={profile?.school || "—"} />
          <ProfileField label="Age" value={profile?.age ?? "—"} />
          <ProfileField label="Year Level" value={profile?.grade_level ? `Year ${profile.grade_level}` : "—"} />
          <ProfileField label="Curriculum" value={profile?.curriculum || curriculum} />
        </div>
      ) : (
        <div className="grid gap-6 sm:grid-cols-2 text-[14px]">
          <EditField label="Name" value={edit.username} onChange={(v: any) => setEdit({ ...edit, username: v })} />
          <EditField label="Email" value={edit.email} onChange={(v: any) => setEdit({ ...edit, email: v })} />
          <EditField label="School" value={edit.school} onChange={(v: any) => setEdit({ ...edit, school: v })} />
          <EditField label="Age" value={edit.age} onChange={(v: any) => setEdit({ ...edit, age: v })} />
          <div>
            <label className="block text-xs text-slate-500 font-medium mb-2">Year Level</label>
            <div className="flex gap-2">
              {[4, 5, 6, 7].map((g) => (
                <button
                  key={g}
                  onClick={() => setEdit({ ...edit, grade_level: g })}
                  className={`px-4 py-2 rounded-lg text-xs font-medium border shadow-inner transition ${
                    edit.grade_level === g
                      ? "bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF] text-white"
                      : "bg-white/70 text-slate-700 border-white/60 hover:bg-white"
                  }`}
                >
                  Year {g}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs text-slate-500 font-medium mb-2">Curriculum</label>
            <select
              value={curriculum}
              onChange={(e) => setCurriculum(e.target.value)}
              className="w-full rounded-lg border border-white/60 bg-white/70 backdrop-blur px-3 py-2 text-slate-800 shadow text-xs font-medium"
            >
              <option value="AC">AC</option>
              <option value="NC">NC</option>
            </select>
          </div>
        </div>
      )}
    </motion.section>
  );
}

// ====================
// Overview Section
// ====================
function OverviewSection({ modules, profile, loginDates }: any) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className="relative rounded-2xl bg-white/60 border border-white/50 backdrop-blur-xl p-6 shadow-lg space-y-6 overflow-hidden"
    >
      {/* ===== Gradient + glow background layer ===== */}
      <div className="absolute inset-0 pointer-events-none overflow-hidden">
        {/* Soft blue–white gradient background */}
        <div className="absolute inset-0 bg-gradient-to-br from-[#E9F6FF] via-white to-[#F5FBFF]" />

        {/* Top-left glow */}
        <motion.div
          className="absolute w-[600px] h-[600px] rounded-full bg-[#A8E3FF]/40 blur-[140px]"
          animate={{
            opacity: [0.6, 0.9, 0.6],
            scale: [1, 1.05, 1],
            x: [0, 10, 0],
            y: [0, -15, 0],
          }}
          transition={{ duration: 8, repeat: Infinity, ease: "easeInOut" }}
          style={{ top: "-25%", left: "-20%" }}
        />

        {/* Bottom-right soft glow */}
        <motion.div
          className="absolute w-[500px] h-[500px] rounded-full bg-[#BDE9FF]/35 blur-[130px]"
          animate={{
            opacity: [0.5, 0.8, 0.5],
            scale: [1, 1.1, 1],
            x: [0, -10, 0],
            y: [0, 15, 0],
          }}
          transition={{ duration: 10, repeat: Infinity, ease: "easeInOut", delay: 1 }}
          style={{ bottom: "-25%", right: "-20%" }}
        />
      </div>

      {/* ===== Top heading ===== */}
      <h3 className="font-semibold text-slate-800 flex items-center gap-2 mb-2 relative z-10">
        <BarChart3 className="w-5 h-5 text-[#3DADFF]" />
        Learning Overview
      </h3>

      {/* ===== Modules bubble section (shown first) ===== */}
      <div className="rounded-xl bg-white/70 border border-white/60 p-5 shadow-sm relative z-10">
        <h4 className="font-semibold text-slate-700 text-sm mb-3">📘 Modules & Concepts</h4>
        <DashboardApp profile={profile} modules={modules} />
      </div>

      {/* ===== Calendar section (shown after modules) ===== */}
      <div className="mt-2 flex justify-center relative z-10">
        <LoginCalendar loginDates={loginDates} />
      </div>
    </motion.section>
  );
}



// ====================
// Settings Section
// ====================
function SettingsSection({ themeColor, setThemeColor }: any) {
  const [fontSize, setFontSize] = useState(localStorage.getItem("fontSize") || "16");

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontSize}px`;
  }, [fontSize]);

  return (
    <motion.section initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className="rounded-2xl bg-white/60 border border-white/50 backdrop-blur-xl p-6 shadow space-y-8">
      <h3 className="font-semibold text-slate-800 flex items-center gap-2">
        <Settings className="w-5 h-5 text-[#3DADFF]" /> Settings
      </h3>
      {/* Font size */}
      <div className="space-y-3">
        <h4 className="text-sm font-semibold text-slate-700 flex items-center gap-2">
          <Type className="w-4 h-4 text-[#3DADFF]" /> Font Size
        </h4>
        <div className="flex items-center gap-3">
          <input type="range" min="14" max="20" step="1" value={fontSize} onChange={(e) => { setFontSize(e.target.value); localStorage.setItem("fontSize", e.target.value); }} className="w-48 accent-[#3DADFF]" />
          <span className="text-slate-600 text-sm w-8">{fontSize}px</span>
        </div>
      </div>
      {/* Theme */}
      <div className="space-y-3 border-t border-slate-200 pt-5">
        <h4 className="text-sm font-semibold text-slate-700">Interface Theme</h4>
        <select value={themeColor} onChange={(e) => { setThemeColor(e.target.value); localStorage.setItem("themeColor", e.target.value); }} className="w-48 rounded-lg border border-slate-200 bg-white/70 px-3 py-2 text-sm text-slate-700">
          <option value="blue">Sky Blue</option>
          <option value="green">Mint Green</option>
          <option value="purple">Lavender Purple</option>
        </select>
      </div>
    </motion.section>
  );
}

// ====================
// Charts + ModuleList
// ====================
const ProfileField = ({ label, value }: any) => (
  <p>
    <span className="block text-[10px] uppercase tracking-wide text-slate-500 font-medium mb-0.5">{label}</span>
    <span className="text-[15px] font-semibold text-slate-800">{value}</span>
  </p>
);
const EditField = ({ label, value, onChange }: any) => (
  <div>
    <label className="block text-xs text-slate-500 font-medium mb-1">{label}</label>
    <input className="w-full rounded-lg border border-white/60 bg-white/70 backdrop-blur px-3 py-2 text-slate-800 shadow focus:ring-2 focus:ring-[#3DADFF]" value={value} onChange={(e) => onChange(e.target.value)} />
  </div>
);
function AccuracyChart({ pieData, overallAccuracy }: any) {
  return (
    <div className="rounded-xl bg-white/70 backdrop-blur p-5 border border-white/60 shadow flex flex-col items-center">
      <h4 className="font-semibold mb-4 text-slate-800 text-sm">📊 Overall Accuracy</h4>
      <div style={{ width: "100%", height: 220, position: "relative" }}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={pieData} cx="50%" cy="50%" innerRadius={70} outerRadius={90} dataKey="value">
              {pieData.map((entry: any, i: number) => <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />)}
            </Pie>
            <Tooltip />
          </PieChart>
        </ResponsiveContainer>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="text-3xl font-bold text-slate-800">{`${overallAccuracy ?? 0}%`}</span>
        </div>
      </div>
    </div>
  );
}
function PracticeChart({ practiceData }: any) {
  return (
    <div className="rounded-xl bg-white/70 backdrop-blur p-5 border border-white/60 shadow">
      <h4 className="font-semibold mb-4 text-slate-800 text-sm">⏱ Practice Over Time</h4>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={practiceData}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="name" />
          <YAxis />
          <Tooltip />
          <Legend />
          <Bar dataKey="problems" fill="#93C5FD" name="Problems Attempted" />
          <Bar dataKey="correct" fill="#3B82F6" name="Solved Correctly" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
function ModuleList({ modules, expandedModule, toggleModuleDetails, moduleConcepts }: any) {
  return (
    <div className="rounded-xl bg-white/70 backdrop-blur p-5 border border-white/60 shadow">
      <h4 className="font-semibold mb-4 text-slate-800 text-sm flex items-center gap-2">
        📘 <span>Modules & Concepts</span>
      </h4>
      {modules.length ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {modules.map((m: any) => {
            const masteryPct = Math.round((m.mastery || 0) * 100);
            const isOpen = expandedModule === m.module_id;
            const concepts = moduleConcepts[m.module_id] || [];
            return (
              <motion.div key={m.module_id} layout transition={{ duration: 0.25 }} className={`rounded-xl border border-white/60 shadow hover:shadow-lg hover:shadow-[#3DADFF]/10 transition-shadow p-4 bg-white/80 backdrop-blur cursor-pointer ${isOpen ? "ring-1 ring-[#3DADFF]/30 shadow-lg" : ""}`} onClick={() => toggleModuleDetails(m.module_id)}>
                <div className="flex justify-between items-start">
                  <div>
                    <div className="text-sm font-semibold text-slate-800">{m.module_name}</div>
                    <div className="text-xs text-slate-500 mt-1">Mastery: {masteryPct}%</div>
                  </div>
                  {isOpen ? <ChevronDown className="text-slate-400 w-4 h-4" /> : <ChevronRight className="text-slate-400 w-4 h-4" />}
                </div>
                <div className="w-full h-2 bg-slate-200 rounded mt-3 overflow-hidden">
                  <div className="h-full bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF]" style={{ width: `${masteryPct}%` }} />
                </div>
                {isOpen && (
                  <motion.div initial={{ opacity: 0, y: -5 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.25 }} className="mt-4 border-t border-white/60 pt-3">
                    {concepts.length ? (
                      <div className="max-h-48 overflow-y-auto pr-1 space-y-2 custom-scroll">
                        {concepts.map((c: any) => (
                          <div key={c.concept_id} className="text-xs text-slate-700">
                            <div className="flex justify-between font-medium">
                              <span>{c.concept_code} <span className="text-slate-500 font-normal">{c.topic}</span></span>
                              <span>{Math.round((c.mastery || 0) * 100)}%</span>
                            </div>
                            <div className="w-full h-1.5 bg-slate-200 rounded mt-1 overflow-hidden">
                              <div className="h-full bg-gradient-to-r from-[#3DADFF] to-[#7CCFFF]" style={{ width: `${Math.round((c.mastery || 0) * 100)}%` }} />
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[11px] text-slate-400">Loading topics...</p>
                    )}
                  </motion.div>
                )}
              </motion.div>
            );
          })}
        </div>
      ) : (
        <p className="text-slate-500 text-xs">No module data yet. Set your grade and save profile.</p>
      )}
    </div>
  );
}

export default DashboardView;
