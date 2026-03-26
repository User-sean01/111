import React, { useMemo, useState, useEffect, useRef } from 'react';
import InputBar from './InputBar';
import { SendMessagePayload, PracticeReportItem } from '../types'; // <--- 修改：从 types.ts 导入

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

interface PracticeViewProps {
  addPoints: (points: number) => void;
  // New Addition: Receive an optional userYear prop for preset grades
  userYear?: number | null;
  // Force synchronization trigger count: When this value changes, force reloading by profile grade without manual overwriting
  syncTick?: number;
  // --- New Addition Prop ---
  onDiscussQuestion?: (question: PracticeReportItem) => void;
  // Whether the view is in an active (visible) state to force alignment of profile grades when the page is opened
  isActive?: boolean;
}

interface WorksheetQuestion {
  id: number;
  question_text: string;
  question_type: string;
  options?: Record<string, string>;
  difficulty: number;
  explanation?: string;
  concept_code?: string;
  topic?: string;
  correct_answer?: string; // Add this field to store the correct answers
  // // New addition: Related to image display
  has_image?: boolean;
  generate_diagram?: number; // Back-end 0/1
}

// New addition: User Answer Record interface
interface UserAnswer {
  questionIndex: number;
  userAnswer: string;
  isCorrect: boolean;
}

// New addition: Define the Module type
interface Module {
  module_id: number;
  module_name: string;
  // If there are any other fields, they can also be added
}

// Used for the dropdown choices (curriculum, year level, stream).
interface SyllabusOption {
  id: number;
  name: string;
  code?: string;
}

// Used for the topic list after a stream is selected.
interface TopicOption {
  id: number;
  name: string;
}

