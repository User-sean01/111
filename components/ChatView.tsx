import React, {
  useState,
  useEffect,
  useRef,
  forwardRef,
  useImperativeHandle,
} from 'react';
import { Message, SendMessagePayload, PracticeReportItem } from '../types';
import InputBar from './InputBar';
import ImagePreview from './ImagePreview';
import { SparklesIcon, UserCircleIcon } from './Icons';
import MarkdownRenderer from './MarkdownRenderer';

export interface ChatViewRef {
  resetChat: () => void;
}

interface ChatViewProps {
  addPoints: (points: number) => void;
  messagesExternal?: Message[];
  setMessagesExternal?: React.Dispatch<React.SetStateAction<Message[]>>;
  conversationIdExternal?: number;
  setConversationIdExternal?: (id?: number) => void;
  roundIdExternal?: number;
  setRoundIdExternal?: (id?: number) => void;
  // When opening from history, continue that conversation
  openHistoryId?: number;
  // Pre-filled problem from Practice History
  initialProblem?: PracticeReportItem | null;
  onProblemConsumed?: () => void;
}

const ChatView = forwardRef<ChatViewRef, ChatViewProps>(
  (
    {
      addPoints,
      messagesExternal,
      setMessagesExternal,
      conversationIdExternal,
      setConversationIdExternal,
      roundIdExternal,
      setRoundIdExternal,
      openHistoryId,
      initialProblem,
      onProblemConsumed,
    },
    ref,
  ) => {
    // Session-level cache (survives view changes; reset when tab closes)
    const CHAT_SESSION_KEY = 'chat_cache_v1';
    const API_BASE = (import.meta as any).env?.VITE_API_BASE || '/api';
    const getToken = () =>
      typeof window !== 'undefined'
        ? localStorage.getItem('token') || ''
        : '';

    const initialChatCache:
      | {
          messages?: Message[];
          conversationId?: number;
          roundId?: number;
        }
      | null = (() => {
      if (typeof window === 'undefined') return null;
      try {
        const raw = sessionStorage.getItem(CHAT_SESSION_KEY);
        return raw ? JSON.parse(raw) : null;
      } catch {
        return null;
      }
    })();

    const defaultInitMessages: Message[] = [
      {
        id: 'init',
        text: "Hi there! I'm Sparky, your AI math tutor. What problem can I help you with today?",
        sender: 'ai',
      },
    ];

    const [messages, setMessages] = useState<Message[]>(
      initialChatCache?.messages || defaultInitMessages,
    );
    const [isLoading, setIsLoading] = useState(false);
    const [conversationId, setConversationId] = useState<number | undefined>(
      initialChatCache?.conversationId,
    );
    const [roundId, setRoundId] = useState<number | undefined>(
      initialChatCache?.roundId,
    );
    const [historyId, setHistoryId] = useState<number | undefined>(() => {
      if (typeof window === 'undefined') return undefined;
      try {
        const raw = sessionStorage.getItem('chat_history_id');
        return raw ? Number(raw) : undefined;
      } catch {
        return undefined;
      }
    });

    // Load user's avatar saved by DashboardView in localStorage
    const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
    useEffect(() => {
      if (typeof window === 'undefined') return;
      try {
        const saved = localStorage.getItem('user_avatar');
        setAvatarUrl(saved);
      } catch {}
      const onStorage = (e: StorageEvent) => {
        if (e.key === 'user_avatar') {
          setAvatarUrl(e.newValue);
        }
      };
      window.addEventListener('storage', onStorage);
      return () => window.removeEventListener('storage', onStorage);
    }, []);

    // When opening from history, load that conversation and continue it
    useEffect(() => {
      const loadHistory = async () => {
        const tk = getToken();
        if (!tk) return;
        if (!openHistoryId) return;
        try {
          const r = await fetch(
            `${API_BASE}/chat/history/${openHistoryId}`,
            { headers: { Authorization: `Bearer ${tk}` } },
          );
          if (!r.ok) return;
          const d = await r.json();
          if (!d?.ok) return;

          const msgs = Array.isArray(d.messages)
            ? d.messages.map((m: any, idx: number) => {
                const isFile = m?.type === 'file' && !!m?.content;
                const msg: Message = {
                  id: String(idx),
                  // Avoid rendering raw base64 for file messages
                  text: isFile
                    ? 'Here is my problem:'
                    : String(m?.content ?? ''),
                  sender: m?.role === 'ai' ? 'ai' : 'user',
                };
                if (isFile && typeof m?.mime_type === 'string') {
                  // Persist file payload for display (ImagePreview supports image/pdf)
                  msg.image = String(m.content);
                  msg.image_mime_type = m.mime_type;
                }
                return msg;
              })
            : [];

          setMessagesSafe(msgs.length ? msgs : defaultInitMessages);
          setHistoryId(openHistoryId);
          try {
            sessionStorage.setItem(
              'chat_history_id',
              String(openHistoryId),
            );
          } catch {}
        } catch {
          // Ignore history load errors
        }
      };
      void loadHistory();
    }, [openHistoryId]);

    // After login, pre-create a chat history so the first message can be saved
    useEffect(() => {
      const ensureHistory = async () => {
        const tk = getToken();
        if (!tk) return;
        if (historyId) return;
        if (openHistoryId) return; // If an existing history is specified, do nothing

        try {
          const r = await fetch(`${API_BASE}/chat/history`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${tk}` },
          });
          const d = await r.json();
          if (r.ok && d?.ok) {
            const hid = Number(d.history_id);
            setHistoryId(hid);
            try {
              sessionStorage.setItem('chat_history_id', String(hid));
            } catch {}
            // Important: do NOT reset messages here.
            // ensureHistory should only guarantee that historyId exists.
            try {
              window.dispatchEvent(new Event('chat-history-updated'));
            } catch {}
          }
        } catch {
          // Ignore initialization errors; chat will still work in demo mode
        }
      };
      void ensureHistory();
    }, [historyId, openHistoryId]);

    const messagesEndRef = useRef<HTMLDivElement>(null);

    const isControlled = typeof setMessagesExternal === 'function';
    const messagesValue = isControlled ? messagesExternal || [] : messages;
    const setMessagesSafe: React.Dispatch<
      React.SetStateAction<Message[]>
    > = isControlled ? (setMessagesExternal as any) : setMessages;

    const conversationIdValue =
      typeof conversationIdExternal !== 'undefined'
        ? conversationIdExternal
        : conversationId;
    const setConversationIdSafe = (id?: number) => {
      if (typeof setConversationIdExternal === 'function') {
        setConversationIdExternal(id);
      } else {
        setConversationId(id);
      }
    };

    const roundIdValue =
      typeof roundIdExternal !== 'undefined' ? roundIdExternal : roundId;
    const setRoundIdSafe = (id?: number) => {
      if (typeof setRoundIdExternal === 'function') {
        setRoundIdExternal(id);
      } else {
        setRoundId(id);
      }
    };

    const scrollToBottom = () => {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    };

    useEffect(scrollToBottom, [messagesValue]);

    // Persist chat state into sessionStorage so we can restore it within the tab
    useEffect(() => {
      if (typeof window === 'undefined') return;
      if (isControlled) return;
      try {
        sessionStorage.setItem(
          CHAT_SESSION_KEY,
          JSON.stringify({
            messages: messagesValue,
            conversationId: conversationIdValue,
            roundId: roundIdValue,
          }),
        );
      } catch {
        // Ignore storage errors (quota, etc.)
      }
    }, [isControlled, messagesValue, conversationIdValue, roundIdValue]);

    // Immediate persistence helper, used right after local state updates
    const persistNow = (
      nextMessages: Message[],
      nextConversationId?: number,
      nextRoundId?: number,
    ) => {
      if (typeof window === 'undefined') return;
      if (isControlled) return;
      try {
        sessionStorage.setItem(
          CHAT_SESSION_KEY,
          JSON.stringify({
            messages: nextMessages,
            conversationId:
              nextConversationId ?? conversationIdValue,
            roundId: nextRoundId ?? roundIdValue,
          }),
        );
      } catch {
        // Ignore storage errors
      }
    };

    const handleNewChat = () => {
      if (typeof window === 'undefined') return;
      // 1. Clear history id from state and session storage
      setHistoryId(undefined);
      try {
        sessionStorage.removeItem('chat_history_id');
        sessionStorage.removeItem(CHAT_SESSION_KEY);
      } catch {}

      // 2. Reset messages to initial greeting
      setMessagesSafe(defaultInitMessages);

      // A separate effect will automatically create a new history session
      // when a logged-in user sends the next message.
            setConversationIdSafe(undefined);
      setRoundIdSafe(undefined);
    };

    useImperativeHandle(ref, () => ({
      resetChat: handleNewChat,
    }));

    const handleSendMessage = async (
      payload: SendMessagePayload,
      forceNewHistory?: boolean,
    ) => {
      const content =
        payload.type === 'text'
          ? payload.content
          : payload.type === 'composite'
          ? payload.text
          : '';

      if (!content && payload.type !== 'file') return;

      const userMessage: Message = {
        id: Date.now().toString(),
        text:
          payload.type === 'text'
            ? payload.content
            : payload.type === 'composite'
            ? payload.text
            : 'Here is my problem:',
        sender: 'user',
        image:
          payload.type === 'file'
            ? payload.content
            : payload.type === 'composite'
            ? payload.image
            : undefined,
        image_mime_type:
          payload.type === 'file'
            ? payload.mime_type
            : payload.type === 'composite'
            ? payload.mimeType
            : undefined,
        uploadedImage:
          payload.type === 'file' || payload.type === 'composite'
            ? {
                data:
                  payload.type === 'file'
                    ? payload.content
                    : payload.image,
                mimeType:
                  (payload.type === 'file'
                    ? payload.mime_type
                    : payload.mimeType) || 'application/octet-stream',
              }
            : undefined,
      };

      setMessagesSafe(prev => {
        const next = [...prev, userMessage];
        persistNow(next);
        return next;
      });

      // Guest mode: only show a demo reply, do not call backend
      if (!getToken()) {
        const aiMessage: Message = {
          id: (Date.now() + 1).toString(),
          text:
            '[Demo] This is a demo reply. Please log in to unlock full conversations and history.',
          sender: 'ai',
        };
        setMessagesSafe(prev => {
          const next = [...prev, aiMessage];
          persistNow(next);
          return next;
        });
        return;
      }

      setIsLoading(true);

      try {
        // Ensure there is a history_id (create one on the first message)
        let hid = historyId;

        // When forceNewHistory is true, always create a fresh history
        if (!hid || forceNewHistory) {
          const r = await fetch(`${API_BASE}/chat/history`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${getToken()}` },
          });
          const d = await r.json();
          if (r.ok && d?.ok) {
            hid = Number(d.history_id);
            setHistoryId(hid);
            try {
              sessionStorage.setItem('chat_history_id', String(hid));
            } catch {}
          } else {
            throw new Error('Failed to create chat history');
          }
        }

        // Build the request body expected by /chat/attempts
        const body =
          payload.type === 'file' || payload.type === 'composite'
            ? {
                history_id: hid,
                answer:
                  payload.type === 'file'
                    ? payload.content
                    : payload.image,
                is_file: true,
                mime_type:
                  payload.type === 'file'
                    ? payload.mime_type
                    : payload.mimeType,
                // Additional text field for composite payload
                text: payload.type === 'composite' ? payload.text : undefined,
              }
            : {
                history_id: hid,
                answer: payload.content,
                is_file: false,
              };

        // Send one turn of conversation to the backend, get AI reply
        const r = await fetch(`${API_BASE}/chat/attempts`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${getToken()}`,
          },
          body: JSON.stringify(body),
        });
        const d = await r.json();
        if (!r.ok || !d?.ok) {
          throw new Error(d?.error || 'chat attempt failed');
        }

        const aiMessage: Message = {
          id: (Date.now() + 1).toString(),
          text: String(d.reply || ''),
          sender: 'ai',
        };

        let nextMessages: Message[] = [];
        setMessagesSafe(prev => {
          nextMessages = [...prev, aiMessage];
          return nextMessages;
        });
        persistNow(nextMessages, conversationIdValue, roundIdValue);

        // Simple heuristic: award points when the AI reply contains "correct"
        if ((aiMessage.text || '').toLowerCase().includes('correct')) {
          addPoints(10);
        }

        try {
          window.dispatchEvent(new Event('chat-history-updated'));
        } catch {}
      } catch (error) {
        console.error('Failed to get AI response:', error);
        const errorMessage: Message = {
          id: (Date.now() + 1).toString(),
          text: 'Oops! Something went wrong. Please try again.',
          sender: 'ai',
        };
        setMessagesSafe(prev => [...prev, errorMessage]);
      } finally {
        setIsLoading(false);
      }
    };

    // When an initialProblem is provided (e.g. from Practice History),
    // pre-fill it as a formatted message and send it once.
    useEffect(() => {
      if (!initialProblem) return;

      // 1. Build formatted problem text
      let problemText = `Let's discuss the following problem:\n\n**Question:** ${initialProblem.question_text}`;
      if (initialProblem.options) {
        problemText += '\n\n**Options:**\n';
        Object.entries(initialProblem.options).forEach(
          ([key, value]) => {
            problemText += `- ${key}) ${value}\n`;
          },
        );
      }
      if (initialProblem.correct_answer) {
        problemText += `\n**Correct Answer:** ${initialProblem.correct_answer}`;
      }

      // 2. If there is an image, send as composite payload
      if (initialProblem.imageBase64 && initialProblem.imageMimeType) {
        const payload: SendMessagePayload = {
          type: 'composite',
          text: problemText,
          image: initialProblem.imageBase64,
          mimeType: initialProblem.imageMimeType,
        };
        void resetAndSendMessage(payload);
      } else {
        // 3. Otherwise, send pure text
        const payload: SendMessagePayload = {
          type: 'text',
          content: problemText,
        };
        void resetAndSendMessage(payload);
      }
    }, [initialProblem]);

    // Helper: reset UI state and then send the provided message
    const resetAndSendMessage = async (payload: SendMessagePayload) => {
      // 1. Reset messages to initial greeting but keep historyId state,
      // so the server-side history can be recreated cleanly.
      setMessagesSafe(defaultInitMessages);
      try {
        sessionStorage.removeItem(CHAT_SESSION_KEY);
      } catch {}

      // 2. Call handleSendMessage and explicitly ask it to create a new history
      await handleSendMessage(payload, true);

      // 3. Notify parent that the problem has been consumed
      onProblemConsumed?.();
    };

    return (
      <div className="flex flex-col h-full">
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {messagesValue.map(msg => (
            <div
              key={msg.id}
              className={`flex items-start gap-4 ${
                msg.sender === 'user' ? 'justify-end' : ''
              }`}
            >
              {msg.sender === 'ai' && (
                <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#3DADFF] to-[#0897FF] flex items-center justify-center text-white flex-shrink-0">
                  <SparklesIcon className="w-6 h-6" />
                </div>
              )}
              <div className="flex flex-col gap-2 max-w-lg">
                {/* Text bubble */}
                <div
                  className={`max-w-xl px-4 py-3 rounded-xl shadow-sm ${
                    msg.sender === 'user'
                      ? 'bg-blue-500 text-white'
                      : 'bg-gray-100 text-gray-800'
                  }`}
                >
                  <MarkdownRenderer>{msg.text}</MarkdownRenderer>
                </div>

                {/* File/image preview (avoid duplicates): prefer uploadedImage, then history-based image */}
                {(() => {
                  const preview = msg.uploadedImage
                    ? msg.uploadedImage
                    : msg.image && msg.image_mime_type
                    ? { data: msg.image, mimeType: msg.image_mime_type }
                    : null;
                  if (!preview) return null;
                  return (
                    <div
                      className={`flex ${
                        msg.sender === 'user'
                          ? 'justify-end'
                          : 'justify-start'
                      }`}
                    >
                      <ImagePreview
                        image={preview}
                        readonly
                        className="max-w-xs"
                      />
                    </div>
                  );
                })()}
              </div>

              {msg.sender === 'user' &&
                (avatarUrl ? (
                  <img
                    src={avatarUrl}
                    alt="You"
                    className="w-10 h-10 rounded-full object-cover flex-shrink-0 border border-white/70 shadow"
                  />
                ) : (
                  <div className="w-10 h-10 rounded-full bg-gray-200 flex items-center justify-center text-gray-500 flex-shrink-0">
                    <UserCircleIcon className="w-8 h-8" />
                  </div>
                ))}
            </div>
          ))}

          {isLoading && (
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-full bg-gradient-to-br from-[#3DADFF] to-[#0897FF] flex items-center justify-center text-white">
                <SparklesIcon className="w-6 h-6 animate-pulse" />
              </div>
              <div className="max-w-lg px-5 py-3 rounded-2xl bg-gray-100 rounded-bl-none">
                <div className="flex items-center justify-center gap-1.5">
                  <div
                    className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                    style={{ animationDelay: '0s' }}
                  />
                  <div
                    className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                    style={{ animationDelay: '0.1s' }}
                  />
                  <div
                    className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                    style={{ animationDelay: '0.2s' }}
                  />
                </div>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>
        <div className="p-4 border-t border-gray-200">
          <InputBar onSendMessage={handleSendMessage} isLoading={isLoading} />
        </div>
      </div>
    );
  },
);

export default ChatView;