import React, { useEffect, useMemo, useState } from 'react';
import { Message } from '../types';
import { ChevronDownIcon, SparklesIcon, UserCircleIcon, TrashIcon } from './Icons';
import MarkdownRenderer from './MarkdownRenderer'; // 1. Import new components
import ImagePreview from './ImagePreview';

const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';

type HistoryListItem = { history_id: number; title: string | null; updated_at?: string | null; last_message_at?: string | null };

// New addition: Practice history list and detail types
type PracticeHistoryListItem = {
  id: number;
  created_at?: string | null;
  module_id?: number | null;
  module_name?: string | null;
  worksheet_id?: string | null;
  curriculum?: string | null;
  year?: number | null;
  correct_count: number;
  total_count: number;
  score_percentage: number;
  time_ms?: number | null;
};

type PracticeHistoryDetail = PracticeHistoryListItem & {
  items?: Array<PracticeReportItem> | null;
};

export type PracticeReportItem = {
  question_id?: number;
  question_text?: string;
  question_type?: string; // 'mcq' | 'true_false' | 'short_answer' | ...
  options?: Record<string, string> | null;
  user_answer?: string;
  correct_answer?: string;
  is_correct?: boolean;
  explanation?: string | null;
  difficulty?: number | null;
  concept_code?: string | null;
  // Optional: For image display
  has_image?: boolean;
  generate_diagram?: number;
};

type ConversationItem = {
  id: string;
  problem: string;
  conversation: Message[];
};

const ConversationModal: React.FC<{ item: ConversationItem; onClose: () => void }> = ({ item, onClose }) => {
  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50" onClick={onClose}>
        <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] flex flex-col" onClick={(e) => e.stopPropagation()}>
            <div className="p-6 border-b border-gray-200">
                <h3 className="text-xl font-bold text-gray-800">Conversation for:</h3>
                <p className="text-gray-600 mt-1">{item.problem}</p>
            </div>
            <div className="flex-1 overflow-y-auto p-6 space-y-4">
                {item.conversation.length > 0 ? item.conversation.map((msg: Message) => (
                    <div key={msg.id} className={`flex items-start gap-3 ${msg.sender === 'user' ? 'justify-end' : ''}`}>
                        {msg.sender === 'ai' && <div className="w-8 h-8 rounded-full bg-blue-500 flex items-center justify-center text-white flex-shrink-0"><SparklesIcon className="w-5 h-5" /></div>}
                        <div className="flex flex-col gap-2 max-w-md">
                          <div className={`px-4 py-2 rounded-xl ${msg.sender === 'user' ? 'bg-gray-100 text-gray-800' : 'bg-blue-50 text-blue-800'}`}>
                              {/* 2. Replace the original {msg.text} with the MarkdownRenderer component */}
                              <MarkdownRenderer>{msg.text}</MarkdownRenderer>
                          </div>
                          {/* Preview of files/images in historical messages */}
                          {msg.image && msg.image_mime_type && (
                            <div className={`flex ${msg.sender === 'user' ? 'justify-end' : 'justify-start'}`}>
                              <ImagePreview
                                image={{ data: msg.image, mimeType: msg.image_mime_type }}
                                readonly
                                className="max-w-xs"
                              />
                            </div>
                          )}
                        </div>
                        {msg.sender === 'user' && <div className="w-8 h-8 rounded-full bg-gray-200 flex items-center justify-center text-gray-600 flex-shrink-0"><UserCircleIcon className="w-6 h-6" /></div>}
                    </div>
                )) : (
                    <p className="text-center text-gray-500">No conversation history available.</p>
                )}
            </div>
             <div className="p-4 border-t border-gray-200 text-right">
                <button onClick={onClose} className="px-4 py-2 bg-gray-200 text-gray-800 rounded-lg hover:bg-gray-300 transition-colors">Close</button>
            </div>
        </div>
    </div>
  );
};

// Delete confirmation modal boxes that conform to the system style
const DeleteConfirmationModal: React.FC<{ itemType?: 'chat' | 'practice'; onConfirm: () => void; onClose: () => void }> = ({ itemType = 'chat', onConfirm, onClose }) => {
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50" onClick={onClose}>
      <div className="w-full max-w-md bg-white rounded-2xl shadow-xl p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
        <h3 className="text-lg font-bold text-gray-800">Confirm Deletion</h3>
        <p className="text-gray-600">Are you sure you want to permanently delete this {itemType} history? This action cannot be undone.</p>
        <div className="flex justify-end gap-3">
          <button 
            onClick={onClose} 
            className="px-4 py-2 rounded-lg bg-gray-100 text-gray-700 font-semibold hover:bg-gray-200 transition-colors"
          >
            Cancel
          </button>
          <button 
            onClick={onConfirm} 
            className="px-4 py-2 rounded-lg bg-red-500 text-white font-semibold hover:bg-red-600 transition-colors"
          >
            Delete
          </button>
        </div>
      </div>
    </div>
  );
};