const PracticeView: React.FC<PracticeViewProps> = ({ addPoints, userYear, syncTick, onDiscussQuestion, isActive }) => {
  // Key Change 1: Initialize the year state using the passed-up userYear
  const [year, setYear] = useState<number | null>((userYear as any) != null && !isNaN(Number(userYear)) ? Number(userYear) : null);
  // Manual grade overwriting: Once a user manually selects a grade through the interface, it will no longer be forcibly overwritten by the profile grade
  const [manualYearOverride, setManualYearOverride] = useState<boolean>(false);
  const [curriculum, setCurriculum] = useState<'AC' | 'NC'>('AC');
  // Added hierarchy selector state so Practice can branch by curriculum:
  // AC/NC -> legacy module flow, NSW -> stage/year + stream + topic actions.
  const [selectorCurricula, setSelectorCurricula] = useState<SyllabusOption[]>([]);
  const [selectorYearLevels, setSelectorYearLevels] = useState<SyllabusOption[]>([]);
  const [selectorStreams, setSelectorStreams] = useState<SyllabusOption[]>([]);
  const [selectorTopics, setSelectorTopics] = useState<TopicOption[]>([]);
  const [selectorCurriculumId, setSelectorCurriculumId] = useState<number | null>(null);
  const [selectorYearLevelId, setSelectorYearLevelId] = useState<number | null>(null);
  const [selectorStreamId, setSelectorStreamId] = useState<number | null>(null);
  const [selectorTopicId, setSelectorTopicId] = useState<number | null>(null);
  const [selectorLoading, setSelectorLoading] = useState<boolean>(false);
  const [selectorError, setSelectorError] = useState<string | null>(null);
  const [topicPdfDownloading, setTopicPdfDownloading] = useState<boolean>(false);
  const [showCurriculumSelector, setShowCurriculumSelector] = useState<boolean>(false);
  // Use Module[] instead of any[]
  const [modules, setModules] = useState<Module[]>([]);
  const [selectedModuleId, setSelectedModuleId] = useState<number | null>(null);
  // store topics per module, selected topic, and loading/downloading UI state for printable worksheets.
  const [topicsByModuleId, setTopicsByModuleId] = useState<Record<number, string[]>>({});
  const [selectedTopicByModuleId, setSelectedTopicByModuleId] = useState<Record<number, string>>({});
  const [topicsLoadingByModuleId, setTopicsLoadingByModuleId] = useState<Record<number, boolean>>({});
  const [pdfDownloadingModuleId, setPdfDownloadingModuleId] = useState<number | null>(null);
  // prevent duplicate topic fetch calls when multiple renders happen quickly.
  const topicsFetchInFlightRef = useRef<Set<number>>(new Set());
  
  // The relevant status of Worksheet
  const [worksheet, setWorksheet] = useState<WorksheetQuestion[]>([]);
  const [currentQuestionIndex, setCurrentQuestionIndex] = useState(0);
  const [answeredQuestions, setAnsweredQuestions] = useState<Set<number>>(new Set());
  const [feedback, setFeedback] = useState<'correct' | 'incorrect' | null>(null);
  
  // The temporary selection status of multiple-choice questions/true or false questions
  const [selectedOption, setSelectedOption] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  
  // New additions: User answer records and result view status
  const [userAnswers, setUserAnswers] = useState<Map<number, UserAnswer>>(new Map());
  const [showResults, setShowResults] = useState(false);
  // New addition: Record the worksheet_id generated for this exercise, the start time, and the save tag
  const [worksheetId, setWorksheetId] = useState<string | null>(null);
  const [practiceStartAt, setPracticeStartAt] = useState<number | null>(null);
  const hasSavedRef = useRef<boolean>(false);
  
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const isGuest = !token;
  // Before executing the profile synchronization logic, complete the cache recovery first to prevent the initial rendering from being overwritten by the profile grade
  const [hydrated, setHydrated] = useState<boolean>(false);
  // Record the last token to determine whether you have just logged in/logged out
  const prevTokenRef = useRef<string>(token);
  // Record the last synchronization count to determine whether the module needs to be forcibly reloaded
  const prevSyncTickRef = useRef<number | undefined>(syncTick);

  // The title currently being displayed
  const currentQuestion = worksheet[currentQuestionIndex] || null;
  const currentImageUrl = currentQuestion && currentQuestion.id && currentQuestion.has_image && (currentQuestion.generate_diagram || 0) !== 0
    ? `${API_BASE}/questions/${currentQuestion.id}/image?token=${token}`
    : undefined;
  // Option derivation: If it is a True or False question and no options are provided, the front end will provide True/False as a fallback
  const derivedOptions: Record<string, string> | undefined = (() => {
    if (!currentQuestion) return undefined;
    const opts = currentQuestion.options && typeof currentQuestion.options === 'object' ? currentQuestion.options : undefined;
    const hasOpts = opts && Object.keys(opts).length > 0;
    if (hasOpts) return opts as Record<string, string>;
    if ((currentQuestion.question_type || '').toLowerCase() === 'true_false') {
      return { True: 'True', False: 'False' };
    }
    return undefined;
  })();
  
  // Percentage of calculation progress
  const progress = worksheet.length > 0 ? (answeredQuestions.size / worksheet.length) * 100 : 0;

  // Synchronization with profile grade: Only synchronized when not manually overwritten; If manual overwriting has been done, it only ensures that the module loading for the selected grade is completed
  useEffect(() => {
    if (!hydrated) return; // Wait for the cache recovery to complete
    if (!token) return;
    const uy = (userYear as any) != null && !isNaN(Number(userYear)) ? Number(userYear) : null;
    if (uy === null) return;

    // Received a forced synchronization signal: Ignore the existing module list and reload directly by profile grade
    if (!manualYearOverride && typeof syncTick === 'number' && syncTick !== prevSyncTickRef.current) {
      prevSyncTickRef.current = syncTick;
      void loadModules(uy, 'profile');
      return;
    }

    if (!manualYearOverride) {
      // Not manually overwritten: Consistent with the profile grade
      if (year !== uy) {
        void loadModules(uy, 'profile');
        return;
      }
      if (modules.length === 0) {
        const raw = sessionStorage.getItem(PRACTICE_SESSION_KEY);
        if (raw) {
          try {
            const obj = JSON.parse(raw);
            if (obj.year === uy && Array.isArray(obj.modules) && obj.modules.length > 0) {
              return; // There are already modules of the same grade in the cache, waiting for the "recovery at mount time" logic
            }
          } catch {}
        }
        void loadModules(uy, 'profile');
      }
    } else {
      // Manually overwritten: Do not force a return to the profile grade. Only ensure that the currently selected grade module has been loaded
      if (year && modules.length === 0) {
        void loadModules(year, 'manual');
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userYear, token, year, modules.length, manualYearOverride, hydrated, syncTick]);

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

  // Turns text like "Year 7" into number 7
  function parseYearFromLabel(label: string | undefined): number | null {
    if (!label) return null;
    const m = String(label).match(/(\d{1,2})/);
    if (!m) return null;
    const y = Number(m[1]);
    return Number.isFinite(y) ? y : null;
  }

  // Gets dropdown data from the backend.
  // No params = curricula, curriculum only = year levels, + year level = streams.
  async function fetchSyllabusOptions(params?: { curriculum_id?: number; year_level_id?: number }) {
    const qs = new URLSearchParams();
    if (params?.curriculum_id != null) qs.set('curriculum_id', String(params.curriculum_id));
    if (params?.year_level_id != null) qs.set('year_level_id', String(params.year_level_id));
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    const res = await fetch(`${API_BASE}/syllabus/options${suffix}`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (!res.ok) throw new Error('Failed to load syllabus options');
    return res.json();
  }

  // Load the list of curricula (for example AC, NC, NSW).
  async function loadSelectorCurricula() {
    if (isGuest || !token) return;
    setSelectorLoading(true);
    setSelectorError(null);
    try {
      const data = await fetchSyllabusOptions();
      const curricula = Array.isArray(data?.curricula) ? data.curricula : [];
      setSelectorCurricula(curricula);
    } catch (e) {
      setSelectorCurricula([]);
      setSelectorError('Failed to load curricula.');
    } finally {
      setSelectorLoading(false);
    }
  }

  // When curriculum changes, clear lower selections and load year levels.
  async function onSelectorCurriculumChange(curriculumId: number) {
    setSelectorCurriculumId(curriculumId);
    setSelectorYearLevelId(null);
    setSelectorStreamId(null);
    setSelectorTopicId(null);
    setSelectorYearLevels([]);
    setSelectorStreams([]);
    setSelectorTopics([]);
    setSelectorError(null);
    try {
      const data = await fetchSyllabusOptions({ curriculum_id: curriculumId });
      setSelectorYearLevels(Array.isArray(data?.year_levels) ? data.year_levels : []);
    } catch {
      setSelectorError('Failed to load year levels.');
      setSelectorYearLevels([]);
    }
  }

  // When year level changes, clear lower selections and load streams.
  async function onSelectorYearLevelChange(yearLevelId: number) {
    setSelectorYearLevelId(yearLevelId);
    setSelectorStreamId(null);
    setSelectorTopicId(null);
    setSelectorStreams([]);
    setSelectorTopics([]);
    setSelectorError(null);
    try {
      const data = await fetchSyllabusOptions({
        curriculum_id: selectorCurriculumId ?? undefined,
        year_level_id: yearLevelId
      });
      setSelectorStreams(Array.isArray(data?.streams) ? data.streams : []);
    } catch {
      setSelectorError('Failed to load streams.');
      setSelectorStreams([]);
    }
  }

  // When stream changes, load topics for that stream.
  async function onSelectorStreamChange(streamId: number) {
    setSelectorStreamId(streamId);
    setSelectorTopicId(null);
    setSelectorTopics([]);
    setSelectorError(null);
    try {
      const res = await fetch(`${API_BASE}/syllabus/stream-tree?stream_id=${streamId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!res.ok) throw new Error('Failed to load topics');
      const data = await res.json();
      const topics = Array.isArray(data?.children) ? data.children
        : Array.isArray(data?.topics) ? data.topics : [];
      const options: TopicOption[] = topics.map((t: any) => ({
        id: Number(t?.id),
        name: String(t?.name ?? '').trim()
      })).filter((t: TopicOption) => !!t.id && !!t.name);
      setSelectorTopics(options);
    } catch {
      setSelectorError('Failed to load topics.');
      setSelectorTopics([]);
    }
  }

  // Read selected curriculum code so we know which flow to use.
  // AC/NC use old flow. Others (like NSW) use new hierarchy flow.
  const selectedCurriculum = selectorCurricula.find((c) => c.id === selectorCurriculumId) || null;
  const selectedCurriculumCode = String(selectedCurriculum?.code || '').toUpperCase();
  const isLegacyCurriculumSelected = selectedCurriculumCode === 'AC' || selectedCurriculumCode === 'NC';

  // Open curriculum selector.
  // Only fetch curricula if we do not have them yet.
  function openCurriculumSelector() {
    setShowCurriculumSelector(true);
    setSelectorError(null);
    if (selectorCurricula.length === 0) {
      void loadSelectorCurricula();
    }
  }

  // AC/NC only:
  // get year number from label, set curriculum, then load modules for that year.
  async function selectLegacyYearFromCurriculum(yearLevelId: number) {
    const selectedYear = selectorYearLevels.find((y) => y.id === yearLevelId);
    const parsedYear = parseYearFromLabel(selectedYear?.name);
    if (!parsedYear) {
      alert('Please select a valid year level.');
      return;
    }
    if (!isLegacyCurriculumSelected) return;
    setCurriculum(selectedCurriculumCode as 'AC' | 'NC');
    setShowCurriculumSelector(false);
    await loadModules(parsedYear);
  }

  // When the Practice view is "open/activated", if it is not manually overwritten and there is a user grade, it is forced to align with the profile grade
  useEffect(() => {
    if (!isActive) return;
    if (!token) return;
    const uy = (userYear as any) != null && !isNaN(Number(userYear)) ? Number(userYear) : null;
    if (uy == null) return;
    if (!manualYearOverride) {
      if (year !== uy || modules.length === 0) {
        void loadModules(uy, 'profile');
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isActive]);

  // When never logged in/guest -> logged in (token from empty to non-empty) :
  // 1) Clear the session cache of Practice to prevent the old cache from preventing the profile grade from taking effect
  // 2) Cancel manual grade overwriting and let profile grades take over
  // 3) If the userYear has already been obtained, immediately load the module by profile grade

  useEffect(() => {
    const prev = prevTokenRef.current || "";
    if (prev !== token) {
      // Switch to logged in
      if (!prev && token) {
        try { sessionStorage.removeItem(PRACTICE_SESSION_KEY); } catch {}
        setManualYearOverride(false);
        const uy = (userYear as any) != null && !isNaN(Number(userYear)) ? Number(userYear) : null;
        if (uy != null) {
          void loadModules(uy, 'profile');
        } else {
          setYear(null);
          setModules([]);
        }
      }
      // Clear when logging out
      if (prev && !token) {
        try { sessionStorage.removeItem(PRACTICE_SESSION_KEY); } catch {}
        setManualYearOverride(false);
        setYear(null);
        setModules([]);
        setTopicsByModuleId({});
        setSelectedTopicByModuleId({});
        setTopicsLoadingByModuleId({});
        setWorksheet([]);
        setShowResults(false);
      }
      prevTokenRef.current = token;
    }
  }, [token, userYear]); // Run when the token or the userYear from the App changes

  // Load curriculum list only when needed:
  // - user is logged in
  // - and either selector is open, or no year is selected yet
  useEffect(() => {
    if (!token) return;
    if (!showCurriculumSelector && year !== null) return;
    void loadSelectorCurricula();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, year, showCurriculumSelector]);

  // Load the modules for the specified grade
  async function loadModules(selectedYear: number, source: 'manual' | 'profile' | 'restore' = 'manual') {
    setYear(selectedYear);
    if (source === 'manual') setManualYearOverride(true);
    if (source === 'profile') setManualYearOverride(false);
    setModules([]);
    setTopicsByModuleId({});
    setSelectedTopicByModuleId({});
    setTopicsLoadingByModuleId({});
    setWorksheet([]);
    setCurrentQuestionIndex(0);
    setAnsweredQuestions(new Set());
    setShowResults(false);
    
    if (isGuest) {
      setModules([
        { module_id: 999, module_name: 'Demo Module'}
      ]);
      return;
    }

    try {
      const res = await fetch(`${API_BASE}/dashboard/modules?curriculum=${curriculum}&year=${selectedYear}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      const data = await res.json();
      if (data.ok) setModules(data.items || []);
    } catch (err) {
      console.error('Failed to load modules:', err);
    }
  }
  // load available topics for a specific module
  async function loadTopicsForModule(moduleId: number) {
    if (isGuest || !token) return;
    if (topicsByModuleId[moduleId] && topicsByModuleId[moduleId].length > 0) return;
    if (topicsLoadingByModuleId[moduleId]) return;
    if (topicsFetchInFlightRef.current.has(moduleId)) return;

    topicsFetchInFlightRef.current.add(moduleId);
    setTopicsLoadingByModuleId(prev => ({ ...prev, [moduleId]: true }));
    try {
      const res = await fetch(`${API_BASE}/dashboard/concepts?module_id=${moduleId}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!res.ok) {
        throw new Error(`Failed to load topics for module ${moduleId}`);
      }
      const data = await res.json();
      const items = Array.isArray(data?.items) ? data.items : [];
      const deduped: string[] = Array.from(
        new Set<string>(
          items
            .map((it: any) => String(it?.topic ?? '').trim())
            .filter((t: string) => t.length > 0)
        )
      ).sort((a, b) => a.localeCompare(b));
      setTopicsByModuleId(prev => ({ ...prev, [moduleId]: deduped }));
    } catch (e) {
      console.error('Failed to load module topics:', e);
      setTopicsByModuleId(prev => ({ ...prev, [moduleId]: [] }));
    } finally {
      setTopicsLoadingByModuleId(prev => ({ ...prev, [moduleId]: false }));
      topicsFetchInFlightRef.current.delete(moduleId);
    }
  }
  // Preload topics for visible modules
  useEffect(() => {
    if (isGuest || !token) return;
    if (worksheet.length > 0) return;
    modules.forEach((m) => {
      if (!topicsByModuleId[m.module_id] && !topicsLoadingByModuleId[m.module_id]) {
        void loadTopicsForModule(m.module_id);
      }
    });
  }, [isGuest, token, modules, worksheet.length, topicsByModuleId, topicsLoadingByModuleId]);

  // Download PDF using selected curriculum -> year level -> stream -> topic
  // This is used for the new syllabus hierarchy flow
  async function downloadTopicPdfFromSelector(topicIdArg?: number, topicNameArg?: string) {
    if (isGuest) {
      alert('Please login to practice');
      return;
    }
    const resolvedTopicId = topicIdArg ?? selectorTopicId;
    const resolvedTopicName = topicNameArg || selectorTopics.find((t) => t.id === resolvedTopicId)?.name || 'topic';
    if (!selectorCurriculumId || !selectorYearLevelId || !selectorStreamId || !resolvedTopicId) {
      alert('Please select a topic first.');
      return;
    }

    setTopicPdfDownloading(true);
    try {
      const res = await fetch(`${API_BASE}/worksheet/topic_pdf`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          curriculum_id: selectorCurriculumId,
          // Year level can be a stage style value (for example Stage 4).
          // Backend handles matching this to the selected topic correctly.
          year_level_id: selectorYearLevelId,
          stream_id: selectorStreamId,
          topic_id: resolvedTopicId,
          topic: resolvedTopicName
        })
      });

      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        alert(d?.detail || 'Failed to generate printable PDF.');
        return;
      }

      // Create a file from response and trigger browser download.
      const blob = await res.blob();
      const contentDisposition = res.headers.get('Content-Disposition') || '';
      const filenameFromHeader = contentDisposition.match(/filename=\"?([^\"]+)\"?/i)?.[1];
      const fallbackSlug = resolvedTopicName
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '') || 'topic';
      const fallbackName = `topic-${fallbackSlug}.pdf`;
      const filename = filenameFromHeader || fallbackName;

      const objectUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = objectUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(objectUrl);
    } catch (err) {
      console.error('Failed to download topic PDF:', err);
      alert('Failed to download printable PDF.');
    } finally {
      setTopicPdfDownloading(false);
    }
  }

  // Legacy PDF download for AC/NC module based practice.
  // This keeps the old 001 question bank flow working.
  async function downloadTopicPdfLegacy(moduleId: number, moduleName: string) {
    if (isGuest) {
      alert('Please login to practice');
      return;
    }
    const selectedTopic = String(selectedTopicByModuleId[moduleId] || '').trim();
    if (!selectedTopic) {
      alert('Please select a topic first.');
      return;
    }

    setPdfDownloadingModuleId(moduleId);
    try {
      const res = await fetch(`${API_BASE}/worksheet/topic_pdf`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          module_id: moduleId,
          topic: selectedTopic
        })
      });

      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        alert(d?.detail || 'Failed to generate printable PDF.');
        return;
      }

      const blob = await res.blob();
      const contentDisposition = res.headers.get('Content-Disposition') || '';
      const filenameFromHeader = contentDisposition.match(/filename=\"?([^\"]+)\"?/i)?.[1];
      const fallbackSlug = selectedTopic
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '') || 'topic';
      const fallbackName = `${moduleName.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'module'}-topic-${fallbackSlug}.pdf`;
      const filename = filenameFromHeader || fallbackName;

      const objectUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = objectUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(objectUrl);
    } catch (err) {
      console.error('Failed to download topic PDF:', err);
      alert('Failed to download printable PDF.');
    } finally {
      setPdfDownloadingModuleId(null);
    }
  }

  // -------- Session-level cache: It can still be restored after switching views ----------
  const PRACTICE_SESSION_KEY = 'practice_cache_v1';

  // Write to the helper function of the cache
  function persistSnapshot(partial?: any) {
    try {
      const snapshot = {
        year,
        manualYearOverride,
        curriculum,
        modules,
        selectedModuleId,
        worksheet,
        currentQuestionIndex,
        answeredQuestions: Array.from(answeredQuestions),
        feedback,
        selectedOption,
        userAnswers: Array.from(userAnswers.entries()).map(([k, v]) => ({ key: k, ...v })),
        showResults,
        ...partial,
      };
      sessionStorage.setItem(PRACTICE_SESSION_KEY, JSON.stringify(snapshot));
    } catch {}
  }

  // 
  useEffect(() => { persistSnapshot(); }, [year, curriculum, modules, selectedModuleId]);
  useEffect(() => { persistSnapshot(); }, [worksheet, currentQuestionIndex]);
  useEffect(() => { persistSnapshot(); }, [answeredQuestions, feedback, selectedOption, showResults]);
  useEffect(() => { persistSnapshot(); }, [userAnswers]);

  // Restore the cache when mounting
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(PRACTICE_SESSION_KEY);
      if (raw) {
        const obj = JSON.parse(raw);
        if (typeof obj.year === 'number' || obj.year === null) setYear(obj.year);
        if (typeof obj.manualYearOverride === 'boolean') setManualYearOverride(obj.manualYearOverride);
        if (obj.curriculum === 'AC' || obj.curriculum === 'NC') setCurriculum(obj.curriculum);
        if (Array.isArray(obj.modules)) setModules(obj.modules);
        if (Array.isArray(obj.worksheet)) setWorksheet(obj.worksheet);
        if (obj.selectedModuleId === null || typeof obj.selectedModuleId === 'number') setSelectedModuleId(obj.selectedModuleId);
        if (typeof obj.currentQuestionIndex === 'number') setCurrentQuestionIndex(obj.currentQuestionIndex);
        if (Array.isArray(obj.answeredQuestions)) setAnsweredQuestions(new Set<number>(obj.answeredQuestions));
        if (obj.feedback === 'correct' || obj.feedback === 'incorrect' || obj.feedback === null) setFeedback(obj.feedback);
        if (typeof obj.selectedOption === 'string' || obj.selectedOption === null) setSelectedOption(obj.selectedOption);
        if (Array.isArray(obj.userAnswers)) {
          const m = new Map<number, UserAnswer>();
          obj.userAnswers.forEach((r: any) => {
            if (typeof r?.key === 'number') {
              m.set(r.key, { questionIndex: r.questionIndex, userAnswer: r.userAnswer, isCorrect: r.isCorrect });
            }
          });
          setUserAnswers(m);
        }
        if (typeof obj.showResults === 'boolean') setShowResults(obj.showResults);
      }
    } catch {}
    finally {
      setHydrated(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Generate Worksheet
  async function generateWorksheet(moduleId: number) {
    if (isGuest) {
      alert('Please login to practice');
      return;
    }

    try {
      setSelectedModuleId(moduleId);
      const res = await fetch(`${API_BASE}/worksheet/generate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          module_id: moduleId,
          question_types: ["mcq", "true_false"]
        })
      });

      const data = await res.json();
      
      if (data.ok && data.questions) {
        setWorksheet(data.questions);
        setCurrentQuestionIndex(0);
        setAnsweredQuestions(new Set());
    setFeedback(null);
        setSelectedOption(null);
        setUserAnswers(new Map());
        setShowResults(false);
        setWorksheetId(typeof data.worksheet_id === 'string' ? data.worksheet_id : null);
        setPracticeStartAt(Date.now());
        hasSavedRef.current = false;
      } else {
        alert('Failed to generate worksheet. Please try another module.');
      }
    } catch (err) {
      console.error('Failed to generate worksheet:', err);
      alert('Error generating worksheet');
    }
  }

  // New addition: Generate personalized review worksheets
  async function generateMixedWorksheet(moduleId: number) {
    if (isGuest) {
      alert('Please login to practice');
      return;
    }

    try {
      setSelectedModuleId(moduleId);
      const res = await fetch(`${API_BASE}/worksheet/generate_mixed`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({ module_id: moduleId })
      });

      const data = await res.json();
      
      if (data.ok && data.questions) {
        // Reset the practice status and load new questions
        setWorksheet(data.questions);
        setCurrentQuestionIndex(0);
        setAnsweredQuestions(new Set());
        setFeedback(null);
        setSelectedOption(null);
        setUserAnswers(new Map());
        setShowResults(false);
        setWorksheetId(typeof data.worksheet_id === 'string' ? data.worksheet_id : null);
        setPracticeStartAt(Date.now());
        hasSavedRef.current = false;
      } else {
        alert(data.detail || 'Failed to generate personalized worksheet. There might not be enough questions in this module yet.');
      }
    } catch (err) {
      console.error('Failed to generate personalized worksheet:', err);
      alert('Error generating personalized worksheet');
    }
  }

  // Submit Answers (Unified Entrance)
  async function submitAnswer(text: string) {
    if (isSubmitting || !currentQuestion) return;

    setIsSubmitting(true);

    try {
      const res = await fetch(`${API_BASE}/attempts`, {
      method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          question_id: currentQuestion.id,
          answer: text
        })
      });

      const data = await res.json();

      if (data.ok) {
        const isCorrect = data.correct;
        setFeedback(isCorrect ? 'correct' : 'incorrect');
        
        // Record the user's answering situation
        setUserAnswers(prev => {
          const updated = new Map(prev);
          updated.set(currentQuestionIndex, {
            questionIndex: currentQuestionIndex,
            userAnswer: text,
            isCorrect: isCorrect
          });
          return updated;
        });
        
        // Mark that the current question has been answered
        setAnsweredQuestions(prev => new Set(prev).add(currentQuestionIndex));
        
        if (isCorrect) {
      addPoints(10);
        }
        
        // Fix: Update all necessary information of the question
        setWorksheet(prev => {
          const updated = [...prev];
          updated[currentQuestionIndex] = {
            ...updated[currentQuestionIndex],
            explanation: data.explanation ?? updated[currentQuestionIndex].explanation,
            correct_answer: data.correct_answer ?? updated[currentQuestionIndex].correct_answer,
            // Make sure that options are also stored correctly (if returned by the backend)
            options: data.options ?? updated[currentQuestionIndex].options,
          };
          return updated;
        });

        // Notify the dashboard and other components to refresh the learning data (no refresh)
        try {
          window.dispatchEvent(new Event('learning-data-updated'));
        } catch {}
      }
    } catch (err) {
      console.error('Submit answer error:', err);
    } finally {
      setIsSubmitting(false);
    }
  }

  // Click on the options for handling multiple-choice questions/true or false questions
  function handleOptionSelect(optionKey: string) {
    if (answeredQuestions.has(currentQuestionIndex) || feedback) return;
    setSelectedOption(optionKey);
  }

  // Handle the click of the "Check" button
  function handleCheckAnswer() {
    if (!selectedOption) return;
    submitAnswer(selectedOption);
  }

  // Wrapper function, used to adapt the type of InputBar (short-answer question)
  function handleInputBarSubmit(payload: SendMessagePayload) {
    if (payload.type === 'text') {
      submitAnswer(payload.content);
    }
  }

  // Move on to the next question
  function nextQuestion() {
    if (currentQuestionIndex < worksheet.length - 1) {
      setCurrentQuestionIndex(prev => prev + 1);
      setFeedback(null);
      setSelectedOption(null);
    }
  }

  // Display the result page
  function showResultsPage() {
    setShowResults(true);
    // Try to save the history when displaying the result page
    void savePracticeHistory();
  }

  // Restart the Worksheet
  function restartWorksheet() {
    setCurrentQuestionIndex(0);
    setAnsweredQuestions(new Set());
    setFeedback(null);
    setSelectedOption(null);
    setUserAnswers(new Map());
    setShowResults(false);
    setWorksheetId(null);
    setPracticeStartAt(null);
    hasSavedRef.current = false;
  }

  // -- New code begins --
  // Return to the module selection page
  function handleBackToModules() {
    setWorksheet([]);
    setCurrentQuestionIndex(0);
    setAnsweredQuestions(new Set());
    setFeedback(null);
    setSelectedOption(null);
    setUserAnswers(new Map());
    setShowResults(false);
    setWorksheetId(null);
    setPracticeStartAt(null);
    hasSavedRef.current = false;
    setSelectedModuleId(null);
  }
  // -- New code added ends --

  // New addition: Save the practice history
  async function savePracticeHistory() {
    try {
      if (isGuest) return;
      if (hasSavedRef.current) return;
      if (!selectedModuleId) return;
      const totalCount = worksheet.length;
      if (totalCount <= 0) return;
      const correctCount = Array.from(userAnswers.values()).filter(a => a.isCorrect).length;
      const scorePercentage = Math.round((correctCount / totalCount) * 100);
      const timeMs = practiceStartAt ? Math.max(0, Date.now() - practiceStartAt) : null;

      const items = worksheet.map((q, index) => {
        const ua = userAnswers.get(index);
        return {
          question_id: q.id,
          question_text: q.question_text,
          question_type: q.question_type,
          options: q.options || null,
          user_answer: ua ? ua.userAnswer : null,
          is_correct: ua ? ua.isCorrect : null,
          correct_answer: (q as any).correct_answer ?? null,
          explanation: q.explanation ?? null,
          difficulty: q.difficulty ?? null,
          concept_code: q.concept_code ?? null,
          has_image: (q as any).has_image ?? undefined,
          generate_diagram: (q as any).generate_diagram ?? undefined,
        };
      });

      const payload: any = {
        module_id: selectedModuleId,
        worksheet_id: worksheetId,
        curriculum,
        year,
        correct_count: correctCount,
        total_count: totalCount,
        score_percentage: scorePercentage,
        time_ms: timeMs,
        items,
      };

      const r = await fetch(`${API_BASE}/practice_history`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(payload),
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d && d.ok) {
        hasSavedRef.current = true;
        try {
          window.dispatchEvent(new Event('learning-data-updated'));
          window.dispatchEvent(new Event('practice-history-updated'));
        } catch {}
      } else {
        console.error('save practice history failed', r.status, d);
      }
    } catch (e) {
      console.error('save practice history error', e);
    }
  }

  // Render the comparison of the answers to individual questions

  function renderAnswerComparison(question: WorksheetQuestion, index: number) {
    const userAnswerRecord = userAnswers.get(index);
    if (!userAnswerRecord) return null;

    const isCorrect = userAnswerRecord.isCorrect;
    const userAnswerText = userAnswerRecord.userAnswer;
    const correctAnswerText = question.correct_answer || 'N/A';
    const questionType = (question.question_type || '').toLowerCase();

    // Format the answer display according to the question type
    const getUserAnswerDisplay = () => {
      // Multiple-choice questions show "A) Option A"
      if (questionType === 'mcq' && question.options && question.options[userAnswerText]) {
        return `${userAnswerText}) ${question.options[userAnswerText]}`;
      }
      // True or false questions and short-answer questions directly display the answers
      return userAnswerText;
    };

    const getCorrectAnswerDisplay = () => {
      if (questionType === 'mcq' && question.options && question.options[correctAnswerText]) {
        return `${correctAnswerText}) ${question.options[correctAnswerText]}`;
      }
      return correctAnswerText;
    };

    return (
      <div className="mt-4">
        {/* 1. The presentation logic of multiple-choice questions */}
        {questionType === 'mcq' && question.options && (
          <div className="mb-3">
            <p className="text-sm font-semibold text-gray-600 mb-2">Options:</p>
            <div className="space-y-1">
              {Object.entries(question.options).map(([key, value]) => {
                const isUserChoice = userAnswerText === key;
                const isCorrectChoice = correctAnswerText === key;
                
                return (
                  <div
                    key={key}
                    className={`
                      p-2 rounded border text-sm
                      ${isCorrectChoice && isUserChoice
                        ? 'bg-[#F600FF]/10 border-[#F600FF] font-semibold'  // The user made the right choice
                        : isCorrectChoice
                        ? 'bg-green-50 border-green-500 font-semibold'  // Correct answer (User did not select)
                        : isUserChoice
                        ? 'bg-[#FF6B35]/10 border-[#FF6B35] line-through'  // The user's wrong choice
                        : 'bg-gray-50 border-gray-300'  // Common option
                      }
                    `}
                  >
                    <span className="font-semibold mr-2">{key})</span>
                    <span>{String(value)}</span>
                    {isCorrectChoice && isUserChoice && <span className="ml-2 text-[#F600FF]">✓ Your Answer (Correct)</span>}
                    {isCorrectChoice && !isUserChoice && <span className="ml-2 text-green-700">✓ Correct Answer</span>}
                    {!isCorrectChoice && isUserChoice && <span className="ml-2 text-[#FF6B35]">✗ Your Answer</span>}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 2. The presentation logic of true or false questions and short-answer questions */}
        {(questionType === 'true_false' || questionType === 'short_answer' || !question.options) && (
          <div className="space-y-2">
            {isCorrect ? (
              // Correct answer: Only display the user's correct answer
              <div className="p-3 bg-[#F600FF]/10 border-2 border-[#F600FF] rounded-lg">
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-[#F600FF] font-bold">✓ Your Answer (Correct):</span>
                </div>
                <p className="text-gray-800 font-medium">{getUserAnswerDisplay()}</p>
              </div>
            ) : (
              // Incorrect answer: Display both the user's wrong answer and the correct answer simultaneously
              <>
                <div className="p-3 bg-[#FF6B35]/10 border-2 border-[#FF6B35] rounded-lg">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-[#FF6B35] font-bold">✗ Your Answer (Incorrect):</span>
                  </div>
                  <p className="text-gray-800 font-medium line-through">{getUserAnswerDisplay()}</p>
                </div>
                <div className="p-3 bg-green-50 border-2 border-green-500 rounded-lg">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-green-700 font-bold">✓ Correct Answer:</span>
                  </div>
                  <p className="text-gray-800 font-medium">{getCorrectAnswerDisplay()}</p>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    );
  }

  // If the result page is being displayed
  if (showResults) {
    const correctCount = Array.from(userAnswers.values()).filter(a => a.isCorrect).length;
    const totalCount = worksheet.length;
    const scorePercentage = Math.round((correctCount / totalCount) * 100);

    return (
      <div className="p-8 h-full bg-gray-50 overflow-y-auto">
        <div className="max-w-4xl mx-auto bg-white p-6 rounded-2xl shadow-lg">
          <h1 className="text-3xl font-bold text-blue-600 mb-6">Worksheet Results</h1>

          {/* Overall grade card */}
          <div className="mb-6 p-6 bg-gradient-to-r from-purple-500 to-blue-500 rounded-xl text-white shadow-lg">
            <h2 className="text-2xl font-bold mb-2">Your Score</h2>
            <p className="text-5xl font-extrabold mb-2">{scorePercentage}%</p>
            <p className="text-lg">
              {correctCount} out of {totalCount} questions correct
            </p>
          </div>

          {/* List of detailed explanations of the questions */}
          <div className="space-y-6">
            {worksheet.map((question, index) => {
              const userAnswerRecord = userAnswers.get(index);
              const isCorrect = userAnswerRecord?.isCorrect ?? false;

              // -- Code debugging begins --
              // Check this output in the Console of the browser Developer Tools
              if (index === 0) { 
                console.log("DEBUG: Inspecting first question object in results page:", question);
              }
              // -- Code debugging completed --

              // More robust image display judgment logic
              const shouldShowImage = question.has_image && Number(question.generate_diagram) === 1;
              const imageUrl = shouldShowImage ? `${API_BASE}/questions/${question.id}/image?token=${token}` : null;

              // Handle the discussion button click
              const handleDiscussClick = async () => { // <--- 1. Change the function to async
                if (onDiscussQuestion) {
                  const isTrueFalse = (question.question_type || '').toLowerCase() === 'true_false';
                  const hasOptions = question.options && Object.keys(question.options).length > 0;

                  // --- 2. If there are any pictures, you can directly obtain the Base64 data here ---
                  let imageBase64: string | undefined = undefined;
                  let imageMimeType: string | undefined = undefined;

                  if (imageUrl) {
                    try {
                      const res = await fetch(imageUrl);
                      const blob = await res.blob();
                      imageMimeType = blob.type;
                      const reader = new FileReader();
                      imageBase64 = await new Promise((resolve, reject) => {
                        reader.onload = () => resolve(reader.result as string);
                        reader.onerror = reject;
                        reader.readAsDataURL(blob);
                      });
                    } catch (error) {
                      console.error("Failed to pre-fetch image for chat:", error);
                      // Even if the image loading fails, continue, but without the image
                    }
                  }

                  // 3. Construct a complete payload containing all the information
                  const problemPayload: PracticeReportItem = {
                    question_id: question.id,
                    question_text: question.question_text,
                    question_type: question.question_type,
                    options: (isTrueFalse && !hasOptions)
                      ? { "True": "True", "False": "False" }
                      : question.options,
                    correct_answer: question.correct_answer,
                    has_image: !!imageBase64, // It depends on whether the image is successfully obtained
                    // --- 4. Attach the Base64 data directly to the payload ---
                    imageBase64,
                    imageMimeType,
                  };
                  onDiscussQuestion(problemPayload);
                }
              };

              return (
                <div
                  key={index}
                  className={`
                    p-5 rounded-xl border-2 transition-all
                    ${isCorrect 
                      ? 'bg-[#F600FF]/5 border-[#F600FF]/30' 
                      : 'bg-[#FF6B35]/5 border-[#FF6B35]/30'
                    }
                  `}
                >
                  {/* Title */}
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <span className={`
                        text-2xl font-bold
                        ${isCorrect ? 'text-[#F600FF]' : 'text-[#FF6B35]'}
                      `}>
                        {isCorrect ? '✓' : '✗'}
                      </span>
                      <span className="text-sm font-semibold text-gray-500 uppercase">
                        Question {index + 1} | Difficulty {question.difficulty} | {question.topic || question.concept_code}
                      </span>
                    </div>
                    {/* --- The discussion button has been removed from this position --- */}
                  </div>

                  {/* Content */}
                  <p className="text-lg font-medium text-gray-800 mb-3">
                    {question.question_text}
                  </p>

                  {/* --- The corrected image display logic --- */}
                  {imageUrl && (
                    <div className="my-3 flex justify-center">
                      <img
                        src={imageUrl}
                        alt={`Illustration for question ${index + 1}`}
                        className="max-h-64 w-auto object-contain rounded-md border border-gray-200 bg-white"
                        // Add an error handler to facilitate debugging the reasons for failed image loading
                        onError={(e) => console.error(`Failed to load image for question ${question.id}:`, imageUrl, e)}
                      />
                    </div>
                  )}

                  {/* Answer comparison */}
                  {renderAnswerComparison(question, index)}

                  {/* Analysis */}
                  {question.explanation && (
                    <div className="mt-4 flex items-center justify-between gap-4 p-4 bg-blue-50 border-l-4 border-blue-500 rounded">
                      <div>
                        <p className="text-sm font-semibold text-blue-700 mb-1">Explanation:</p>
                        <p className="text-sm text-gray-700">{question.explanation}</p>
                      </div>
                      {/* --- Discussion buttons for new positions and styles --- */}
                      <button
                        onClick={handleDiscussClick}
                        className="flex-shrink-0 flex items-center gap-2 px-4 py-2 bg-blue-600 text-white text-sm font-semibold rounded-lg hover:bg-blue-700 transition-all shadow-sm hover:shadow-md focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500"
                        title="Discuss with Chat Tutor"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor"><path fillRule="evenodd" d="M18 10c0 3.866-3.582 7-8 7a8.839 8.839 0 01-4.083-.982A.5.5 0 005 16.5v-1.5a.5.5 0 00-.085-.286A6.98 6.98 0 012 10c0-3.866 3.582-7 8-7s8 3.134 8 7zM4.415 16.915a.5.5 0 00.585.07l2.06-1.03a.5.5 0 00.25-.434v-1.113a7.001 7.001 0 01-2.895-5.416.5.5 0 00-.99 0 8.001 8.001 0 003.086 6.254l-2.09 1.045a.5.5 0 00-.07.585z" clipRule="evenodd" /></svg>
                        Discuss
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Operation button */}
          <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-4">
            <button
              onClick={restartWorksheet}
              className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition font-semibold shadow-md"
            >
              Restart Again
            </button>
            <button
              onClick={() => selectedModuleId && generateMixedWorksheet(selectedModuleId)}
              disabled={!selectedModuleId}
              className="px-6 py-3 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition font-semibold shadow-md disabled:bg-gray-300"
            >
              Personalized Review
            </button>
            <button
              onClick={() => {
                setManualYearOverride(true);
                setWorksheet([]);
                setShowResults(false);
                openCurriculumSelector();
              }}
              className="px-6 py-3 bg-gray-500 text-white rounded-lg hover:bg-gray-600 transition font-semibold shadow-md"
            >
              Change Curriculum
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Normal question answering interface
  return (
    <div className="p-8 h-full bg-gray-50 overflow-y-auto">
      <div className="max-w-4xl mx-auto bg-white p-6 rounded-2xl shadow-lg">
        <h1 className="text-3xl font-bold text-blue-600 mb-6">Practice Worksheet</h1>

        {/* Show curriculum selector at first load, or when user clicks "Change Curriculum". */}
        {(showCurriculumSelector || !year) && (
          <div className="mb-6">
            <h2 className="text-xl font-semibold mb-3">Select Curriculum Context</h2>
            <p className="text-sm text-gray-600 mb-4">
              Choose curriculum first, then continue by year level. AC/NC goes straight to module practice. NSW continues to stream and topic actions.
            </p>

            <div className="flex flex-wrap gap-2">
              {selectorCurricula.map((c) => (
                <button
                  key={c.id}
                  onClick={() => { void onSelectorCurriculumChange(c.id); }}
                  className={`px-3 py-2 rounded-lg text-sm font-semibold border transition ${
                    selectorCurriculumId === c.id
                      ? 'bg-blue-600 text-white border-blue-600'
                      : 'bg-white text-gray-700 border-gray-300 hover:bg-gray-50'
                  }`}
                >
                  {c.name}{c.code ? ` (${c.code})` : ''}
                </button>
              ))}
            </div>

            {selectorError && (
              <p className="mt-3 text-sm text-red-600">{selectorError}</p>
            )}

            {/* Legacy path (AC/NC): pick year level and go straight to module list. */}
            {!!selectorCurriculumId && isLegacyCurriculumSelected && (
              <div className="mt-4">
                <p className="text-sm font-medium text-gray-700 mb-2">Select Year Level</p>
                <div className="flex flex-wrap gap-2">
                  {selectorYearLevels.map((y) => (
                    <button
                      key={y.id}
                      onClick={() => { void selectLegacyYearFromCurriculum(y.id); }}
                      className="px-3 py-2 rounded-lg bg-blue-500 text-white text-sm font-semibold hover:bg-blue-600 transition"
                    >
                      {y.name}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* New hierarchy path (for example NSW): year level -> stream -> topic. */}
            {!!selectorCurriculumId && !isLegacyCurriculumSelected && (
              <div className="mt-4 space-y-3">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  <select
                    value={selectorYearLevelId ?? ''}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (!v) {
                        setSelectorYearLevelId(null);
                        setSelectorStreamId(null);
                        setSelectorTopicId(null);
                        setSelectorStreams([]);
                        setSelectorTopics([]);
                        return;
                      }
                      void onSelectorYearLevelChange(Number(v));
                    }}
                    disabled={!selectorCurriculumId}
                    className="px-3 py-2.5 rounded-lg border border-gray-300 bg-white text-sm text-gray-800 disabled:bg-gray-100"
                  >
                    <option value="">Select year level</option>
                    {selectorYearLevels.map((y) => (
                      <option key={y.id} value={y.id}>{y.name}</option>
                    ))}
                  </select>

                  <select
                    value={selectorStreamId ?? ''}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (!v) {
                        setSelectorStreamId(null);
                        setSelectorTopicId(null);
                        setSelectorTopics([]);
                        return;
                      }
                      void onSelectorStreamChange(Number(v));
                    }}
                    disabled={!selectorYearLevelId}
                    className="px-3 py-2.5 rounded-lg border border-gray-300 bg-white text-sm text-gray-800 disabled:bg-gray-100"
                  >
                    <option value="">Select stream</option>
                    {selectorStreams.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                </div>

                {/* Only show topics after a stream is selected. */}
                {!!selectorStreamId && (
                  <div className="space-y-3">
                    {selectorTopics.length === 0 ? (
                      <p className="text-sm text-gray-500">No topics available in this stream yet.</p>
                    ) : (
                      selectorTopics.map((t) => (
                        <div key={t.id} className="p-3 bg-gray-100 rounded-lg">
                          <p className="font-semibold text-gray-800 mb-2">{t.name}</p>
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                            {/* Placeholder until NSW topic question bank is connected. */}
                            <button
                              onClick={() => alert('Standard Practice for NSW topics will be enabled after topic question bank is connected.')}
                              className="px-3 py-2 rounded-lg bg-green-500 text-white text-sm font-semibold hover:bg-green-600 transition"
                            >
                              Standard Practice
                            </button>
                            {/* Placeholder until NSW topic question bank is connected. */}
                            <button
                              onClick={() => alert('Personalized Review for NSW topics will be enabled after topic question bank is connected.')}
                              className="px-3 py-2 rounded-lg bg-purple-500 text-white text-sm font-semibold hover:bg-purple-600 transition"
                            >
                              Personalized Review
                            </button>
                            {/* PDF is already supported for selected topic even without question bank. */}
                            <button
                              onClick={() => { void downloadTopicPdfFromSelector(t.id, t.name); }}
                              disabled={topicPdfDownloading}
                              className="px-3 py-2 rounded-lg bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 transition disabled:bg-gray-300"
                            >
                              {topicPdfDownloading ? 'Downloading...' : 'Download Paper'}
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            )}

            {/* "Cancel" is shown only when selector is opened on top of an existing year view. */}
            {showCurriculumSelector && year !== null && (
              <div className="mt-4">
                <button
                  onClick={() => setShowCurriculumSelector(false)}
                  className="px-3 py-2 rounded-lg border border-gray-300 text-sm text-gray-600 hover:bg-gray-50"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>
        )}

        {/* Legacy module list view (shown after AC/NC year is selected). */}
        {year && worksheet.length === 0 && !showCurriculumSelector && (
          <div className="mb-6">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-xl font-semibold">Select a Module (Year {year})</h2>
              <button
                onClick={() => {
                  setManualYearOverride(true);
                  openCurriculumSelector();
                }}
                className="text-sm text-gray-500 hover:text-gray-700"
              >
                Change Curriculum
              </button>
        </div>
            <div className="space-y-4">
              {modules.map(m => (
                <div key={m.module_id} className="p-4 bg-gray-100 rounded-lg">
                  <p className="font-semibold text-gray-800 mb-3">{m.module_name}</p>
                  <div className="flex gap-3">
                    <button
                      onClick={() => generateWorksheet(m.module_id)}
                      className="flex-1 px-4 py-2.5 bg-green-500 text-white rounded-lg hover:bg-green-600 transition text-sm font-semibold shadow-sm hover:shadow-md"
                    >
                      Standard Practice
                    </button>
            <button
                      onClick={() => generateMixedWorksheet(m.module_id)}
                      className="flex-1 px-4 py-2.5 bg-purple-500 text-white rounded-lg hover:bg-purple-600 transition text-sm font-semibold shadow-sm hover:shadow-md"
            >
                      Personalized Review
            </button>
                  </div>
                  {/* Topic dropdown + PDF button for legacy module-based flow. */}
                  <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3">
                    <select
                      value={selectedTopicByModuleId[m.module_id] || ''}
                      onFocus={() => { void loadTopicsForModule(m.module_id); }}
                      onChange={(e) => setSelectedTopicByModuleId(prev => ({ ...prev, [m.module_id]: e.target.value }))}
                      disabled={isGuest || !!topicsLoadingByModuleId[m.module_id]}
                      className="md:col-span-2 px-3 py-2.5 rounded-lg border border-gray-300 bg-white text-sm text-gray-800 disabled:bg-gray-100 disabled:text-gray-400"
                    >
                      <option value="">
                        {topicsLoadingByModuleId[m.module_id] ? 'Loading topics...' : 'Select topic for printable PDF'}
                      </option>
                      {(topicsByModuleId[m.module_id] || []).map((topic) => (
                        <option key={topic} value={topic}>{topic}</option>
                      ))}
                    </select>
                    <button
                      onClick={() => { void downloadTopicPdfLegacy(m.module_id, m.module_name); }}
                      disabled={isGuest || !!topicsLoadingByModuleId[m.module_id] || !selectedTopicByModuleId[m.module_id] || pdfDownloadingModuleId === m.module_id}
                      className="px-4 py-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition text-sm font-semibold shadow-sm hover:shadow-md disabled:bg-gray-300 disabled:cursor-not-allowed"
                    >
                      {pdfDownloadingModuleId === m.module_id ? 'Downloading...' : 'Download Printable PDF'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Worksheet progress bar and question display */}
        {worksheet.length > 0 && (
          <div>
            {/* Progress bar */}
            <div className="mb-6">
              <div className="flex items-center justify-between mb-2">
                {/* --- Code modification begins --- */}
                <div className="flex items-center gap-4">
                  <button
                    onClick={handleBackToModules}
                    className="flex items-center gap-2 px-4 py-2 bg-blue-500 text-white font-semibold rounded-lg hover:bg-blue-600 hover:shadow-sm transition-all duration-200 shadow-xs"
                    title="Back to module selection"
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                      <path fillRule="evenodd" d="M12.707 5.293a1 1 0 010 1.414L9.414 10l3.293 3.293a1 1 0 01-1.414 1.414l-4-4a1 1 0 010-1.414l4-4a1 1 0 011.414 0z" clipRule="evenodd" />
                    </svg>
                    <span>Back</span>
                  </button>
                </div>
                {/* --- The code modification is completed. --- */}
                <span className="text-sm text-gray-500">
                  Question {currentQuestionIndex + 1} of {worksheet.length}
                </span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-3 overflow-hidden">
                <div
                  className="bg-blue-500 h-full transition-all duration-300 ease-out"
                  style={{ width: `${progress}%` }}
                />
              </div>
        </div>

            {/* current question */}
            {currentQuestion && (
          <div>
                {/* Question card - with dynamic lighting effects and colors */}
                <div 
                  className={`
                    mb-4 p-4 rounded-lg border-l-4 transition-all duration-500
                    ${feedback === 'correct' 
                      ? 'bg-[#F600FF]/10 border-[#F600FF] shadow-[0_0_30px_rgba(246,0,255,0.6)] animate-pulse' 
                      : feedback === 'incorrect'
                      ? 'bg-[#FF6B35]/10 border-[#FF6B35] shadow-[0_0_20px_rgba(255,107,53,0.5)] animate-shake'
                      : 'bg-blue-50 border-blue-500'
                    }
                  `}
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className={`
                      text-xs font-semibold uppercase flex items-center gap-2
                      ${feedback === 'correct' ? 'text-[#F600FF]' : feedback === 'incorrect' ? 'text-[#FF6B35]' : 'text-blue-600'}
                    `}>
                      <img
                        src={`/images/difficulty1-4/d${currentQuestion.difficulty}.svg`}
                        alt={`d${currentQuestion.difficulty}`}
                        className="w-6 h-6"
                        onError={(e) => {
                          const t = e.currentTarget as HTMLImageElement;
                          if (!t.dataset.fallback) { t.dataset.fallback = '1'; t.src = `/images/difficulty1-4/d${currentQuestion.difficulty}.png`; }
                        }}
                      />
                      Difficulty: {currentQuestion.difficulty} | {currentQuestion.topic || currentQuestion.concept_code}
                    </span>
                  </div>
                  {currentImageUrl && (
                    <div className="my-3 flex justify-center">
                      <img
                        src={currentImageUrl}
                        alt={`Question ${currentQuestion.id}`}
                        className="max-h-64 w-auto object-contain rounded-md border border-gray-200 bg-white"
                      />
                    </div>
                  )}
                  <p className={`
                    text-lg font-medium
                    ${feedback === 'correct' ? 'text-[#F600FF]' : feedback === 'incorrect' ? 'text-[#FF6B35]' : 'text-gray-800'}
                  `}>
                    {currentQuestion.question_text}
                  </p>
                </div>

                {/* Interaction area: options or input box */}
                {derivedOptions ? (
                  <div className="flex flex-col gap-2">
                    {Object.entries(derivedOptions).map(([k, v]) => (
                      <button
                        key={k}
                        onClick={() => handleOptionSelect(k)}
                        disabled={isGuest || feedback !== null}
                        className={`
                          text-left px-4 py-3 rounded-lg border transition-all duration-200
                          ${selectedOption === k && !feedback
                            ? 'border-blue-500 bg-blue-50 ring-2 ring-blue-300 shadow-md scale-[1.02]'
                            : 'border-gray-300 bg-white hover:bg-gray-50'
                          }
                          ${feedback ? 'cursor-not-allowed opacity-60' : 'hover:shadow-sm'}
                          disabled:bg-gray-100 disabled:text-gray-400
                        `}
                      >
                        {currentQuestion.question_type === 'true_false' ? (
                          <span className={selectedOption === k && !feedback ? 'font-semibold text-blue-700' : ''}>
                            {String(v)}
                          </span>
                        ) : (
                          <>
                            <span className={`mr-2 ${selectedOption === k && !feedback ? 'font-bold text-blue-700' : 'font-semibold'}`}>
                              {k})
                            </span>
                            <span className={selectedOption === k && !feedback ? 'text-blue-700' : ''}>
                              {String(v)}
                            </span>
                          </>
                        )}
                  </button>
                ))}
              </div>
            ) : (
                  // Short answer input
                  <InputBar
                    onSendMessage={handleInputBarSubmit}
                    isLoading={isSubmitting}
                    disabledReason={
                      isGuest ? 'tourist mode' : 
                      feedback ? 'Answer submitted, click Next' : 
                      undefined
                    }
                  />
                )}

                {/* button area for answer submission */}
                <div className="mt-4 min-h-[54px]">
                  {!feedback ? (
                    // only show "Check Answer" button if no feedback yet
                    currentQuestion.options && (
                      <button
                        onClick={handleCheckAnswer}
                        disabled={!selectedOption || isSubmitting || isGuest}
                        className="w-full px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition font-semibold disabled:bg-gray-300 disabled:cursor-not-allowed shadow-md hover:shadow-lg"
                      >
                        {isSubmitting ? 'Checking...' : 'Check Answer'}
                      </button>
                    )
                  ) : (
                    // show "Next Question" or "Check Result" button
                    <button
                      onClick={currentQuestionIndex < worksheet.length - 1 ? nextQuestion : showResultsPage}
                      className={`
                        w-full px-6 py-3 rounded-lg transition font-semibold shadow-md hover:shadow-lg
                        ${feedback === 'correct'
                          ? 'bg-[#F600FF] hover:bg-[#D400DD] text-white'
                          : 'bg-[#FF6B35] hover:bg-[#E55A2B] text-white'
                        }
                      `}
                    >
                      {currentQuestionIndex < worksheet.length - 1 ? 'Next Question →' : 'Check Result 📊'}
                    </button>
                  )}
                </div>

                {/* Feedback information - correct */}
            {feedback === 'correct' && (
                  <div className="my-4 p-4 bg-[#F600FF]/20 border-2 border-[#F600FF] text-[#F600FF] rounded-lg shadow-[0_0_25px_rgba(246,0,255,0.4)]">
                    <p className="font-bold text-xl mb-2">✓ Correct! 🎉</p>
                    {currentQuestion.explanation && (
                      <p className="text-sm text-gray-700 bg-white/50 p-2 rounded mt-2">
                        {currentQuestion.explanation}
                      </p>
                    )}
                  </div>
                )}

                {/* Feedback information - incorrect (Plan A: Immediate Correction) */}
                {feedback === 'incorrect' && currentQuestion && (
                  <div className="my-4 p-4 bg-[#FF6B35]/10 border border-[#FF6B35]/50 rounded-lg">
                    <p className="font-bold text-xl text-[#FF6B35] mb-3">✗ Incorrect</p>
                    {/* reuse the answer comparison component from the results page for immediate feedback */}
                    {renderAnswerComparison(currentQuestion, currentQuestionIndex)}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* shake animation */}
      <style>{`
        @keyframes shake {
          0%, 100% { transform: translateX(0); }
          10%, 30%, 50%, 70%, 90% { transform: translateX(-3px); }
          20%, 40%, 60%, 80% { transform: translateX(3px); }
        }
        .animate-shake {
          animation: shake 0.5s ease-in-out;
        }
      `}</style>
    </div>
  );
};

export default PracticeView;
