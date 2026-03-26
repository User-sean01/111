import React, { useState, useCallback, useEffect, useRef } from 'react';
import { View, User, ProgressData } from './types';
import SideNav from './components/SideNav';
import ChatView, { ChatViewRef } from './components/ChatView';
import DashboardView from './components/DashboardView';
import HistoryView, { PracticeReportItem } from './components/HistoryView'; // 1. Import type
import PracticeView from './components/PracticeView';
import LoginView from './components/LoginView';
import RegisterView from './components/RegisterView';
import ProfileDialog from './components/ProfileDialog';
import SyllabusSettingsView from './components/SyllabusSettingsView';
import { SparklesIcon, RefreshIcon } from './components/Icons';

// define UserProfile interface
interface UserProfile {
  grade_level?: number;
  // could have other fields as well like name, email, etc.
  [key: string]: any; // allow additional properties
}

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

const App: React.FC = () => {
  const [isLoggedIn, setIsLoggedIn] = useState(false);
  const [showRegister, setShowRegister] = useState(false);
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [showGuestPrompt, setShowGuestPrompt] = useState(() => {
    if (typeof window === 'undefined') return true;
    try { return sessionStorage.getItem('guest_prompt_dismissed') ? false : true; } catch { return true; }
  });
  const [showProfileDialog, setShowProfileDialog] = useState(false);
  const [currentView, setCurrentView] = useState<View>('chat');
  const [user, setUser] = useState<User | null>(null);
  const [progress, setProgress] = useState<ProgressData | null>(null);
  
  const chatViewRef = useRef<ChatViewRef>(null);

  // --- New code Begins (Fixed the 'chatInitialProblem' and 'setChatInitialProblem' errors) ---
  // State to hold the problem data passed from PracticeView to ChatView
  const [chatInitialProblem, setChatInitialProblem] = useState<PracticeReportItem | null>(null);

  // Function to be called from PracticeView
  const startChatWithProblem = (problem: PracticeReportItem) => {
    setChatInitialProblem(problem);
    setCurrentView('chat');
  };
  // --- The new code has been added. ---

  // key change 1: track which history ID to open in ChatView
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [isLoadingProfile, setIsLoadingProfile] = useState(true);
  const [yearSyncTick, setYearSyncTick] = useState(0);

  // Global achievement celebration state
  type AchievementItem = {
    id: string;
    name: string;
    description: string;
    type: 'normal' | 'hidden';
    achieved: boolean;
    baseId?: string;
    currentLevel?: number;
  };
  const [celebrating, setCelebrating] = useState<AchievementItem | null>(null);
  const prevAchievedMapRef = useRef<Map<string, boolean>>(new Map());

  const getAchievementIconPath = (a: AchievementItem) => {
    const base = '/images/achievement_icon/';
    if (a.baseId && a.currentLevel) {
      if (a.achieved) return `${base}${a.name}_${a.currentLevel}.png`;
      return `${base}${a.name}_0.png`;
    }
    const state = a.achieved ? '1' : '0';
    return `${base}${a.name}_${state}.png`;
  };

  async function checkAchievementsAndCelebrate(preferRecent: boolean = false) {
    const token = localStorage.getItem('token') || '';
    if (!token) return;
    try {
      const r = await fetch(`${API_BASE}/achievements`, { headers: { Authorization: `Bearer ${token}` } });
      const d = await r.json();
      const items: AchievementItem[] = Array.isArray(d?.items) ? d.items : [];
      const map = prevAchievedMapRef.current;
      // Initialize the map situation: To capture "just achieved" accomplishments (for example, the first trigger after the practice is saved),
      // If preferRecent=true, then check whether achievedDate is within the last 20 seconds; If hit, a frame will pop up.
      if (map.size === 0) {
        if (preferRecent) {
          const now = Date.now();
          // Priority: Any achievements made within the last 20 seconds
          let recent = items.find(it => {
            if (!it.achieved) return false;
            const ts = (it as any).achievedDate ? Date.parse((it as any).achievedDate) : 0;
            return ts > 0 && (now - ts) <= 20000; // 20s 内视为刚达成
          });
          // Fallback: If there is no recent but "Count me in" has been achieved, pop up immediately
          if (!recent) {
            recent = items.find(it => it.id === 'count_me_in' && it.achieved);
          }
          if (recent) setCelebrating(recent);
        }
        items.forEach(it => map.set(it.id, !!it.achieved));
        return;
      }
      // Find the first new unlock
      let newly: AchievementItem | null = null;
      for (const it of items) {
        const prev = map.get(it.id);
        if (it.achieved && prev === false) { newly = it; break; }
      }
      // Overwrite snapshot
      items.forEach(it => map.set(it.id, !!it.achieved));
      if (newly) setCelebrating(newly);
    } catch (e) {
      // ignore
    }
  }

  async function refreshProfileFromServer() {
    const token = localStorage.getItem('token');
    if (isLoggedIn && token) {
      setIsLoadingProfile(true);
      try {
        const res = await fetch(`${API_BASE}/profile`, { headers: { Authorization: `Bearer ${token}` } });
        const data = await res.json();
        if (data.ok) setProfile(data.profile);
      } catch (err) {
        console.error("Failed to fetch profile at App level:", err);
      } finally {
        setIsLoadingProfile(false);
      }
    } else {
      setProfile(null);
      setIsLoadingProfile(false);
    }
  }

  // fetch user profile on login state change
  useEffect(() => { void refreshProfileFromServer(); }, [isLoggedIn]);

  const handleLogin = () => {
    setIsLoggedIn(true);
    setShowLoginModal(false);
    // keep current view after login, default is chat
    try { prevAchievedMapRef.current.clear(); } catch {}
    void checkAchievementsAndCelebrate();
  };

  // If there is no token during the initial loading, force a login to pop up
  useEffect(() => {
    const t = localStorage.getItem('token') || '';
    if (!t) {
      setShowLoginModal(true);
      setShowRegister(false);
      setShowGuestPrompt(false);
    }
  }, []);

  // Real-time synchronization of login status: Listen for token update events

  useEffect(() => {
    function syncLoginStatus() {
      const t = localStorage.getItem('token') || '';
      setIsLoggedIn(!!t);
      if (t) {
        // Immediately compare achievements after logging in
        void checkAchievementsAndCelebrate();
      } else {
        try { prevAchievedMapRef.current.clear(); } catch {}
      }
    }
    // Initial synchronization
    syncLoginStatus();
    window.addEventListener('storage', syncLoginStatus);
    window.addEventListener('auth-token-updated', syncLoginStatus as any);
    return () => {
      window.removeEventListener('storage', syncLoginStatus);
      window.removeEventListener('auth-token-updated', syncLoginStatus as any);
    };
  }, []);

  // Listen for learning/practice/chat updates and trigger achievement detection
  useEffect(() => {
    const onLearning = () => void checkAchievementsAndCelebrate(true);
    const onPractice = () => void checkAchievementsAndCelebrate(true);
    const onChat = () => void checkAchievementsAndCelebrate(true);
    const onProfileSaved = async () => {
      await refreshProfileFromServer();
      setYearSyncTick((t) => t + 1); // After the data is saved, the grade is forcibly synchronized
      void checkAchievementsAndCelebrate(true);
    };
    window.addEventListener('learning-data-updated', onLearning as any);
    window.addEventListener('practice-history-updated', onPractice as any);
    window.addEventListener('chat-history-updated', onChat as any);
    window.addEventListener('profile-updated', onProfileSaved as any);
    return () => {
      window.removeEventListener('learning-data-updated', onLearning as any);
      window.removeEventListener('practice-history-updated', onPractice as any);
      window.removeEventListener('chat-history-updated', onChat as any);
      window.removeEventListener('profile-updated', onProfileSaved as any);
    };
  }, []);

  // After registration, refresh to enter the page: If a flag is detected and you have logged in, a dialog box for completing your information will pop up automatically
  useEffect(() => {
    if (!isLoggedIn) return;
    try {
      const flag = localStorage.getItem('showProfileOnBoot');
      if (flag === '1') {
        setShowProfileDialog(true);
        localStorage.removeItem('showProfileOnBoot');
      }
    } catch {}
  }, [isLoggedIn]);

  const handleRegistered = () => {
    setIsLoggedIn(true);
    setShowRegister(false);
    setShowLoginModal(false);
    setShowProfileDialog(true);
    try { prevAchievedMapRef.current.clear(); } catch {}
    setYearSyncTick((t) => t + 1); // A forced synchronization is also triggered once after registration is completed
    void checkAchievementsAndCelebrate(true);
  };

  const handleLogout = () => {
    // Clear all user-related data
    setUser(null);
    setProgress(null);
    // setHistory([]); // This line causes a runtime error, remove it.
    setIsLoggedIn(false);
    // Also clear session storage to ensure a clean state
    try {
      sessionStorage.removeItem('chat_history_id');
      sessionStorage.removeItem('chat_cache_v1');
    } catch {}
  };

  const addPoints = useCallback((points: number) => {
    setUser(prevUser => prevUser ? { ...prevUser, points: prevUser.points + points } : null);
  }, []);

  // Change to "keep-alive" rendering: All views are mounted simultaneously, and only visibility is switched to avoid state loss caused by uninstallation

  // Main application framework (You can enter Workspace/Chat/Practice guest mode even without logging in)
  return (
    <div className="flex min-h-screen bg-[#F0F4F9] overflow-y-auto">
      <SideNav 
        currentView={currentView}
        setCurrentView={(v) => {
          if (!isLoggedIn && (v === 'history' || v === 'dashboard' || v === 'syllabus')) {
            setShowLoginModal(true);
            return;
          }
          setCurrentView(v);
        }}
        onLogout={handleLogout}
        isLoggedIn={isLoggedIn}
        onRequireLogin={() => setShowLoginModal(true)}
      />
      <main className="flex-1 flex flex-col p-4 sm:p-6 lg:p-8 overflow-y-auto">
        <header className="flex justify-between items-center mb-6">
            <div className="flex items-center gap-4">
              <h1 className="text-2xl font-bold text-gray-800 capitalize">{currentView}</h1>
              {currentView === 'chat' && (
                <button
                  onClick={() => chatViewRef.current?.resetChat()}
                  // 1. Apply a new and more eye-catching style
                  className="flex items-center gap-2 px-4 py-2 font-semibold text-white bg-blue-500 rounded-lg hover:bg-blue-600 transition-colors shadow-md transform hover:scale-105"
                  title="Start a new chat"
                >
                  {/* 2. Increase the size of the icon */}
                  <RefreshIcon className="w-5 h-5" />
                  New Chat
                </button>
              )}
            </div>
            {user && (
                 <div className="flex items-center gap-2 bg-white px-4 py-2 rounded-full shadow-sm text-yellow-500">
                    <SparklesIcon className="w-5 h-5" />
                    <span className="font-bold text-gray-700">{user.points} Points</span>
                </div>
            )}
        </header>
        <div className="flex-1 rounded-xl bg-white shadow-lg h-full overflow-hidden">
          <div className={(currentView === 'chat' ? '' : 'hidden') + ' h-full'}>
            {/* 2. Pass the state and the clearing function to ChatView */}
            <ChatView 
              ref={chatViewRef} 
              addPoints={addPoints} 
              initialProblem={chatInitialProblem}
              onProblemConsumed={() => setChatInitialProblem(null)}
            />
          </div>
          <div className={(currentView === 'practice' ? '' : 'hidden') + ' h-full'}>
            {/* 3. Pass the state and the clearing function to ChatVie */}
            {/* --- Fix the code (fix the 'user.year' error and connect the function --- */}
            <PracticeView addPoints={addPoints} userYear={profile?.grade_level} syncTick={yearSyncTick} isActive={currentView === 'practice'} onDiscussQuestion={startChatWithProblem} />
          </div>
          <div className={(currentView === 'history' ? '' : 'hidden') + ' h-full'}>
            <HistoryView isActive={currentView === 'history'} />
          </div>
          <div className={(currentView === 'dashboard' ? '' : 'hidden') + ' h-full'}>
            <DashboardView />
          </div>
          <div className={(currentView === 'syllabus' ? '' : 'hidden') + ' h-full'}>
            <SyllabusSettingsView />
          </div>
        </div>
      </main>

      {/* First-time entry: Visitor experience prompt pop-up window */}
      {!isLoggedIn && showGuestPrompt && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="w-full max-w-md bg-white rounded-2xl shadow-xl p-6 space-y-4">
            <h3 className="text-lg font-bold text-gray-800">Try our services as tourists?</h3>
            <p className="text-lg text-gray-600">Tourist mode can only use chat function;More practices unlocked after login.</p>
            <div className="flex justify-end gap-3">
              <button className="px-4 py-2 rounded bg-gray-100" onClick={() => { setShowGuestPrompt(false); setShowLoginModal(true); }}>Login</button>
              <button className="px-4 py-2 rounded bg-[#3DADFF] text-white" onClick={() => { setShowGuestPrompt(false); try { sessionStorage.setItem('guest_prompt_dismissed','1'); } catch {} }}>Try first</button>
            </div>
          </div>
        </div>
      )}

      {/* Login/Registration modal box */}
      {!isLoggedIn && (showLoginModal || showRegister) && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="w-full max-w-lg bg-white rounded-2xl shadow-xl overflow-hidden">
            {showRegister ? (
              <RegisterView embedded onRegistered={handleRegistered} onCancel={() => setShowRegister(false)} />
            ) : (
              <LoginView embedded onLogin={handleLogin} onGoRegister={() => { setShowRegister(true); setShowLoginModal(false); }} />
            )}
          </div>
        </div>
      )}

      {/* Global achievement celebration pop-up box */}
      {celebrating && (
        <div className="fixed inset-0 z-[100] bg-black/40 flex items-center justify-center p-4" onClick={() => setCelebrating(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full" onClick={(e) => e.stopPropagation()}>
            <div className="flex justify-end">
              <button className="text-slate-400 hover:text-slate-600" onClick={() => setCelebrating(null)}>×</button>
            </div>
            <div className="flex flex-col items-center text-center">
              <div className="w-40 h-40 mb-4">
                <img
                  src={getAchievementIconPath(celebrating)}
                  alt={celebrating.name}
                  className="w-full h-full object-contain"
                  onError={(e) => { (e.currentTarget as HTMLImageElement).style.display = 'none'; }}
                />
              </div>
              <h3 className="text-xl font-bold text-slate-800 mb-1">Achievement Unlocked!</h3>
              <p className="text-lg font-semibold text-slate-700">{celebrating.name}</p>
              <p className="text-sm text-slate-600 mt-1">{celebrating.description?.replace(' (Hidden Achievement)', '')}</p>
            </div>
          </div>
        </div>
      )}

      {/* After registration, complete the information */}
      {isLoggedIn && showProfileDialog && (
        <ProfileDialog onClose={() => setShowProfileDialog(false)} onSaved={() => setShowProfileDialog(false)} />
      )}
    </div>
  );
};

export default App;