interface HistoryViewProps {
  isActive?: boolean; // Is the current page visible (used to force refresh when the App is rendered in "live" mode)
}

const HistoryView: React.FC<HistoryViewProps> = ({ isActive }) => {
  const [token, setToken] = useState(localStorage.getItem("token") || "");
  const [items, setItems] = useState<HistoryListItem[]>([]);
  const [practiceItems, setPracticeItems] = useState<PracticeHistoryListItem[]>([]);
  const [selectedItem, setSelectedItem] = useState<ConversationItem | null>(null);
  const [selectedPractice, setSelectedPractice] = useState<PracticeHistoryDetail | null>(null);
  const [openHistoryId, setOpenHistoryId] = useState<number | null>(null);
  // Modify the state to make it more universal and capable of handling two types of deletions
  const [deletingItem, setDeletingItem] = useState<{ type: 'chat' | 'practice'; id: number } | null>(null);
  // tab switch chat/practice
  const [tab, setTab] = useState<'chat' | 'practice'>('chat');
  // Preview information: The first input of the user serves as the title; If it is an image, provide a thumbnail
  const [previews, setPreviews] = useState<Record<number, { title: string; image?: { data: string; mimeType: string } }>>({});
  // Large image Preview (Click the thumbnail to display the original image)
  const [imageModal, setImageModal] = useState<{ data: string; mimeType: string } | null>(null);

  // Sanitize titles that were incorrectly saved as base64 blobs
  const formatTitle = (title?: string | null): string => {
    if (!title) return 'Chat';
    const t = String(title);
    // If it's a long base64-like string without spaces, show a friendly label instead
    const looksBase64 = /^[A-Za-z0-9+/=]+$/.test(t) && t.length >= 40;
    return looksBase64 ? 'Uploaded file' : t;
  };

  // Unify the English time format化
  const formatEn = (ts?: string | null) => {
    if (!ts) return '';
    try {
      return new Date(ts).toLocaleString('en-US', {
        year: 'numeric', month: 'short', day: '2-digit',
        hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true
      });
    } catch {
      return String(ts);
    }
  };

  async function loadList() {
    if (!token) return;
    const r = await fetch(`${API_BASE}/chat/history`, { headers: { Authorization: `Bearer ${token}` } });
    if (r.status === 401) return;
    const d = await r.json();
    const list: HistoryListItem[] = d.items || [];
    setItems(list);
    // Asynchronously load the "First user Input" of each historical entry as the title and the thumbnail of the image
    void loadPreviewsFor(list);
  }

  async function loadPracticeList() {
    if (!token) return;
    const r = await fetch(`${API_BASE}/practice_history?limit=50&offset=0`, { headers: { Authorization: `Bearer ${token}` } });
    if (r.status === 401) return;
    const d = await r.json();
    setPracticeItems(Array.isArray(d.items) ? d.items : []);
  }

  useEffect(() => {
    if (!token) return;
    void loadList();
    void loadPracticeList();
  }, [token]);

  // When the page is switched to "History", it is forcibly refreshed (the useEffect will not run again when the App is alive and rendering).
  useEffect(() => {
    if (!token) return;
    if (isActive) {
      void loadList();
      void loadPracticeList();
    }
  }, [isActive, token]);

  useEffect(() => {
    function syncToken() {
      const t = localStorage.getItem("token") || "";
      if (t !== token) setToken(t);
    }
    window.addEventListener("storage", syncToken);
    window.addEventListener("auth-token-updated", syncToken as any);
    // Listen for update events from other views
    function onLearningUpdated() {
      if (!token) return;
      void loadPracticeList();
    }
    function onPracticeUpdated() {
      if (!token) return;
      void loadPracticeList();
    }
    function onChatUpdated() {
      if (!token) return;
      void loadList();
    }
    window.addEventListener('learning-data-updated', onLearningUpdated as any);
    window.addEventListener('practice-history-updated', onPracticeUpdated as any);
    window.addEventListener('chat-history-updated', onChatUpdated as any);
    return () => {
      window.removeEventListener("storage", syncToken);
      window.removeEventListener("auth-token-updated", syncToken as any);
      window.removeEventListener('learning-data-updated', onLearningUpdated as any);
      window.removeEventListener('practice-history-updated', onPracticeUpdated as any);
      window.removeEventListener('chat-history-updated', onChatUpdated as any);
    };
  }, [token]);

  // Batch load the first input of the user for the list
  async function loadPreviewsFor(list: HistoryListItem[]) {
    if (!token || !Array.isArray(list) || !list.length) return;
    // Limit the number of requests to avoid making too many requests at once
    const top = list.slice(0, 20);
    const tasks = top.map(async (it) => {
      try {
        const rr = await fetch(`${API_BASE}/chat/history/${it.history_id}`, { headers: { Authorization: `Bearer ${token}` } });
        if (!rr.ok) return;
        const dd = await rr.json();
        if (!dd?.messages || !Array.isArray(dd.messages)) return;
        // Find the first user message
        const firstUser = dd.messages.find((m: any) => (m?.role === 'user'));
        if (!firstUser) return;
        
        // -- Solution: Handle composite, file, and text messages correctly ---
        const isComposite = firstUser.type === 'composite' && firstUser.text && firstUser.content;
        const isImageFile = firstUser.type === 'file' && firstUser.content && typeof firstUser.mime_type === 'string' && String(firstUser.mime_type).startsWith('image/');

        if (isComposite) {
          setPreviews(prev => ({
            ...prev,
            [it.history_id]: {
              title: String(firstUser.text).trim().replace(/\s+/g, ' '),
              image: { data: String(firstUser.content), mimeType: String(firstUser.mime_type) }
            }
          }));
        } else if (isImageFile) {
          setPreviews(prev => ({
            ...prev,
            [it.history_id]: {
              title: 'Image upload',
              image: { data: String(firstUser.content), mimeType: String(firstUser.mime_type) }
            }
          }));
        } else { // Text message
          const text = String(firstUser.content ?? '').trim();
          const clean = text.replace(/\s+/g, ' ');
          setPreviews(prev => ({
            ...prev,
            [it.history_id]: { title: clean || 'Chat' }
          }));
        }
      } catch {
        // Ignore a single failure
      }
    });
    await Promise.allSettled(tasks);
  }
  async function openHistory(historyId: number) {
    const r = await fetch(`${API_BASE}/chat/history/${historyId}`, { headers: { Authorization: `Bearer ${token}` } });
    if (r.status === 401) return;
    const d = await r.json();
    const rawMessages: any[] = Array.isArray(d.messages) ? d.messages : [];
    const msgs: Message[] = rawMessages.map((m: any, idx: number) => {
      //  -- Solution: Identify composite and file types --
      const isComposite = m?.type === 'composite' && !!m?.text && !!m?.content;
      const isFileOnly = m?.type === 'file' && !!m?.content;

      const msg: Message = {
        id: String(idx),
        // If it is composite, the text is m.next; If it is a pure file, the default text will be used
        text: isComposite ? String(m.text) : (isFileOnly ? 'Here is my problem:' : String(m?.content ?? '')),
        sender: (m?.role === 'user' ? 'user' : 'ai'),
      };

      // For both composite and file types, image information is appended for rendering
      if ((isComposite || isFileOnly) && typeof m?.mime_type === 'string') {
        msg.image = String(m.content);
        msg.image_mime_type = m.mime_type;
      }
      return msg;
    });

    // Derive the preview title for the modal from the first user message
    const firstUser = rawMessages.find((m: any) => m?.role === 'user');
    let modalTitle = formatTitle(d.title || 'Chat');
    if (firstUser) {
      // -- Solution: Handle the composite message correctly here as well --
      const isComposite = firstUser.type === 'composite' && firstUser.text;
      const isImageUpload = firstUser.type === 'file' && typeof firstUser.mime_type === 'string' && firstUser.mime_type.startsWith('image/');

      if (isComposite) {
        modalTitle = String(firstUser.text).trim().replace(/\s+/g, ' ');
      } else if (isImageUpload) {
        modalTitle = 'Image upload';
      } else { // Text message
        const text = String(firstUser.content ?? '').trim().replace(/\s+/g, ' ');
        modalTitle = text || modalTitle;
      }
    }

    setSelectedItem({ id: String(d.history_id), problem: modalTitle, conversation: msgs });
    setOpenHistoryId(historyId);
  }

  async function openPractice(historyId: number) {
    const r = await fetch(`${API_BASE}/practice_history/${historyId}`, { headers: { Authorization: `Bearer ${token}` } });
    if (r.status === 401) return;
    const d = await r.json();
    if (d && d.ok && d.item) {
      setSelectedPractice(d.item as PracticeHistoryDetail);
    }
  }

  // Split the original logic of handleDelete
  const executeDelete = async (historyId: number) => {
    // Optimistic UI update: remove the item from the list immediately
    const originalItems = items;
    setItems(prevItems => prevItems.filter(item => item.history_id !== historyId));

    try {
      const response = await fetch(`${API_BASE}/chat/history/${historyId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        // If the delete fails, revert the UI change and alert the user
        alert('Failed to delete history. Please try again.');
        setItems(originalItems);
      }
    } catch (error) {
      console.error('Error deleting history:', error);
      alert('An error occurred while deleting history.');
      setItems(originalItems);
    }
  };

  const executePracticeDelete = async (historyId: number) => {
    // Optimistic UI update
    const originalItems = practiceItems;
    setPracticeItems(prevItems => prevItems.filter(item => item.id !== historyId));

    try {
      const response = await fetch(`${API_BASE}/practice_history/${historyId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        alert('Failed to delete practice history. Please try again.');
        setPracticeItems(originalItems);
      }
    } catch (error) {
      console.error('Error deleting practice history:', error);
      alert('An error occurred while deleting practice history.');
      setPracticeItems(originalItems);
    }
  };

  // Practice Report rendering (in the same style as the PracticeView results)
  function renderPracticeReport(detail: PracticeHistoryDetail) {
    const items = Array.isArray(detail.items) ? detail.items : [];
    const score = typeof detail.score_percentage === 'number' ? detail.score_percentage : Math.round(((detail.correct_count || 0) / Math.max(1, detail.total_count || 1)) * 100);
    return (
      <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center p-4 z-50" onClick={() => setSelectedPractice(null)}>
        <div className="bg-white rounded-2xl shadow-xl w-full max-w-4xl max-h-[90vh] flex flex-col" onClick={(e) => e.stopPropagation()}>
          <div className="p-6 border-b border-gray-200">
            <h3 className="text-xl font-bold text-gray-800">Worksheet Results</h3>
            <p className="text-gray-600 mt-1">
              Accuracy: {score}% ({detail.correct_count}/{detail.total_count})
              {detail.module_name ? ` | ${detail.module_name}` : ''}
              {typeof detail.year === 'number' ? ` | Year ${detail.year}` : ''}
            </p>
            {detail.created_at && (
              <p className="text-xs text-gray-500 mt-1">{formatEn(detail.created_at)}</p>
            )}
          </div>
          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            <div className="mb-4 p-4 bg-gradient-to-r from-purple-500 to-blue-500 rounded-xl text-white">
              <div className="text-5xl font-extrabold">{score}%</div>
              <div className="text-sm opacity-90">{detail.correct_count} out of {detail.total_count} correct</div>
            </div>
            {items.map((q, index) => {
              const isCorrect = !!q.is_correct;
              const imageUrl = (q.has_image && (q.generate_diagram || 0) !== 0 && q.question_id)
                ? `${API_BASE}/questions/${q.question_id}/image?token=${token}`
                : undefined;
              const qt = (q.question_type || '').toLowerCase();
              const options = q.options && typeof q.options === 'object' ? q.options : undefined;
              const userAns = q.user_answer ?? '';
              const correctAns = q.correct_answer ?? '';
              return (
                <div key={index} className={`p-5 rounded-xl border-2 ${isCorrect ? 'bg-[#F600FF]/5 border-[#F600FF]/30' : 'bg-[#FF6B35]/5 border-[#FF6B35]/30'}`}>
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <span className={`text-2xl font-bold ${isCorrect ? 'text-[#F600FF]' : 'text-[#FF6B35]'}`}>{isCorrect ? '✓' : '✗'}</span>
                      <span className="text-sm font-semibold text-gray-500 uppercase">Question {index + 1}{typeof q.difficulty === 'number' ? ` | Difficulty ${q.difficulty}` : ''}{q.concept_code ? ` | ${q.concept_code}` : ''}</span>
                    </div>
                  </div>
                  {imageUrl && (
                    <div className="mb-3 flex justify-center">
                      <img src={imageUrl} alt={`Question ${q.question_id}`} className="max-h-48 w-auto object-contain rounded-md border border-gray-200 bg-white" />
                    </div>
                  )}
                  {q.question_text && (
                    <p className="text-lg font-medium text-gray-800 mb-3">{q.question_text}</p>
                  )}
                  {/* Option display and answer comparison */}
                  {qt === 'mcq' && options ? (
                    <div className="space-y-1 mb-3">
                      {Object.entries(options).map(([k, v]) => {
                        const isUser = userAns === k;
                        const isRight = correctAns === k;
                        return (
                          <div key={k} className={`p-2 rounded border text-sm ${isRight && isUser ? 'bg-[#F600FF]/10 border-[#F600FF] font-semibold' : isRight ? 'bg-green-50 border-green-500 font-semibold' : isUser ? 'bg-[#FF6B35]/10 border-[#FF6B35] line-through' : 'bg-gray-50 border-gray-300'}`}>
                            <span className="font-semibold mr-2">{k})</span>
                            <span>{String(v)}</span>
                          </div>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {isCorrect ? (
                        <div className="p-3 bg-[#F600FF]/10 border-2 border-[#F600FF] rounded-lg">
                          <span className="text-[#F600FF] font-bold">✓ Your Answer (Correct): </span>
                          <span className="text-gray-800 font-medium">{userAns}</span>
                        </div>
                      ) : (
                        <>
                          <div className="p-3 bg-[#FF6B35]/10 border-2 border-[#FF6B35] rounded-lg">
                            <span className="text-[#FF6B35] font-bold">✗ Your Answer (Incorrect): </span>
                            <span className="text-gray-800 font-medium line-through">{userAns}</span>
                          </div>
                          <div className="p-3 bg-green-50 border-2 border-green-500 rounded-lg">
                            <span className="text-green-700 font-bold">✓ Correct Answer: </span>
                            <span className="text-gray-800 font-medium">{correctAns}</span>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                  {q.explanation && (
                    <div className="mt-4 p-4 bg-blue-50 border-l-4 border-blue-500 rounded">
                      <p className="text-sm font-semibold text-blue-700 mb-1">Explanation:</p>
                      <p className="text-sm text-gray-700">{q.explanation}</p>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          <div className="p-4 border-t border-gray-200 text-right">
            <button onClick={() => setSelectedPractice(null)} className="px-4 py-2 bg-gray-200 text-gray-800 rounded-lg hover:bg-gray-300 transition-colors">Close</button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 h-full overflow-y-auto bg-gray-50">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-3xl font-bold text-gray-800">Your History</h2>
      </div>
      {/* Tab switch */}
      <div className="mb-4 flex gap-3">
        <button onClick={() => setTab('chat')} className={`px-4 py-2 rounded-lg font-semibold ${tab === 'chat' ? 'bg-blue-600 text-white' : 'bg-white text-gray-700 border border-gray-200'}`}>Chat History</button>
        <button onClick={() => setTab('practice')} className={`px-4 py-2 rounded-lg font-semibold ${tab === 'practice' ? 'bg-blue-600 text-white' : 'bg-white text-gray-700 border border-gray-200'}`}>Practice History</button>
      </div>
      <div className="bg-white rounded-xl shadow-md overflow-hidden">
        {tab === 'chat' ? (
          <ul className="divide-y divide-gray-200">
            {items.map((it) => (
            <li key={it.history_id} className="p-4 hover:bg-gray-50 transition-colors">
              <div className="flex items-center justify-between">
                <div className="flex-1 flex items-center gap-3 min-w-0">
                  {/* Thumbnail of the image (keep the original proportion, no cropping), and display the date below the thumbnail */}
                  {previews[it.history_id]?.image && (
                    <div className="flex-shrink-0 flex flex-col items-center">
                      {/* Show title above the image thumbnail */}
                      <p className="text-base font-semibold text-gray-700 mb-1">
                        {previews[it.history_id]?.title || 'Image upload'}
                      </p>
                      <button
                        type="button"
                        onClick={() => setImageModal(previews[it.history_id]!.image!)}
                        className="w-auto h-auto max-w-[30rem] max-h-[30rem] md:max-w-[30rem] md:max-h-[30rem] rounded-md border border-gray-200 bg-white grid place-items-center overflow-hidden cursor-zoom-in focus:outline-none focus:ring-2 focus:ring-blue-500"
                        title="Click to view"
                      >
                        <img
                          src={`data:${previews[it.history_id]!.image!.mimeType};base64,${previews[it.history_id]!.image!.data}`}
                          alt="thumbnail"
                          className="max-w-full max-h-full object-contain"
                        />
                      </button>
                      <p className="text-xs text-gray-500 mt-1 self-start">{formatEn(it.updated_at)}</p>
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    {!previews[it.history_id]?.image && (
                      <div className="text-lg font-semibold text-gray-800 truncate">
                        <MarkdownRenderer>{previews[it.history_id]?.title || formatTitle(it.title)}</MarkdownRenderer>
                      </div>
                    )}
                    {!previews[it.history_id]?.image && (
                      <p className="text-sm text-gray-500 mt-1">{formatEn(it.updated_at)}</p>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {/* Removed Open button to disable opening previous chat from history */}
                  <button
                    onClick={() => openHistory(it.history_id)}
                    className="flex items-center gap-1 px-3 py-2 text-sm font-semibold text-blue-600 bg-blue-100 rounded-full hover:bg-blue-200 transition-colors"
                  >
                    Preview <ChevronDownIcon className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => setDeletingItem({ type: 'chat', id: it.history_id })}
                    className="p-2 text-sm font-semibold text-red-600 bg-red-100 rounded-full hover:bg-red-200 transition-colors"
                    title="Delete"
                  >
                    <TrashIcon className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </li>
            ))}
            {!items.length && (
              <li className="p-6 text-center text-gray-500">No chat history.</li>
            )}
          </ul>
        ) : (
          <ul className="divide-y divide-gray-200">
            {practiceItems.map((p) => (
              <li key={p.id} className="p-4 hover:bg-gray-50 transition-colors">
                <div className="flex items-center justify-between">
                  <div className="flex-1 min-w-0">
                    <p className="text-lg font-semibold text-gray-800 truncate">{p.module_name || 'Worksheet'} {typeof p.year === 'number' ? ` • Year ${p.year}` : ''} • {p.score_percentage}%</p>
                    <p className="text-sm text-gray-500 mt-1">{formatEn(p.created_at)}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-3 py-2 text-sm font-semibold rounded bg-gray-100 text-gray-700">{p.correct_count}/{p.total_count}</span>
                    <button
                      onClick={() => openPractice(p.id)}
                      className="flex items-center gap-1 px-3 py-2 text-sm font-semibold text-blue-600 bg-blue-100 rounded-full hover:bg-blue-200 transition-colors"
                    >
                      Preview <ChevronDownIcon className="w-4 h-4" />
                    </button>
                    {/* New addition: Delete button */}
                    <button
                      onClick={() => setDeletingItem({ type: 'practice', id: p.id })}
                      className="p-2 text-sm font-semibold text-red-600 bg-red-100 rounded-full hover:bg-red-200 transition-colors"
                      title="Delete"
                    >
                      <TrashIcon className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              </li>
            ))}
            {!practiceItems.length && (
              <li className="p-6 text-center text-gray-500">No practice history.</li>
            )}
          </ul>
        )}
      </div>
      {selectedItem && <ConversationModal item={selectedItem} onClose={() => setSelectedItem(null)} />}
      {selectedPractice && renderPracticeReport(selectedPractice)}
      {/* Large image preview modal box: Maintain the original image ratio and do not crop */}
      {imageModal && (
        <div
          className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4"
          onClick={() => setImageModal(null)}
        >
          <div className="relative max-w-5xl w-full max-h-[90vh]" onClick={(e) => e.stopPropagation()}>
            <img
              src={`data:${imageModal.mimeType};base64,${imageModal.data}`}
              alt="full-size"
              className="w-full h-full object-contain rounded-lg shadow-2xl"
            />
            <button
              onClick={() => setImageModal(null)}
              className="absolute top-3 right-3 px-3 py-2 rounded-full bg-black/60 text-white text-sm font-semibold hover:bg-black/80"
              aria-label="Close image preview"
            >
              Close
            </button>
          </div>
        </div>
      )}
      
      {/* Modification: Remove the confirmation modal box from conditional rendering to make it universal */}
      {deletingItem !== null && (
        <DeleteConfirmationModal
          itemType={deletingItem.type}
          onClose={() => setDeletingItem(null)}
          onConfirm={() => {
            if (deletingItem.type === 'chat') {
              executeDelete(deletingItem.id);
            } else {
              executePracticeDelete(deletingItem.id);
            }
            setDeletingItem(null);
          }}
        />
      )}
    </div>
  );
};

export default HistoryView;
