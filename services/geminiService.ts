
import { Message, SendMessagePayload } from '../types';

const API_BASE = (import.meta as any).env?.VITE_API_BASE || 'http://127.0.0.1:8000';

export const getOcrTextFromImage = async (file: File): Promise<string> => {
  const base64 = await new Promise<string>((resolve) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve((reader.result as string).split(',')[1]);
    reader.readAsDataURL(file);
  });
  return 'Please paste recognized text here';
};

export interface AiResponse {
  text: string;
  conversationId: number;
  roundId: number;
}

export const getAiResponse = async (
  payload: SendMessagePayload,
  conversation: Message[],
  state?: { conversationId?: number; roundId?: number }
): Promise<AiResponse> => {
  const history = conversation.map((msg) => ({
    role: msg.sender === 'user' ? 'user' : 'model',
    parts: [msg.text],
  }));

  const problem = payload.type === 'file'
    ? { type: payload.mime_type === 'application/pdf' ? 'pdf' : 'image', content: payload.content }
    : { type: 'text', content: payload.content };

  const token = localStorage.getItem('token') || '';
  const res = await fetch(`${API_BASE}/chat/hint`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: token ? `Bearer ${token}` : '',
    },
    body: JSON.stringify({
      conversation_id: state?.conversationId,
      round_id: state?.roundId,
      problem,
      history,
    }),
  });
  const data = await res.json();
  if (!res.ok || !data?.ok) {
    throw new Error(data?.error || 'Hint API failed');
  }
  return {
    text: data.hint as string,
    conversationId: Number(data.conversation_id),
    roundId: Number(data.round_id),
  };
};
